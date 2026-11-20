"""Unit-only negative fixtures. These are not measured Rust execution evidence."""

from copy import deepcopy
from contextlib import redirect_stderr
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from artifacts import (InvalidEvidence, artifact, check_artifact, check_profile_closure,
                       check_sources, checked_json, read_json, save_json)
from coverage_data import (document, preserve_functions, preserve_mapping, same_measurement, source_identity,
                           strict_gate)
from llvm_tools import LLVM
from plan import _same_artifacts, captured_sets, check_expected_producers
from native_evidence import validate_native
from plan import COMPILER
from source_scope import validate_scoped, workspace_sources
from profiles import (parse_records, reject_cross_producer_alias, verify_merge, verify_names)

FIXTURES = Path(__file__).resolve().parents[3] / "tmp/verification/release-resume-20261119/coverage-matrix/unit-fixtures"


def coverage(covered=True):
    count = int(covered)
    summary = {kind: {"count": int(kind in {"functions", "instantiations", "lines", "regions"}),
                      "covered": count if kind in {"functions", "instantiations", "lines", "regions"} else 0,
                      "percent": 100 if covered and kind in {"functions", "instantiations", "lines", "regions"} else 0}
               for kind in ("branches", "functions", "instantiations", "lines", "mcdc", "regions")}
    file = {"filename": "/workspace/code.rs", "branches": [], "mcdc_records": [], "expansions": [],
            "segments": [[1, 1, count, True, True, False]], "summary": summary}
    function = {"name": "function", "filenames": [file["filename"]], "count": count,
                "regions": [[1, 1, 1, 5, count, 0, 0, 0]], "branches": [], "mcdc_records": []}
    return {"type": "llvm.coverage.json.export", "version": "3.1.0",
            "data": [{"files": [file], "functions": [function], "totals": deepcopy(summary)}]}


def records(name="function", function_hash=10, values=(1,)):
    return {(name, function_hash): values}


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
        original["cargo_llvm_cov"] = {"version": "0.9.1", "manifest_path": "/workspace/Cargo.toml"}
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


class FixtureCase(unittest.TestCase):
    def setUp(self):
        FIXTURES.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=FIXTURES)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def file(self, name, text="data"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return artifact(path)


class ArtifactTests(FixtureCase):
    def test_sha_and_missing_object_are_rejected(self):
        record = self.file("object")
        self.assertEqual(check_artifact(record), Path(record["path"]))
        Path(record["path"]).write_text("different")
        with self.assertRaisesRegex(InvalidEvidence, "SHA mismatch"):
            check_artifact(record)
        with self.assertRaisesRegex(InvalidEvidence, "missing"):
            check_artifact({"path": str(self.root / "missing-object"), "sha256": "sha"})

    def test_unknown_profile_file_and_missing_producer_profile_are_rejected(self):
        producer = {"profiles": [self.file("run.profraw")], "auxiliary_profiles": [],
                    "profile_roots": [str(self.root)]}
        check_profile_closure(producer)
        self.file("unknown.profraw")
        with self.assertRaisesRegex(InvalidEvidence, "unknown/missing"):
            check_profile_closure(producer)
        producer["profile_roots"] = [str(self.root / "missing-directory")]
        with self.assertRaises(InvalidEvidence):
            check_profile_closure(producer)

    def test_source_sha_difference_is_rejected(self):
        snapshot = {f"source-{index}.rs": "sha" for index in range(628)}
        self.file("source-0.rs")
        path = self.root / "snapshot.json"
        save_json(path, snapshot)
        with self.assertRaisesRegex(InvalidEvidence, "source SHA mismatch"):
            check_sources({"workspace": str(self.root), "source_snapshot": artifact(path)})

    def test_lexical_parent_source_path_keeps_real_snapshot_identity(self):
        record = self.file("member/code.rs")
        (self.root / "member/src").mkdir()
        raw_path = str(self.root / "member/src/../code.rs")
        value = coverage()
        value["data"][0]["files"][0]["filename"] = raw_path
        value["data"][0]["functions"][0]["filenames"] = [raw_path]
        source_identity(value, str(self.root), {"member/code.rs": record["sha256"]})
        with self.assertRaisesRegex(InvalidEvidence, "SHA differs"):
            source_identity(value, str(self.root), {"member/code.rs": "changed"})
        self.assertEqual(value["data"][0]["files"][0]["filename"], raw_path)

    def test_duplicate_json_keys_are_rejected(self):
        record = self.file("duplicate.json", '{"count": 1, "count": 0}')
        with self.assertRaisesRegex(InvalidEvidence, "duplicate JSON"):
            read_json(record["path"])

    def test_missing_baseline_object_is_not_replaced_by_another(self):
        with self.assertRaisesRegex(InvalidEvidence, "set differs"):
            _same_artifacts([{"path": "other", "sha256": "same"}],
                            [{"path": "original", "sha256": "same"}])
        with self.assertRaisesRegex(InvalidEvidence, "24 objects"):
            captured_sets({"objects": 24, "raw_profiles": 25, "files": []})

    def test_warning_even_with_zero_exit_is_rejected(self):
        def warning(argv, stdout, stderr, **unused):
            stdout.write(b"{}")
            stderr.write(b"warning: 1 functions have mismatched data\n")
            return subprocess.CompletedProcess(argv, 0)
        llvm = LLVM({"llvm_cov": {"path": "/unit-only-tool"}}, self.root)
        with patch("llvm_tools.subprocess.run", side_effect=warning):
            with self.assertRaisesRegex(InvalidEvidence, "diagnostic"):
                llvm.export([], "original-regex", "hash-mismatch")
        commands = list(self.root.glob("*.command.json"))
        self.assertEqual(len(commands), 1)
        self.assertEqual(read_json(commands[0])["exit"], 0)

    def test_reviewed_plan_sha_rejects_modified_manifest_before_llvm(self):
        from matrix import main
        plan = self.file("reviewed-plan.json", "{}")
        Path(plan["path"]).write_text('{"modified":true}')
        output = self.root / "new-output"
        stderr = io.StringIO()
        with redirect_stderr(stderr), patch("llvm_tools.subprocess.run") as invoked:
            result = main(["collect", "--manifest", plan["path"], "--manifest-sha256",
                           plan["sha256"], "--output", str(output)])
        self.assertEqual(result, 2)
        self.assertIn("SHA mismatch", stderr.getvalue())
        self.assertFalse(output.exists())
        invoked.assert_not_called()

    def test_cli_cannot_accept_a_weaker_threshold(self):
        from matrix import arguments
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failure:
            arguments(["collect", "--manifest", "plan", "--manifest-sha256", "sha",
                       "--output", "result", "--threshold", "99"])
        self.assertEqual(failure.exception.code, 2)

    def test_failed_llvm_exit_is_rejected(self):
        llvm = LLVM({"llvm_cov": {"path": "/unit-only-tool"}}, self.root)
        with patch("llvm_tools.subprocess.run", return_value=subprocess.CompletedProcess([], 1)):
            with self.assertRaisesRegex(InvalidEvidence, "LLVM failed"):
                llvm.export([], "original-regex", "bad-object")


class WorkspaceMetadataTests(FixtureCase):
    def scope_plan(self, inherited=False):
        import json
        from artifacts import sha256
        members = [f"member-{index}" for index in range(7)]
        root_manifest = "[workspace]\nmembers = " + json.dumps(members) + "\n"
        if inherited:
            root_manifest += '[workspace.package]\nversion = "0.2.3"\n'
        self.file("Cargo.toml", root_manifest)
        snapshot = {"Cargo.toml": sha256(self.root / "Cargo.toml")}
        packages = []
        for member in members:
            text = f'[package]\nname = "{member}"\nversion = "0.2.3"\n'
            if inherited:
                text = text.replace('version = "0.2.3"', "version.workspace = true")
            manifest = self.file(f"{member}/Cargo.toml", text)
            snapshot[f"{member}/Cargo.toml"] = manifest["sha256"]
            packages.append({"id": member, "name": member, "version": "0.2.3", "manifest_path": manifest["path"]})
        source = self.file("member-0/code.rs", "fn main() {}")
        snapshot["member-0/code.rs"] = source["sha256"]
        metadata = {"version": 1, "workspace_root": str(self.root), "workspace_members": members, "packages": packages}
        record = self.file("metadata.json", json.dumps(metadata))
        return {"workspace": str(self.root), "workspace_metadata": record}, snapshot

    def test_metadata_derives_all_members_and_rust_sources(self):
        plan, snapshot = self.scope_plan()
        scope = workspace_sources(plan, snapshot)
        self.assertEqual(len(scope["members"]), 7)
        self.assertEqual(scope["sources"], [str(self.root / "member-0/code.rs")])

    def test_workspace_inherited_package_version_is_resolved(self):
        plan, snapshot = self.scope_plan(inherited=True)
        self.assertEqual(len(workspace_sources(plan, snapshot)["members"]), 7)

    def test_omitted_new_cfg_source_is_not_a_valid_scope(self):
        plan, snapshot = self.scope_plan()
        self.file("member-1/new_linux_cfg.rs", "fn linux() {}")
        with self.assertRaisesRegex(InvalidEvidence, "Rust source omitted/added"):
            workspace_sources(plan, snapshot)

    def test_changed_metadata_hash_is_rejected(self):
        plan, snapshot = self.scope_plan()
        Path(plan["workspace_metadata"]["path"]).write_text("{}")
        with self.assertRaisesRegex(InvalidEvidence, "SHA mismatch"):
            workspace_sources(plan, snapshot)


class NativeEvidenceTests(FixtureCase):
    def bundle(self, normal=True, source="source-sha", remap=True, binary=True, linked=True):
        import json
        from unit_canonical_fixture import UnitFixture
        directory=self.root/'four-role';directory.mkdir(exist_ok=True)
        f=UnitFixture(directory,False);producer=f.plan['producers'][1];plan=f.plan
        if not normal:self.mutate_identity(producer,'storybook-probe-result.json','normal_close',False)
        if source!='source-sha':self.mutate_identity(producer,'source-before.json','files',{'UNIT_changed':source})
        if not remap:self.mutate_identity(producer,'build-environment.json','RUSTFLAGS','')
        if not binary:self.mutate_identity(producer,'storybook-probe-result.json','binary_sha256','other')
        if not linked:
            path=Path(producer['evidence'][0]['path']);value=json.loads(path.read_text())
            value['evidence'][0]['sha256']='invalid';path.write_text(json.dumps(value));producer['evidence'][0]=artifact(path)
        return producer,plan

    def mutate_identity(self, producer, name, field, value):
        import json
        manifest_path = Path(producer["evidence"][0]["path"])
        manifest = json.loads(manifest_path.read_text())
        for record in manifest["evidence"]:
            if Path(record["path"]).name == name:
                path = Path(record["path"])
                identity = json.loads(path.read_text())
                identity[field] = value
                path.write_text(json.dumps(identity))
                record["sha256"] = artifact(path)["sha256"]
        manifest_path.write_text(json.dumps(manifest))
        producer["evidence"][0]["sha256"] = artifact(manifest_path)["sha256"]

    def test_native_extra_source_before_or_after_is_rejected(self):
        producer, plan = self.bundle()
        snapshot=checked_json(plan["source_snapshot"])
        for name in ("source-before.json", "source-after.json"):
            with self.subTest(name=name):
                self.mutate_identity(producer, name, "files", dict(snapshot, **{"extra.rs":"extra"}))
                with self.assertRaisesRegex(InvalidEvidence, "source identity differs"):
                    validate_native(producer, plan)
                self.mutate_identity(producer, name, "files", snapshot)

    def test_native_infra_before_after_difference_is_rejected(self):
        producer, plan = self.bundle()
        self.mutate_identity(producer, "source-after.json", "native_test_infra", {"probe.py": "changed"})
        with self.assertRaisesRegex(InvalidEvidence, "before/after identity differs"):
            validate_native(producer, plan)

    def test_native_v3_anchor_binding_is_required(self):
        producer, plan = self.bundle()
        plan.update({"schema": "coverage-matrix-plan-v3", "anchor": {"path": "/reviewed", "sha256": "reviewed"}})
        with self.assertRaisesRegex(InvalidEvidence, "anchor binding differs"):
            validate_native(producer, plan)

    def test_all_linked_native_artifacts_and_normal_exit_are_validated(self):
        producer, plan = self.bundle()
        validate_native(producer, plan)

    def test_abnormal_exit_cannot_claim_flushed_profile(self):
        producer, plan = self.bundle(normal=False)
        with self.assertRaisesRegex(InvalidEvidence, "normally flush"):
            validate_native(producer, plan)

    def test_native_source_before_must_match_original_snapshot(self):
        producer, plan = self.bundle(source="changed")
        with self.assertRaisesRegex(InvalidEvidence, "source identity differs"):
            validate_native(producer, plan)

    def test_native_missing_remap_is_rejected(self):
        producer, plan = self.bundle(remap=False)
        with self.assertRaisesRegex(InvalidEvidence, "compile-time remap"):
            validate_native(producer, plan)

    def test_native_executed_binary_sha_must_match_mapping_object(self):
        producer, plan = self.bundle(binary=False)
        with self.assertRaisesRegex(InvalidEvidence, "executed binary differs"):
            validate_native(producer, plan)

    def test_native_linked_evidence_sha_is_mandatory(self):
        producer, plan = self.bundle(linked=False)
        with self.assertRaisesRegex(InvalidEvidence, "SHA mismatch"):
            validate_native(producer, plan)


if __name__ == "__main__":
    unittest.main()
