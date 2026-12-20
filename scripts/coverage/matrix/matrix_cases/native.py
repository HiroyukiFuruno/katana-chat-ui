"""Native evidence contract UNIT tests."""

import json
from pathlib import Path
import unittest

from artifacts import InvalidEvidence, artifact, checked_json
from native_evidence import validate_native
from test_matrix import FixtureCase


class NativeEvidenceTests(FixtureCase):
    def bundle(self, normal=True, source="source-sha", remap=True, binary=True, linked=True):
        from unit_canonical_fixture import UnitFixture
        directory = self.root / "four-role"
        directory.mkdir(exist_ok=True)
        fixture = UnitFixture(directory, False)
        producer = fixture.plan["producers"][1]
        plan = fixture.plan
        if not normal:
            self.mutate_identity(producer, "storybook-probe-result.json", "normal_close", False)
        if source != "source-sha":
            self.mutate_identity(producer, "source-before.json", "files", {"UNIT_changed": source})
        if not remap:
            self.mutate_identity(producer, "build-environment.json", "RUSTFLAGS", "")
        if not binary:
            self.mutate_identity(producer, "storybook-probe-result.json", "binary_sha256", "other")
        if not linked:
            path = Path(producer["evidence"][0]["path"])
            value = json.loads(path.read_text())
            value["evidence"][0]["sha256"] = "invalid"
            path.write_text(json.dumps(value))
            producer["evidence"][0] = artifact(path)
        return producer, plan

    def mutate_identity(self, producer, name, field, value):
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
        snapshot = checked_json(plan["source_snapshot"])
        for name in ("source-before.json", "source-after.json"):
            with self.subTest(name=name):
                self.mutate_identity(producer, name, "files", dict(snapshot, **{"extra.rs": "extra"}))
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
