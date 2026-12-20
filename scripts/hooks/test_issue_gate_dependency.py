from __future__ import annotations

import json
import tempfile
import issue_gate
from unittest.mock import patch
import unittest
from pathlib import Path

from issue_gate_test_support import BASE_MANIFEST, BASE_LOCK, commit, evidence_for, evidence_for_scope, git, lock_with_versions, repository_fixture, write


class IssueGateDependencyTests(unittest.TestCase):
    def test_issue_reference_requires_positive_number(self) -> None:
        self.assertEqual(issue_gate.issue_numbers("fix: use API; Issue #23"), {23})
        self.assertEqual(issue_gate.issue_numbers("fix: update #0"), set())
        self.assertEqual(issue_gate.issue_numbers("issue-0"), set())
        self.assertEqual(issue_gate.issue_numbers("other/repo#123"), set())
        self.assertEqual(issue_gate.issue_numbers("other/issue#123"), set())
        self.assertEqual(issue_gate.issue_numbers("see https://github.com/other/repo/issues/123#45"), set())
        self.assertEqual(issue_gate.issue_numbers("fix: local #123"), {123})
        self.assertEqual(issue_gate.issue_numbers("fix: local Issue #123"), {123})

    def test_commit_message_gate_requires_issue_on_release_branch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, _ = repository_fixture(Path(directory))
            git(repo, "switch", "-c", "release/v1.2.3")
            with self.assertRaisesRegex(issue_gate.GateError, "positive Issue reference"):
                issue_gate.check_commit_message(repo, "fix: no reference")
            with patch.dict("os.environ", {"KATANA_HOOK_BRANCH_OVERRIDE": "main", "KATANA_HOOK_COMMIT_SUBJECT_OVERRIDE": "fix #1"}):
                with self.assertRaisesRegex(issue_gate.GateError, "positive Issue reference"):
                    issue_gate.check_commit_message(repo, "fix: no reference")
            for foreign_only in ("chore: external link other/repo#17", "chore: external link other/issue#17", "docs: see https://github.com/other/repo/issues/17#45"):
                with self.subTest(message=foreign_only), self.assertRaisesRegex(issue_gate.GateError, "positive Issue reference"):
                    issue_gate.check_commit_message(repo, foreign_only)
            issue_gate.check_commit_message(repo, "fix: linked #17")
            git(repo, "switch", "main")
            issue_gate.check_commit_message(repo, "chore: default branch commit")

    def test_manifest_and_lock_changes_require_exact_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, base = repository_fixture(Path(directory))
            git(repo, "switch", "-c", "release/issue-42")
            target_lock = lock_with_versions("2.0.0", "2.0.0")
            write(repo, "Cargo.toml", BASE_MANIFEST.replace(b'alpha = "1"', b'alpha = "2"'))
            write(repo, "Cargo.lock", target_lock)
            write(repo, "issues/42/dependency-update-evidence.json", evidence_for(repo, ["Cargo.lock", "Cargo.toml"], target_lock, alpha="2.0.0", transitive="2.0.0"))
            target = commit(repo, "deps: update alpha Issue #42")
            commits = str(issue_gate.git(repo, "rev-list", "--reverse", f"{base}..{target}")).splitlines()
            messages = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in commits}
            self.assertTrue(issue_gate.validate_dependency_updates(repo, base, target, commits, messages))
            evidence = json.loads((repo / "issues/42/dependency-update-evidence.json").read_text())
            evidence["scopes"][0]["direct_changes"][0]["to"] = "9.9.9"
            write(repo, "issues/42/dependency-update-evidence.json", (json.dumps(evidence) + "\n").encode())
            tampered = commit(repo, "docs: alter evidence Issue #42")
            tampered_commits = str(issue_gate.git(repo, "rev-list", "--reverse", f"{base}..{tampered}")).splitlines()
            tampered_messages = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in tampered_commits}
            with self.assertRaisesRegex(issue_gate.GateError, "direct_changes does not match"):
                issue_gate.validate_dependency_updates(repo, base, tampered, tampered_commits, tampered_messages)
            evidence_only = str(issue_gate.git(repo, "rev-list", "--reverse", f"{target}..{tampered}")).splitlines()
            evidence_only_messages = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in evidence_only}
            with self.assertRaisesRegex(issue_gate.GateError, "evidence must change in the same range"):
                issue_gate.validate_dependency_updates(repo, target, tampered, evidence_only, evidence_only_messages)

    def test_manifest_only_equivalent_requirement_change_allows_empty_lock_diff(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, base = repository_fixture(Path(directory))
            manifest = BASE_MANIFEST.replace(b'alpha = "1"', b'alpha = "=1.0.0"')
            write(repo, "Cargo.toml", manifest)
            write(repo, "issues/47/dependency-update-evidence.json", evidence_for_scope(repo, "Cargo.toml", "Cargo.lock", ["Cargo.toml"], BASE_MANIFEST, BASE_LOCK))
            target = commit(repo, "deps: normalize alpha requirement Issue #47")
            commits = str(issue_gate.git(repo, "rev-list", "--reverse", f"{base}..{target}")).splitlines()
            messages = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in commits}
            self.assertTrue(issue_gate.validate_dependency_updates(repo, base, target, commits, messages))

    def test_multi_issue_commit_maps_scopes_to_their_unique_evidence_owners(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, base = repository_fixture(Path(directory))
            root_manifest = BASE_MANIFEST.replace(b'alpha = "1"', b'alpha = "2"')
            root_lock = lock_with_versions("2.0.0", "1.0.0")
            child_manifest = BASE_MANIFEST.replace(b'name = "sample"', b'name = "child"').replace(b'alpha = "1"', b'alpha = "3"')
            child_lock = lock_with_versions("3.0.0", "1.0.0").replace(b'name = "sample"', b'name = "child"')
            write(repo, "Cargo.toml", root_manifest)
            write(repo, "Cargo.lock", root_lock)
            write(repo, "child/Cargo.toml", child_manifest)
            write(repo, "child/Cargo.lock", child_lock)
            write(repo, "issues/42/dependency-update-evidence.json", evidence_for_scope(repo, "Cargo.toml", "Cargo.lock", ["Cargo.lock", "Cargo.toml"], BASE_MANIFEST, BASE_LOCK))
            write(repo, "issues/43/dependency-update-evidence.json", evidence_for_scope(repo, "child/Cargo.toml", "child/Cargo.lock", ["child/Cargo.lock", "child/Cargo.toml"], b"", b""))
            target = commit(repo, "deps: update workspace scopes Issue #42 Issue #43")
            commits = str(issue_gate.git(repo, "rev-list", "--reverse", f"{base}..{target}")).splitlines()
            messages = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in commits}
            self.assertTrue(issue_gate.validate_dependency_updates(repo, base, target, commits, messages))
