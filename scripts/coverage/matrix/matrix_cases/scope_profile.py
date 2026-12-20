"""Scope, profile and plan UNIT tests."""

from copy import deepcopy
import unittest

from artifacts import InvalidEvidence
from profiles import parse_records, reject_cross_producer_alias, verify_merge, verify_names
from source_scope import validate_scoped
from plan import check_expected_producers
from test_matrix import coverage, records


def add_file(value, filename):
    result = deepcopy(value)
    data = result["data"][0]
    file = deepcopy(data["files"][0])
    file["filename"] = filename
    data["files"].append(file)
    function = deepcopy(data["functions"][0])
    function["name"] = filename
    function["filenames"] = [filename]
    data["functions"].append(function)
    for kind, summary in data["totals"].items():
        for field in ("count", "covered"):
            summary[field] = sum(f["summary"][kind][field] for f in data["files"])
    return result


class ScopeMappingTests(unittest.TestCase):
    def test_outside_workspace_harness_is_not_added_to_metric(self):
        full = add_file(coverage(), "/harness/main.rs")
        scoped = deepcopy(full)
        scoped["data"][0]["files"].pop()
        scoped["data"][0]["totals"] = deepcopy(coverage()["data"][0]["totals"])
        result = validate_scoped(full, scoped, {"sources": ["/workspace/code.rs"]}, "^/ignored/")
        self.assertEqual(result["scope_files"], 1)
        self.assertEqual(result["outside_metric_files"], ["/harness/main.rs"])
        self.assertEqual(len(scoped["data"][0]["functions"]), 2)

    def test_new_workspace_cfg_file_cannot_be_omitted(self):
        full = add_file(coverage(), "/workspace/linux_cfg.rs")
        scoped = deepcopy(full)
        scoped["data"][0]["files"].pop()
        scoped["data"][0]["totals"] = deepcopy(coverage()["data"][0]["totals"])
        with self.assertRaisesRegex(InvalidEvidence, "cfg/source mapping missing"):
            validate_scoped(full, scoped, {"sources": ["/workspace/code.rs", "/workspace/linux_cfg.rs"]}, "^/ignored/")

    def test_scoping_must_keep_unfiltered_function_regions(self):
        full = add_file(coverage(), "/harness/main.rs")
        scoped = coverage()
        with self.assertRaisesRegex(InvalidEvidence, "function/region"):
            validate_scoped(full, scoped, {"sources": ["/workspace/code.rs"]}, "^/ignored/")

    def test_scoped_integer_counter_changes_are_rejected(self):
        scoped = coverage()
        scoped["data"][0]["files"][0]["segments"][0][2] += 1
        with self.assertRaisesRegex(InvalidEvidence, "counters/mapping changed"):
            validate_scoped(coverage(), scoped, {"sources": ["/workspace/code.rs"]}, "^/ignored/")


class ProfileTests(unittest.TestCase):
    def test_official_text_identity_and_zero_counters_are_preserved(self):
        text = "function\n# Func Hash:\n10\n# Num Counters:\n2\n# Counter Values:\n0\n3\n"
        self.assertEqual(parse_records(text), records(values=(0, 3)))

    def test_truncated_or_unknown_text_fails(self):
        for text in ("", "function\n", "# unknown header\n"):
            with self.subTest(text=text), self.assertRaises(InvalidEvidence):
                parse_records(text)

    def test_actual_merge_must_equal_all_input_counters(self):
        verify_merge([records(values=(0, 2)), records(values=(1, 0))], records(values=(1, 2)))
        with self.assertRaisesRegex(InvalidEvidence, "omitted/changed"):
            verify_merge([records()], records(values=(0,)))

    def test_hash_and_layout_mismatch_cannot_be_hidden(self):
        with self.assertRaises(InvalidEvidence):
            verify_merge([records()], records(function_hash=11))
        with self.assertRaisesRegex(InvalidEvidence, "layout"):
            verify_merge([records(), records(values=(0, 1))], records())

    def test_unknown_producer_function_is_rejected(self):
        with self.assertRaisesRegex(InvalidEvidence, "unknown producer"):
            verify_names(records("unknown"), coverage())

    def test_extra_same_name_unused_hash_cannot_silently_disappear(self):
        ambiguous = {("function", 10): (1,), ("function", 11): (0,)}
        with self.assertRaisesRegex(InvalidEvidence, "unused profile hash"):
            verify_names(ambiguous, coverage())

    def test_cross_producer_alias_with_different_mapping_is_rejected(self):
        changed = coverage()
        changed["data"][0]["functions"][0]["regions"][0][3] += 1
        with self.assertRaisesRegex(InvalidEvidence, "ambiguous"):
            reject_cross_producer_alias([("mac", records(), coverage()),
                                         ("linux", records(), changed)])
        reject_cross_producer_alias([("mac", records(), coverage()),
                                     ("linux", records(), coverage())])


class PlanTests(unittest.TestCase):
    def test_expected_native_cannot_be_missing_or_unknown(self):
        mac = {"id": "mac", "kind": "baseline"}
        native = {"id": "native", "kind": "native"}
        plan = {"expected_producers": ["mac", "native"], "producers": [mac, native]}
        check_expected_producers(plan)
        for producers in ([mac], [mac, {"id": "unknown", "kind": "native"}], [native]):
            with self.subTest(producers=producers):
                with self.assertRaisesRegex(InvalidEvidence, "unknown/missing"):
                    check_expected_producers({**plan, "producers": producers})

    def test_native_only_cannot_replace_baseline(self):
        with self.assertRaisesRegex(InvalidEvidence, "baseline"):
            check_expected_producers({"expected_producers": ["native"],
                                      "producers": [{"id": "native", "kind": "native"}]})
