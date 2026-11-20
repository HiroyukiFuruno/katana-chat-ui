"""UNIT collector fixtures only: no LLVM, Git or CI execution."""
import argparse
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from common import InvalidEvidence, PRODUCERS, artifact, save_json
from review_pins import PinnedReview, collect_pinned
from required import admit, verify_candidate
from safe_output import fresh_output


class PinTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        records = {}
        for name in ("anchor", "plan", "source_snapshot", "anchor-review", "plan-review"):
            path = self.root / (name + ".json")
            save_json(path, {})
            records[name] = artifact(path)
        value = {"schema": "root-coverage-review-v1", "candidate_head": None, "base_head": "b" * 40,
                 "scope": "workspace/all-features", "draft_pr": None, "required_producers": list(PRODUCERS),
                 **{name: records[name] for name in ("anchor", "plan", "source_snapshot")},
                 "reviews": {"anchor": records["anchor-review"], "plan": records["plan-review"]}}
        self.path = self.root / "receipt.json"
        save_json(self.path, value)
        self.record = artifact(self.path)
        self.pins = {name: records[name]["sha256"] for name in ("anchor", "plan", "source_snapshot")}

    def frozen(self):
        return PinnedReview(self.path, self.record["sha256"], self.pins)

    def test_unit_collector_keeps_initial_external_identity(self):
        frozen = self.frozen()
        self.assertEqual(collect_pinned(frozen, lambda: {"unit": "no real coverage"}),
                         {"unit": "no real coverage"})
        self.assertEqual(frozen.receipt, self.record)

    def test_unit_collector_receipt_toctou_rejected(self):
        frozen = self.frozen()
        def collector():
            self.path.write_text(self.path.read_text() + " ")
            return {"UNIT": True}
        with self.assertRaises(InvalidEvidence):
            collect_pinned(frozen, collector)
        self.assertEqual(frozen.receipt, self.record)
        self.assertNotEqual(artifact(self.path), frozen.receipt)

    def test_unit_collector_plan_review_toctou_rejected(self):
        frozen = self.frozen()
        def collector():
            (self.root / "plan-review.json").write_text('{"changed":true}')
        with self.assertRaises(InvalidEvidence):
            collect_pinned(frozen, collector)

    def test_each_external_pin_is_mandatory_and_no_legacy_receipt(self):
        for name in self.pins:
            for value in (None, "", "0" * 64):
                with self.subTest(name=name, value=value), self.assertRaises(InvalidEvidence):
                    PinnedReview(self.path, self.record["sha256"], dict(self.pins, **{name: value}))
        with self.assertRaises(InvalidEvidence):
            PinnedReview(self.path, None, self.pins)

    def test_formal_entry_fails_closed_without_any_caller_override(self):
        with patch("required.collect") as collector, self.assertRaises(InvalidEvidence):
            admit(argparse.Namespace())
        collector.assert_not_called()
        with patch.dict("os.environ", {"GITHUB_ACTIONS": "true"}), self.assertRaises(InvalidEvidence):
            verify_candidate(argparse.Namespace())


class OutputTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.allowed = self.root / "tmp"
        self.allowed.mkdir()

    def test_fresh_nested_output_in_root_accepted_without_creating_it(self):
        out = self.allowed / "new" / "capture"
        self.assertEqual(fresh_output(out, [self.allowed]), out)
        self.assertFalse(out.exists())

    def test_parent_traversal_and_outside_absolute_refused(self):
        for out in (self.allowed / ".." / "outside", self.root / "outside"):
            with self.subTest(out=out), self.assertRaises(InvalidEvidence):
                fresh_output(out, [self.allowed])

    def test_parent_symlink_outside_and_inside_refused(self):
        outside = self.root / "outside"
        outside.mkdir()
        inside = self.allowed / "inside"
        inside.mkdir()
        for name, target in (("outside-link", outside), ("inside-link", inside)):
            link = self.allowed / name
            link.symlink_to(target, target_is_directory=True)
            with self.subTest(name=name), self.assertRaises(InvalidEvidence):
                fresh_output(link / "capture", [self.allowed])
        self.assertFalse((outside / "capture").exists())
        self.assertFalse((inside / "capture").exists())

    def test_existing_file_dir_input_and_source_overlaps_refused(self):
        source = self.allowed / "source"
        source.mkdir()
        sealed = source / "receipt.json"
        sealed.write_text("sealed")
        for out in (source, sealed, source / "new"):
            with self.subTest(out=out), self.assertRaises(InvalidEvidence):
                fresh_output(out, [self.allowed], [source])
        with self.assertRaises(InvalidEvidence):
            fresh_output(self.allowed / "new", [self.allowed], [self.allowed / "new" / "input.json"])
        self.assertEqual(sealed.read_text(), "sealed")
