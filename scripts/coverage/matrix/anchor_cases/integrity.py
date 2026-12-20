"""Reviewed-anchor evidence integrity UNIT tests."""

from contextlib import redirect_stderr
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

from artifacts import InvalidEvidence, check_sources
from coverage_data import document
from matrix import main
from plan import SCHEMA, captured_sets, context, prepare_reviewed, validate
from reviewed_anchor import load_anchor
from test_reviewed_anchor import AnchorFixtureCase


class AnchorIntegrityTests(AnchorFixtureCase):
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
