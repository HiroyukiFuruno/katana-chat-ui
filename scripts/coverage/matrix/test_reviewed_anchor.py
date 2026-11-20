"""Pure v3 anchor fixtures, never evidence of actual LLVM/Rust execution."""

from contextlib import redirect_stderr
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch
import unittest

from artifacts import InvalidEvidence, artifact, check_sources
from coverage_data import document
from matrix import main
from plan import COMPILER, SCHEMA, captured_sets, context, prepare_reviewed, validate
from reviewed_anchor import COPIED_FIELDS, integer_totals, load_anchor
from test_matrix import FixtureCase, coverage


class AnchorTests(FixtureCase):
    def make_anchor(self):
        members = [f"member-{index}" for index in range(7)]
        workspace = self.root / "workspace"
        workspace.mkdir()
        root_manifest = self.file("workspace/Cargo.toml", "[workspace]\nmembers = " + json.dumps(members))
        snapshot = {"Cargo.toml": root_manifest["sha256"]}
        manifests, packages = [], []
        for member in members:
            record = self.file(f"workspace/{member}/Cargo.toml",
                               f'[package]\nname = "{member}"\nversion = "0.2.3"\n')
            manifests.append(record)
            snapshot[f"{member}/Cargo.toml"] = record["sha256"]
            packages.append({"id": member, "name": member, "version": "0.2.3", "manifest_path": record["path"]})
        source = self.file("workspace/member-0/code.rs", "fn code() {}")
        snapshot["member-0/code.rs"] = source["sha256"]
        snapshot_record = self.file("snapshot.json", json.dumps(snapshot))
        metadata = self.file("metadata.json", json.dumps({"version": 1, "workspace_root": str(workspace),
                                                         "workspace_members": members, "packages": packages}))
        obj = self.file("capture/objects/app", "UNIT ONLY fake object")
        raw = self.file("capture/profiles/app.profraw", "UNIT ONLY fake raw")
        indexed = self.file("capture/profiles/original.profdata", "UNIT ONLY fake indexed")
        cov = self.file("tools/llvm-cov", "UNIT ONLY tool, never executed")
        profdata = self.file("tools/llvm-profdata", "UNIT ONLY tool, never executed")
        baseline = coverage()
        filename = source["path"]
        baseline["data"][0]["files"][0]["filename"] = filename
        baseline["data"][0]["functions"][0]["filenames"] = [filename]
        baseline["cargo_llvm_cov"] = {"version": "0.9.1", "manifest_path": root_manifest["path"]}
        baseline_record = self.file("baseline.json", json.dumps(baseline))
        original_object = str(self.root / "original-target/app")
        rows = []
        for original, saved in ((original_object, obj),
                                (str(self.root / "original-target/app.profraw"), raw),
                                (str(self.root / "original-target/original.profdata"), indexed)):
            rows.append({"original": original, "saved": saved["path"], "sha256": saved["sha256"]})
        capture = {"objects": 1, "raw_profiles": 1, "files": rows,
                   "source_snapshot": snapshot_record["path"],
                   "original_export_argv": [cov["path"], "export", "-object", original_object,
                                            "-ignore-filename-regex", "^/ignored/"]}
        capture_record = self.file("capture.json", json.dumps(capture))
        review = self.file("root-review.md", "UNIT ONLY, NOT ACTUAL ROOT REVIEW OR RELEASE EVIDENCE")
        run = self.file("run-evidence.json", '{"unit_fixture":true}')
        anchor = {"schema": "coverage-matrix-anchor-v1", "scope": "workspace/all-features",
                  "workspace": str(workspace), "workspace_manifest": root_manifest,
                  "workspace_manifests": manifests, "workspace_metadata": metadata,
                  "source_snapshot": snapshot_record,
                  "baseline": {"capture": capture_record, "json": baseline_record},
                  "compiler": COMPILER, "tools": {"llvm_cov": cov, "llvm_profdata": profdata},
                  "tool_versions": {name: "UNIT fixture LLVM 22.1.6-rust-1.97.1-stable"
                                    for name in ("llvm_cov", "llvm_profdata")},
                  "ignore_filename_regex": "^/ignored/", "review_evidence": review, "evidence": [run],
                  "expected": {"source_count": len(snapshot), "objects": 1, "raw_profiles": 1,
                               "auxiliary_profiles": 1, "files": 1, "function_records": 1,
                               "totals": integer_totals(document(baseline))}}
        return anchor

    def store(self, value, name="anchor.json"):
        return self.file(name, json.dumps(value))

    def prepared(self):
        anchor = self.make_anchor()
        record = self.store(anchor)
        with patch("subprocess.run") as subprocess_run:
            plan = prepare_reviewed(record["path"], record["sha256"])
        subprocess_run.assert_not_called()
        return anchor, record, plan

    def test_explicit_anchor_accepts_new_counts_without_tools_or_self_approval(self):
        anchor, record, plan = self.prepared()
        self.assertEqual(plan["schema"], "coverage-matrix-plan-v3")
        self.assertEqual(context(plan, record["sha256"])["source_count"], 9)
        self.assertEqual(plan["anchor"], record)
        self.assertEqual(validate(plan, record["sha256"])["data"][0]["totals"]["lines"]["count"], 1)
        self.assertEqual(anchor["expected"]["function_records"], 1)

    def test_external_anchor_sha_is_required_and_must_match(self):
        _, record, plan = self.prepared()
        for value in (None, "", "0" * 64):
            with self.subTest(value=value), self.assertRaises(InvalidEvidence):
                context(plan, value)
        Path(record["path"]).write_text("{}")
        with self.assertRaisesRegex(InvalidEvidence, "SHA mismatch"):
            context(plan, record["sha256"])

    def test_each_plan_identity_field_is_bound_to_external_anchor(self):
        _, record, plan = self.prepared()
        for field in COPIED_FIELDS:
            changed = deepcopy(plan)
            changed[field] = "changed"
            with self.subTest(field=field), self.assertRaisesRegex(InvalidEvidence, "identity differ"):
                context(changed, record["sha256"])

    def test_plan_cannot_self_authorize_a_new_anchor_sha(self):
        anchor, original, plan = self.prepared()
        anchor["expected"]["files"] += 1
        replacement = self.store(anchor, "self-proposed-anchor.json")
        plan["anchor"] = replacement
        with self.assertRaisesRegex(InvalidEvidence, "external anchor SHA mismatch"):
            context(plan, original["sha256"])

    def test_expected_counts_and_integer_totals_are_checked(self):
        original = self.make_anchor()
        for field in ("source_count", "objects", "raw_profiles", "files", "function_records"):
            anchor = deepcopy(original)
            anchor["expected"][field] += 1
            record = self.store(anchor)
            with self.subTest(field=field), self.assertRaises(InvalidEvidence):
                load_anchor(record, record["sha256"])
        for invalid in (True, -1, 2):
            anchor = deepcopy(original)
            anchor["expected"]["totals"]["lines"]["covered"] = invalid
            record = self.store(anchor)
            with self.subTest(invalid=invalid), self.assertRaises(InvalidEvidence):
                load_anchor(record, record["sha256"])

    def test_review_and_referenced_evidence_hashes_are_required(self):
        original = self.make_anchor()
        for field in ("review_evidence", "evidence"):
            anchor = deepcopy(original)
            if field == "review_evidence":
                anchor[field].pop("sha256")
            else:
                anchor[field][0].pop("sha256")
            record = self.store(anchor)
            with self.subTest(field=field), self.assertRaises(InvalidEvidence):
                load_anchor(record, record["sha256"])
        anchor = deepcopy(original)
        anchor["evidence"] = []
        record = self.store(anchor)
        with self.assertRaisesRegex(InvalidEvidence, "missing baseline"):
            load_anchor(record, record["sha256"])

    def test_scope_and_original_ignore_cannot_be_narrowed(self):
        original = self.make_anchor()
        for field, value in (("scope", "package-only"), ("ignore_filename_regex", ".*")):
            anchor = deepcopy(original)
            anchor[field] = value
            record = self.store(anchor)
            with self.subTest(field=field), self.assertRaises(InvalidEvidence):
                load_anchor(record, record["sha256"])

    def test_baseline_counters_must_match_per_file_totals(self):
        anchor = self.make_anchor()
        value = json.loads(Path(anchor["baseline"]["json"]["path"]).read_text())
        value["data"][0]["files"][0]["summary"]["lines"]["covered"] = 0
        anchor["baseline"]["json"] = self.store(value, "inconsistent-baseline.json")
        record = self.store(anchor)
        with self.assertRaisesRegex(InvalidEvidence, "file total mismatch"):
            load_anchor(record, record["sha256"])

    def test_omitting_original_object_or_profile_is_rejected(self):
        _, record, plan = self.prepared()
        for field in ("objects", "profiles", "auxiliary_profiles"):
            changed = deepcopy(plan)
            changed["producers"][0][field] = []
            with self.subTest(field=field), self.assertRaises(InvalidEvidence):
                validate(changed, record["sha256"])

    def test_workspace_member_omission_is_rejected(self):
        anchor = self.make_anchor()
        anchor["workspace_manifests"].pop()
        record = self.store(anchor)
        with self.assertRaisesRegex(InvalidEvidence, "member omitted/added"):
            prepare_reviewed(record["path"], record["sha256"])

    def test_new_source_cannot_reuse_anchor(self):
        _, record, plan = self.prepared()
        source = Path(plan["workspace"]) / "member-0/code.rs"
        source.write_text("changed")
        with self.assertRaisesRegex(InvalidEvidence, "source SHA mismatch"):
            validate(plan, record["sha256"])

    def test_snapshot_cannot_omit_an_existing_workspace_rust_source(self):
        anchor = self.make_anchor()
        snapshot = json.loads(Path(anchor["source_snapshot"]["path"]).read_text())
        snapshot.pop("member-0/code.rs")
        anchor["source_snapshot"] = self.store(snapshot, "shortened-snapshot.json")
        anchor["expected"]["source_count"] -= 1
        capture = json.loads(Path(anchor["baseline"]["capture"]["path"]).read_text())
        capture["source_snapshot"] = anchor["source_snapshot"]["path"]
        anchor["baseline"]["capture"] = self.store(capture, "shortened-capture.json")
        record = self.store(anchor)
        with self.assertRaisesRegex(InvalidEvidence, "Rust source omitted/added"):
            prepare_reviewed(record["path"], record["sha256"])

    def test_old_snapshot_native_producer_cannot_be_added(self):
        _, record, plan = self.prepared()
        native = deepcopy(plan["producers"][0])
        native.update({"id": "native", "kind": "native", "source_snapshot_sha256": "old"})
        plan["expected_producers"].append("native")
        plan["producers"].append(native)
        with self.assertRaisesRegex(InvalidEvidence, "producer source/compiler differs"):
            validate(plan, record["sha256"])

    def test_legacy_fixed_case_is_not_relaxed(self):
        anchor, record, plan = self.prepared()
        capture = json.loads(Path(anchor["baseline"]["capture"]["path"]).read_text())
        with self.assertRaisesRegex(InvalidEvidence, "24 objects"):
            captured_sets(capture)
        with self.assertRaisesRegex(InvalidEvidence, "628-source"):
            check_sources(plan)
        legacy = deepcopy(plan)
        legacy["schema"] = SCHEMA
        legacy.pop("anchor")
        expected = context(legacy)
        self.assertEqual((expected["objects"], expected["raw_profiles"], expected["files"],
                          expected["function_records"]), (24, 25, 146, 5860))
        with self.assertRaisesRegex(InvalidEvidence, "anchor override"):
            context(legacy, record["sha256"])

    def test_v3_collect_without_external_anchor_sha_stops_before_llvm(self):
        _, _, plan = self.prepared()
        record = self.store(plan, "plan.json")
        stderr = io.StringIO()
        with redirect_stderr(stderr), patch("subprocess.run") as invoked:
            result = main(["collect", "--manifest", record["path"], "--manifest-sha256",
                           record["sha256"], "--output", str(self.root / "no-output")])
        self.assertEqual(result, 2)
        self.assertIn("external reviewed anchor SHA", stderr.getvalue())
        invoked.assert_not_called()


if __name__ == "__main__":
    unittest.main()
