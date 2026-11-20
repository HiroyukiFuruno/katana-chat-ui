"""Unit fixtures only; do not call these real Rust/LLVM coverage evidence."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from common import FIXTURE, LOCKS, MEMBERS, PRODUCERS, artifact, save_json, threshold
from common import InvalidEvidence
from plan import COMPILER
from required_policy import required_scope, review_receipt
from required import arguments, final_result, main
from test_matrix import coverage
from coverage_data import strict_gate


class RequiredPolicyTests(unittest.TestCase):
    def fixture(self):
        plan = {"schema": "coverage-matrix-plan-v3", "compiler": COMPILER, "workspace": "/unit/workspace",
            "expected_producers": list(PRODUCERS), "source_snapshot": {"sha256": "a" * 64},
            "producers": [{"id": PRODUCERS[0], "kind": "baseline", "source_snapshot_sha256": "a" * 64},
                          {"id": PRODUCERS[1], "kind": "native", "source_snapshot_sha256": "a" * 64}]}
        sources = {**{name: "a" * 64 for name in LOCKS}, FIXTURE: "f" * 64}
        scope = {"members": ["/unit/workspace/" + member for member in MEMBERS]}
        return plan, sources, scope

    def test_all_seven_members_and_locks_and_both_producers_are_required(self):
        plan, sources, scope = self.fixture()
        required_scope(plan, sources, scope)
        for lock in LOCKS:
            reduced = dict(sources)
            reduced.pop(lock)
            with self.subTest(lock=lock), self.assertRaises(InvalidEvidence):
                required_scope(plan, reduced, scope)
        for member in scope["members"]:
            with self.subTest(member=member), self.assertRaises(InvalidEvidence):
                required_scope(plan, sources, {"members": [p for p in scope["members"] if p != member]})

    def test_legacy_mac_only_unknown_and_missing_native_refused(self):
        plan, sources, scope = self.fixture()
        for changed in ({"schema": "coverage-matrix-plan-v2"},
                        {"expected_producers": [PRODUCERS[0]]},
                        {"producers": plan["producers"][:1]},
                        {"expected_producers": list(PRODUCERS) + ["unknown"]}):
            with self.subTest(changed=changed), self.assertRaises(InvalidEvidence):
                required_scope(dict(plan, **changed), sources, scope)

    def test_override_and_self_approved_flags_stop_before_admission(self):
        for value in ("99", "101", "99.9", ""):
            with self.subTest(value=value), patch.dict("os.environ", {"COVERAGE_MIN_LINES": value}), \
                 patch("required.admit") as admit, self.assertRaises(InvalidEvidence):
                main([])
            admit.assert_not_called()
        with self.assertRaises(SystemExit):
            arguments(["--approved", "true"])

    def test_final_gate_uses_the_same_official_json_and_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            for covered in (False, True):
                path = Path(directory) / (str(covered) + ".json")
                value = coverage(covered)
                save_json(path, value)
                result = {"official_json": artifact(path), "exit": 0 if covered else 1, **strict_gate(value)}
                final, status = final_result(result)
                self.assertEqual(status, 0 if covered else 1)
                self.assertEqual(final, strict_gate(value))
                with self.assertRaises(InvalidEvidence):
                    final_result(dict(result, exit=1 if covered else 0))
                with self.assertRaises(InvalidEvidence):
                    final_result(dict(result, covered=999999))

    def test_99_percent_and_rounded_100_display_both_exit_one(self):
        with tempfile.TemporaryDirectory() as directory:
            for display in (99.0, 100.0):
                value = coverage(True)
                value["data"][0]["totals"]["lines"].update(count=100, covered=99, percent=display)
                value["data"][0]["files"][0]["summary"]["lines"].update(count=100, covered=99, percent=display)
                path = Path(directory) / (str(display) + ".json")
                save_json(path, value)
                result = {"official_json": artifact(path), "exit": 1, **strict_gate(value)}
                final, status = final_result(result)
                self.assertEqual((final["count"], final["covered"], final["uncovered"], status), (100, 99, 1, 1))
                self.assertFalse(final["admission"])
                with self.assertRaises(InvalidEvidence):
                    final_result(dict(result, exit=0))

    def test_review_pin_cannot_be_changed_inside_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            records = {}
            for name in ("anchor", "plan", "source_snapshot", "anchor-review", "plan-review"):
                path = root / (name + ".json")
                path.write_text("{}")
                records[name] = artifact(path)
            value = {"schema": "root-coverage-review-v1", "candidate_head": "a" * 40, "base_head": "b" * 40,
                "scope": "workspace/all-features", "draft_pr": "https://github.com/owner/repo/pull/1",
                "required_producers": list(PRODUCERS), **{k: records[k] for k in ("anchor", "plan", "source_snapshot")},
                "reviews": {"anchor": records["anchor-review"], "plan": records["plan-review"]}}
            path = root / "review.json"
            save_json(path, value)
            digest = artifact(path)["sha256"]
            pins = {k: records[k]["sha256"] for k in ("anchor", "plan", "source_snapshot")}
            review_receipt(path, digest, pins)
            with self.assertRaises(InvalidEvidence):
                review_receipt(path, "0" * 64, pins)
            for key in pins:
                with self.subTest(key=key), self.assertRaises(InvalidEvidence):
                    review_receipt(path, digest, dict(pins, **{key: "0" * 64}))
            local = dict(value, candidate_head=None, draft_pr=None)
            local_path = root / "local-review.json"
            save_json(local_path, local)
            with patch.dict("os.environ", {"GITHUB_ACTIONS": "false"}):
                review_receipt(local_path, artifact(local_path)["sha256"], pins)
            with patch.dict("os.environ", {"GITHUB_ACTIONS": "true"}), self.assertRaises(InvalidEvidence):
                review_receipt(local_path, artifact(local_path)["sha256"], pins)
            value["approved"] = True
            changed = root / "self-approved.json"
            save_json(changed, value)
            with self.assertRaises(InvalidEvidence):
                review_receipt(changed, artifact(changed)["sha256"], pins)


if __name__ == "__main__":
    unittest.main()
