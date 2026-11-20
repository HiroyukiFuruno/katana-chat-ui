"""Actual preview control flow with UNIT policy/Git/collector seams, never LLVM."""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import test_v2_pins
from common import InvalidEvidence, artifact, save_json
from required import verify_candidate
from test_matrix import coverage
from coverage_data import strict_gate


import unittest


class DriverUnitTests(unittest.TestCase):
    def setUp(self):
        test_v2_pins.PinTests.setUp(self)
        self.source = self.root / "unit-source.rs"
        self.source.write_text("UNIT source only")
        save_json(self.root / "modes.json", {"unit-source.rs": "100644"})
        save_json(self.root / "run.json", {"source_modes": artifact(self.root / "modes.json")})
        save_json(self.root / "capture.json", {"run": artifact(self.root / "run.json")})
        plan = {"schema": "coverage-matrix-plan-v3", "baseline": {"capture": artifact(self.root / "capture.json")},
                "producers": [{"profile_roots": []}, {"profile_roots": []}]}
        (self.root / "plan.json").write_text(json.dumps(plan))
        review = json.loads(self.path.read_text())
        review["plan"] = artifact(self.root / "plan.json")
        self.path.write_text(json.dumps(review))
        self.record = artifact(self.path)
        self.pins["plan"] = review["plan"]["sha256"]
        self.args = SimpleNamespace(review_receipt=str(self.path), review_sha256=self.record["sha256"],
            anchor_sha256=self.pins["anchor"], source_sha256=self.pins["source_snapshot"],
            plan_sha256=self.pins["plan"], output=str(self.root / "tmp/output"))

    def run_unit_driver(self, mutation=None):
        def unit_collector(plan, output, *args, **kwargs):
            output.mkdir(parents=True)
            save_json(output / "official.json", coverage(True))
            result = {"official_json": artifact(output / "official.json"), "exit": 0,
                      **strict_gate(coverage(True))}
            save_json(output / "result.json", result)
            if mutation:
                mutation()
            return result
        with ExitStack() as stack:
            for name in ("bind_review", "validate", "required_scope", "fresh_mac", "fresh_native"):
                stack.enter_context(patch("required." + name))
            stack.enter_context(patch("required.sys.platform", "darwin"))
            stack.enter_context(patch("required.load_anchor", return_value={"expected": {"source_count": 1}, "workspace_manifests": []}))
            stack.enter_context(patch("required.check_sources", return_value={"unit-source.rs": artifact(self.source)["sha256"]}))
            stack.enter_context(patch("required.workspace_sources", return_value={}))
            stack.enter_context(patch("required.bind_reviewed_candidate", return_value={"context": "worktree-quality"}))
            stack.enter_context(patch("required.collect", side_effect=unit_collector))
            return verify_candidate(self.args, self.root)

    def test_actual_preview_path_keeps_original_receipt_and_never_formal(self):
        self.assertEqual(self.run_unit_driver(), 0)
        receipt = json.loads((self.root / "tmp/output/preview-result.json").read_text())
        self.assertEqual(receipt["review_receipt"], self.record)
        self.assertFalse(receipt["formal_admission"])
        self.assertFalse(receipt["required_gate_integrated"])
        self.assertFalse(receipt["release_admission"])

    def test_actual_preview_rejects_receipt_replacement_no_result_written(self):
        with self.assertRaises(InvalidEvidence):
            self.run_unit_driver(lambda: self.path.write_text(self.path.read_text() + " "))
        self.assertFalse((self.root / "tmp/output/preview-result.json").exists())

    def test_actual_preview_rejects_plan_review_replacement_no_result_written(self):
        with self.assertRaises(InvalidEvidence):
            self.run_unit_driver(lambda: (self.root / "plan-review.json").write_text("changed"))
        self.assertFalse((self.root / "tmp/output/preview-result.json").exists())
