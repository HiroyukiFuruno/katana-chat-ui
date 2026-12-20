from __future__ import annotations

import json
import tempfile
import issue_gate
from pathlib import Path
from issue_gate_test_support import BASE_LOCK, BASE_MANIFEST, commit, evidence_for, evidence_for_scope, git, lock_with_versions, repository_fixture, write
import unittest


class IssueGateDependencyExtraTests(unittest.TestCase):
    def test_owner_can_be_selected_from_union_across_two_commits(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, base = repository_fixture(Path(directory))
            git(repo, "switch", "-c", "release/issue-3-union")
            write(repo, "Cargo.toml", BASE_MANIFEST + b"\n# preparation tracked by Issue #13\n")
            preparation = commit(repo, "chore: prepare dependency scope Issue #13")
            target_manifest = BASE_MANIFEST.replace(b'alpha = "1"', b'alpha = "2"')
            target_lock = lock_with_versions("2.0.0", "1.0.0")
            write(repo, "Cargo.toml", target_manifest)
            write(repo, "Cargo.lock", target_lock)
            write(repo, "issues/3/dependency-update-evidence.json", evidence_for_scope(repo, "Cargo.toml", "Cargo.lock", ["Cargo.lock", "Cargo.toml"], BASE_MANIFEST, BASE_LOCK))
            target = commit(repo, "deps: update alpha Issue #3")
            commits = str(issue_gate.git(repo, "rev-list", "--reverse", f"{base}..{target}")).splitlines()
            messages = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in commits}
            self.assertEqual(commits, [preparation, target])
            self.assertTrue(issue_gate.validate_dependency_updates(repo, base, target, commits, messages))

    def test_multi_issue_scope_with_two_evidence_owners_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, base = repository_fixture(Path(directory))
            target_lock = lock_with_versions("2.0.0", "1.0.0")
            write(repo, "Cargo.toml", BASE_MANIFEST.replace(b'alpha = "1"', b'alpha = "2"'))
            write(repo, "Cargo.lock", target_lock)
            for issue_id in (42, 43):
                write(repo, f"issues/{issue_id}/dependency-update-evidence.json", evidence_for_scope(repo, "Cargo.toml", "Cargo.lock", ["Cargo.lock", "Cargo.toml"], BASE_MANIFEST, BASE_LOCK))
            target = commit(repo, "deps: update alpha Issue #42 Issue #43")
            commits = str(issue_gate.git(repo, "rev-list", "--reverse", f"{base}..{target}")).splitlines()
            messages = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in commits}
            with self.assertRaisesRegex(issue_gate.GateError, "ambiguous dependency evidence owner"):
                issue_gate.validate_dependency_updates(repo, base, target, commits, messages)

    def test_multi_issue_scope_without_matching_evidence_owner_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, base = repository_fixture(Path(directory))
            target_lock = lock_with_versions("2.0.0", "1.0.0")
            write(repo, "Cargo.toml", BASE_MANIFEST.replace(b'alpha = "1"', b'alpha = "2"'))
            write(repo, "Cargo.lock", target_lock)
            write(repo, "issues/42/dependency-update-evidence.json", evidence_for_scope(repo, "Cargo.toml", "Cargo.lock", ["Cargo.lock", "Cargo.toml"], BASE_MANIFEST, BASE_LOCK))
            target = commit(repo, "deps: update alpha Issue #41 Issue #43")
            commits = str(issue_gate.git(repo, "rev-list", "--reverse", f"{base}..{target}")).splitlines()
            messages = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in commits}
            with self.assertRaisesRegex(issue_gate.GateError, "no uniquely referenced dependency-update-evidence.json owner"):
                issue_gate.validate_dependency_updates(repo, base, target, commits, messages)

    def test_lock_only_format_change_without_package_delta_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, base = repository_fixture(Path(directory))
            target_lock = BASE_LOCK + b"\n"
            write(repo, "Cargo.lock", target_lock)
            write(repo, "issues/48/dependency-update-evidence.json", evidence_for_scope(repo, "Cargo.toml", "Cargo.lock", ["Cargo.lock"], BASE_MANIFEST, BASE_LOCK))
            target = commit(repo, "deps: change lock formatting Issue #48")
            commits = str(issue_gate.git(repo, "rev-list", "--reverse", f"{base}..{target}")).splitlines()
            messages = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in commits}
            with self.assertRaisesRegex(issue_gate.GateError, "neither a package change nor an actual manifest change"):
                issue_gate.validate_dependency_updates(repo, base, target, commits, messages)

    def test_lock_only_change_still_requires_same_range_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, base = repository_fixture(Path(directory))
            git(repo, "switch", "-c", "release/issue-44")
            target_lock = lock_with_versions("1.0.0", "2.0.0")
            write(repo, "Cargo.lock", target_lock)
            write(repo, "issues/44/dependency-update-evidence.json", evidence_for(repo, ["Cargo.lock"], target_lock, alpha="1.0.0", transitive="2.0.0"))
            target = commit(repo, "deps: update transitive crate Issue #44")
            commits = str(issue_gate.git(repo, "rev-list", "--reverse", f"{base}..{target}")).splitlines()
            messages = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in commits}
            self.assertTrue(issue_gate.validate_dependency_updates(repo, base, target, commits, messages))
            git(repo, "switch", "-c", "release/issue-45", base)
            write(repo, "Cargo.lock", lock_with_versions("1.0.0", "3.0.0"))
            target_without = commit(repo, "deps: update transitive crate Issue #45")
            commits_without = str(issue_gate.git(repo, "rev-list", "--reverse", f"{base}..{target_without}")).splitlines()
            messages_without = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in commits_without}
            with self.assertRaisesRegex(issue_gate.GateError, "dependency-update-evidence.json"):
                issue_gate.validate_dependency_updates(repo, base, target_without, commits_without, messages_without)

    def test_local_workspace_package_patch_bump_requires_exact_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, base = repository_fixture(Path(directory))
            git(repo, "switch", "-c", "release/issue-46")
            manifest = BASE_MANIFEST.replace(b'version = "0.1.0"', b'version = "0.1.1"', 1)
            target_lock = BASE_LOCK.replace(b'name = "sample"\nversion = "0.1.0"', b'name = "sample"\nversion = "0.1.1"', 1)
            write(repo, "Cargo.toml", manifest)
            write(repo, "Cargo.lock", target_lock)
            write(repo, "issues/46/dependency-update-evidence.json", evidence_for(repo, ["Cargo.lock", "Cargo.toml"], target_lock, alpha="1.0.0", transitive="1.0.0", local_sample_version="0.1.1"))
            target = commit(repo, "release: patch local package Issue #46")
            commits = str(issue_gate.git(repo, "rev-list", "--reverse", f"{base}..{target}")).splitlines()
            messages = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in commits}
            self.assertTrue(issue_gate.validate_dependency_updates(repo, base, target, commits, messages))
            evidence = json.loads((repo / "issues/46/dependency-update-evidence.json").read_text())
            evidence["scopes"][0]["transitive_changes"][0]["to"] = "0.1.9"
            write(repo, "issues/46/dependency-update-evidence.json", (json.dumps(evidence) + "\n").encode())
            tampered = commit(repo, "docs: mismatch local package evidence Issue #46")
            tampered_commits = str(issue_gate.git(repo, "rev-list", "--reverse", f"{base}..{tampered}")).splitlines()
            tampered_messages = {item: str(issue_gate.git(repo, "show", "-s", "--format=%B", item)) for item in tampered_commits}
            with self.assertRaisesRegex(issue_gate.GateError, "transitive_changes does not match"):
                issue_gate.validate_dependency_updates(repo, base, tampered, tampered_commits, tampered_messages)

    def test_cargo_lock_rejects_invalid_source_fields(self) -> None:
        lock = b'[[package]]\nname = "sample"\nversion = "0.1.0"\nsource = 42\n'
        with self.assertRaisesRegex(issue_gate.GateError, "invalid source"):
            issue_gate._cargo_packages(lock, "Cargo.lock")
