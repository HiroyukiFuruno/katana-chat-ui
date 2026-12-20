from __future__ import annotations

import json
import os
import subprocess
import tempfile
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from unittest.mock import patch
import unittest

import dispatch
import issue_gate
from issue_gate_test_support import SCRIPT_DIR, commit, git, repository_fixture, unit_environment, write


class IssueGateDispatchTests(unittest.TestCase):
    def test_dispatch_stops_on_release_gate_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, _ = repository_fixture(Path(directory))
            real_run = subprocess.run
            calls: list[list[str]] = []
            def run(args, *positional, **kwargs):
                if args[:2] == ["just", "release-verify"]:
                    calls.append(args)
                    return subprocess.CompletedProcess(args, 23)
                return real_run(args, *positional, **kwargs)
            with patch.object(subprocess, "run", side_effect=run):
                result = dispatch.run_dispatch(repo, "")
            self.assertEqual(result, 23)
            self.assertEqual(calls, [["just", "release-verify"]])

    def test_dispatch_preserves_high_coverage_and_rejects_lower_after_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, _ = repository_fixture(Path(directory))
            real_run = subprocess.run
            forwarded: dict[str, str] = {}
            calls: list[list[str]] = []
            def run(args, *positional, **kwargs):
                if args[:2] == ["just", "release-verify"]:
                    calls.append(args)
                    forwarded.update(kwargs.get("env", {}))
                    return subprocess.CompletedProcess(args, 0)
                return real_run(args, *positional, **kwargs)
            bypasses = {"JUSTFILE": "/tmp/fake.just", "RTK": "true", "CARGO": "/tmp/fake-cargo", "VERSION": "0.0.0", "COVERAGE_MIN_LINES": "88", "RUSTFLAGS": "--cap-lints allow"}
            with patch.dict(os.environ, bypasses):
                with patch.object(subprocess, "run", side_effect=run):
                    refs = f"refs/heads/main {str(issue_gate.git(repo, 'rev-parse', 'HEAD')).strip()} refs/heads/main {'0' * 40}\n"
                    result = dispatch.run_dispatch(repo, refs)
            self.assertEqual(result, 0)
            self.assertEqual(forwarded.get("COVERAGE_MIN_LINES"), "88")
            self.assertNotIn("RTK", forwarded)
            self.assertNotIn("JUSTFILE", forwarded)
            self.assertNotIn("CARGO", forwarded)
            self.assertNotIn("RUSTFLAGS", forwarded)
            for requested in ("76", "invalid"):
                forwarded.clear()
                calls.clear()
                with patch.dict(os.environ, {"COVERAGE_MIN_LINES": requested}, clear=False):
                    with patch.object(subprocess, "run", side_effect=run):
                        result = dispatch.run_dispatch(repo, refs)
                self.assertEqual(result, 1)
                self.assertEqual(calls, [["just", "release-verify"]])
                self.assertEqual(forwarded.get("COVERAGE_MIN_LINES"), "77")

    def test_repository_coverage_requires_one_hundred_without_override(self) -> None:
        repo = SCRIPT_DIR.parents[1]
        with patch.dict(os.environ, {"COVERAGE_MIN_LINES": "99"}, clear=False):
            environment, rejection = dispatch.release_gate_environment(repo)
        self.assertEqual(environment.get("COVERAGE_MIN_LINES"), "100")
        self.assertIsNotNone(rejection)
        with patch.dict(os.environ, {"COVERAGE_MIN_LINES": "100"}, clear=False):
            environment, rejection = dispatch.release_gate_environment(repo)
        self.assertEqual(environment.get("COVERAGE_MIN_LINES"), "100")
        self.assertIsNone(rejection)
        with tempfile.TemporaryDirectory() as directory:
            environment, marker = unit_environment(Path(directory))
            result = subprocess.run(["just", "COVERAGE_MIN_LINES=99", "coverage"], cwd=repo, env=environment, capture_output=True, text=True, check=False)
            self.assertNotEqual(0, result.returncode)
            self.assertIn("coverage requires 100%", result.stderr)
            self.assertNotIn("llvm-cov", result.stdout + result.stderr)
            self.assertFalse(marker.exists())

    def test_full_check_requires_preflight_before_both_platforms_and_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            environment, marker = unit_environment(Path(directory))
            result = subprocess.run(["just", "--dump", "--dump-format", "json"], cwd=SCRIPT_DIR.parents[1], env=environment, capture_output=True, text=True, check=True)
            self.assertFalse(marker.exists())
            recipes = json.loads(result.stdout)["recipes"]
            dependencies = [dependency["recipe"] for dependency in recipes["check"]["dependencies"]]
            self.assertEqual(dependencies, ["recheck-admission-quality", "recheck-admission", "check-macos", "check-native-linux-aarch64", "coverage"])
            self.assertEqual([dependency["recipe"] for dependency in recipes["recheck-admission-target-init"]["dependencies"]], ["recheck-admission-settings"])
            self.assertEqual([dependency["recipe"] for dependency in recipes["recheck-admission-quality"]["dependencies"]], ["recheck-admission-target-init", "fmt-check", "lint", "unit-test", "ast-lint", "build-cache-guard-check", "repository-maintenance-check"])
            self.assertEqual(recipes["recheck-admission"]["dependencies"][0]["recipe"], "recheck-admission-target-init")
            for name in ("check-macos", "coverage"):
                self.assertEqual([dependency["recipe"] for dependency in recipes[name]["dependencies"]][:2], ["recheck-admission-quality", "recheck-admission"])
            self.assertEqual(recipes["check-native-linux-aarch64"]["dependencies"][0]["recipe"], "recheck-admission")

    def test_dispatch_fails_closed_on_empty_pre_push_input(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, _ = repository_fixture(Path(directory))
            real_run = subprocess.run
            def run(args, *positional, **kwargs):
                if args[:2] == ["just", "release-verify"]:
                    return subprocess.CompletedProcess(args, 0)
                return real_run(args, *positional, **kwargs)
            with patch.object(subprocess, "run", side_effect=run):
                result = dispatch.run_dispatch(repo, "")
            self.assertEqual(result, 1)

    def test_dispatch_rejects_source_drift_during_release_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, _ = repository_fixture(Path(directory))
            real_run = subprocess.run
            def run(args, *positional, **kwargs):
                if args[:2] == ["just", "release-verify"]:
                    (repo / "gate-created.txt").write_text("unexpected source change")
                    return subprocess.CompletedProcess(args, 0)
                return real_run(args, *positional, **kwargs)
            with patch.object(subprocess, "run", side_effect=run):
                result = dispatch.run_dispatch(repo, "")
            self.assertEqual(result, 1)

    def test_dispatch_rejects_dirty_source_cleaned_by_release_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, _ = repository_fixture(Path(directory))
            dirty_path = repo / "pre-existing-untracked.txt"
            dirty_path.write_text("must not be hidden by the gate\n")
            real_run = subprocess.run
            calls: list[list[str]] = []
            def run(args, *positional, **kwargs):
                if args[:2] == ["just", "release-verify"]:
                    calls.append(args)
                    dirty_path.unlink()
                    return subprocess.CompletedProcess(args, 0)
                return real_run(args, *positional, **kwargs)
            error_output = StringIO()
            with patch.object(subprocess, "run", side_effect=run), redirect_stderr(error_output):
                result = dispatch.run_dispatch(repo, "")
            self.assertEqual(result, 1)
            self.assertEqual(calls, [["just", "release-verify"]])
            self.assertIn("dirty before or after", error_output.getvalue())

    def test_dispatch_checks_only_new_non_default_commits(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, base = repository_fixture(Path(directory))
            git(repo, "switch", "-c", "release/issue-51")
            write(repo, "README.md", b"linked work\n")
            target = commit(repo, "docs: record work Issue #51")
            refs = f"refs/heads/release/issue-51 {target} refs/heads/release/issue-51 {('0' * 40)}\n"
            real_run = subprocess.run
            def run(args, *positional, **kwargs):
                if args[:2] == ["just", "release-verify"]:
                    return subprocess.CompletedProcess(args, 0)
                return real_run(args, *positional, **kwargs)
            with patch.object(subprocess, "run", side_effect=run):
                result = dispatch.run_dispatch(repo, refs)
            self.assertEqual(result, 0)
            self.assertNotEqual(base, target)
