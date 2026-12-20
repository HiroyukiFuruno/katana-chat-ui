"""Artifact, CLI and profile-closure UNIT tests."""

import io
from pathlib import Path
import subprocess
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

from artifacts import (InvalidEvidence, artifact, check_artifact, check_profile_closure,
                       check_sources, read_json, save_json)
from coverage_data import source_identity
from llvm_tools import LLVM
from matrix import arguments, main
from plan import _same_artifacts, captured_sets
from test_matrix import FixtureCase, coverage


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
