"""Coverage mapping and admission UNIT tests."""

from copy import deepcopy
import unittest

from artifacts import InvalidEvidence
from coverage_data import (document, preserve_functions, preserve_mapping,
                           same_measurement, source_identity, strict_gate)
from test_matrix import coverage


class CoverageTests(unittest.TestCase):
    def test_integer_gate_accepts_only_exact_full_coverage(self):
        self.assertTrue(strict_gate(coverage())["admission"])
        self.assertFalse(strict_gate(coverage(False))["admission"])

    def test_float_display_cannot_mask_uncovered(self):
        value = coverage(False)
        value["data"][0]["totals"]["lines"]["percent"] = 100
        self.assertEqual(strict_gate(value)["uncovered"], 1)
        self.assertFalse(strict_gate(value)["admission"])

    def test_threshold_lowering_and_uncovered_allowance_are_rejected(self):
        for threshold, uncovered in ((99, 0), (100, 1)):
            with self.subTest(threshold=threshold, uncovered=uncovered):
                with self.assertRaisesRegex(InvalidEvidence, "weakening"):
                    strict_gate(coverage(), threshold, uncovered)

    def test_missing_function_and_region_fail_mapping(self):
        for change in ("function", "region"):
            value = coverage()
            if change == "function":
                value["data"][0]["functions"] = []
            else:
                value["data"][0]["functions"][0]["regions"] = []
            with self.subTest(change=change):
                with self.assertRaises(InvalidEvidence):
                    preserve_mapping(coverage(), value)

    def test_replaced_file_with_same_denominator_is_rejected(self):
        value = coverage()
        value["data"][0]["files"][0]["filename"] = "/workspace/other.rs"
        with self.assertRaisesRegex(InvalidEvidence, "file mapping missing"):
            preserve_mapping(coverage(), value)

    def test_missing_segment_is_rejected(self):
        value = coverage()
        value["data"][0]["files"][0]["segments"] = []
        with self.assertRaisesRegex(InvalidEvidence, "segment mapping missing"):
            preserve_mapping(coverage(), value)

    def test_nonzero_function_cannot_turn_zero(self):
        value = coverage()
        value["data"][0]["functions"][0]["regions"][0][4] = 0
        with self.assertRaisesRegex(InvalidEvidence, "counter decreased"):
            preserve_mapping(coverage(), value)

    def test_nonzero_segment_cannot_turn_zero(self):
        value = coverage()
        value["data"][0]["files"][0]["segments"][0][2] = 0
        with self.assertRaisesRegex(InvalidEvidence, "segment counter decreased"):
            preserve_mapping(coverage(), value)

    def duplicate_functions(self, counts):
        value = coverage()
        template = value["data"][0]["functions"][0]
        value["data"][0]["functions"] = []
        for count in counts:
            function = deepcopy(template)
            function["count"] = count
            function["regions"][0][4] = count
            value["data"][0]["functions"].append(function)
        return value

    def test_duplicate_function_shape_cannot_reuse_one_counter_candidate(self):
        before = self.duplicate_functions([0, 1, 1])
        after = self.duplicate_functions([0, 0, 1])
        for counters in (True, False):
            with self.subTest(counters=counters):
                with self.assertRaisesRegex(InvalidEvidence, "ambiguous duplicate function shape"):
                    preserve_functions(before, after, counters=counters)

    def test_duplicate_function_shape_on_either_side_is_rejected(self):
        original = coverage()
        duplicate = self.duplicate_functions([1, 1])
        for before, after in ((original, duplicate), (duplicate, original), (duplicate, duplicate)):
            with self.subTest(before_records=len(before["data"][0]["functions"])):
                with self.assertRaisesRegex(InvalidEvidence, "ambiguous duplicate function shape"):
                    preserve_functions(before, after)

    def test_unique_function_counter_increase_is_preserved(self):
        preserve_functions(coverage(False), coverage())
        with self.assertRaisesRegex(InvalidEvidence, "counter decreased"):
            preserve_functions(coverage(), coverage(False))

    def test_empty_mapping_and_real_mapping_are_equal(self):
        preserve_mapping(coverage(False), coverage(), counters=False)
        preserve_mapping(coverage(), coverage(False), counters=False)

    def test_float_rounding_and_cargo_metadata_do_not_change_measurement(self):
        original = coverage()
        original["cargo_llvm_cov"] = {"version": "0.9.4", "manifest_path": "/workspace/Cargo.toml"}
        replay = coverage()
        replay["data"][0]["totals"]["regions"]["percent"] = 99.99999999999999
        same_measurement(original, replay)
        replay["data"][0]["functions"][0]["count"] += 1
        with self.assertRaisesRegex(InvalidEvidence, "differ"):
            same_measurement(original, replay)

    def test_bad_schema_missing_data_and_boolean_counters_are_rejected(self):
        for change in ("version", "data", "negative", "boolean", "totals", "mcdc"):
            value = coverage()
            if change == "version":
                value["version"] = "4.0"
            elif change == "data":
                value["data"] = []
            elif change == "negative":
                value["data"][0]["totals"]["lines"]["count"] = -1
            elif change == "boolean":
                value["data"][0]["totals"]["lines"]["count"] = True
            elif change == "totals":
                value["data"][0]["totals"]["lines"]["count"] += 1
            else:
                value["data"][0]["files"][0]["mcdc_records"] = [{}]
            with self.subTest(change=change), self.assertRaises(InvalidEvidence):
                document(value)

    def test_unknown_workspace_source_is_rejected(self):
        with self.assertRaisesRegex(InvalidEvidence, "untracked source"):
            source_identity(coverage(), "/workspace", {"other.rs": "sha"})
