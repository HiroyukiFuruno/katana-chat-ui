from __future__ import annotations

from .support import (
    REPOSITORY_ROOT,
    ReleaseCleanupFixture,
    Path,
    StringIO,
    git,
    module,
    patch,
    redirect_stderr,
    run_cleanup_dispatch,
    subprocess,
)


class ReleaseCleanupCase1(ReleaseCleanupFixture):
        def test_release_workflow_cleanup_arguments_follow_event_and_source_branch(self) -> None:
            workflow = (REPOSITORY_ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
            cases = (
                (
                    "manual tag",
                    "workflow_dispatch",
                    "v0.2.2",
                    0,
                    ["--release-tag", "v0.2.2", "--sync-only"],
                ),
                (
                    "release pull request",
                    "pull_request",
                    "release/v0.2.2",
                    0,
                    ["--release-tag", "v0.2.2", "--branch", "release/v0.2.2"],
                ),
                (
                    "default branch",
                    "push",
                    "main",
                    0,
                    ["--release-tag", "v0.2.2", "--sync-only"],
                ),
            )
            for label, event_name, source_branch, exit_code, expected in cases:
                with self.subTest(label=label):
                    result, args = run_cleanup_dispatch(
                        workflow,
                        event_name=event_name,
                        source_branch=source_branch,
                    )
                    self.assertEqual(result.returncode, exit_code, result.stderr)
                    self.assertEqual(args, expected)

            for label, event_name, source_branch in (
                ("non-manual tag event", "push", "v0.2.2"),
                ("unknown branch", "pull_request", "feature/not-release"),
            ):
                with self.subTest(label=label):
                    result, args = run_cleanup_dispatch(
                        workflow,
                        event_name=event_name,
                        source_branch=source_branch,
                    )
                    self.assertEqual(result.returncode, 1)
                    self.assertIsNone(args)
                    self.assertIn("Unrecognized release source branch", result.stderr)

        def test_release_guard_rejects_missing_draft_and_invalid_states(self) -> None:
            real_run = module.run
            states = iter([("false", 0), ("true", 0), ("", 1), ("invalid", 0)])

            def run(args, repo, *, capture=True):
                if args and args[0] == "gh":
                    output, code = next(states)
                    return subprocess.CompletedProcess(args, code, output, "")
                return real_run(args, repo, capture=capture)

            with patch.object(module, "run", side_effect=run):
                module.require_release_published(self.repo, "v1.2.3")
                with self.assertRaisesRegex(module.CleanupError, "draft"):
                    module.require_release_published(self.repo, "v1.2.3")
                with self.assertRaisesRegex(module.CleanupError, "not found"):
                    module.require_release_published(self.repo, "v1.2.3")
                with self.assertRaisesRegex(module.CleanupError, "invalid state"):
                    module.require_release_published(self.repo, "v1.2.3")

        def test_release_guard_precedes_git_cleanup_engine(self) -> None:
            calls: list[str] = []

            def guard(repo: Path, tag: str) -> None:
                calls.append("guard")

            def engine(repo: Path, branches: list[str], delete_remote: bool, *, sync_only: bool = False) -> int:
                calls.append("engine")
                self.assertEqual(branches, [])
                self.assertFalse(delete_remote)
                self.assertTrue(sync_only)
                return 0

            with patch.object(module, "require_release_published", side_effect=guard), patch.object(
                module, "cleanup_repository", side_effect=engine
            ):
                self.assertEqual(module.perform_cleanup(self.repo, "v1.2.3", [], False, sync_only=True), 0)
            self.assertEqual(calls, ["guard", "engine"])

        def test_sync_only_requires_one_target_mode_and_rejects_conflicts(self) -> None:
            with patch.object(module.Path, "cwd", return_value=self.repo), patch.object(module, "perform_cleanup", return_value=0) as perform:
                self.assertEqual(module.main(["--release-tag", "v1.2.3", "--sync-only"]), 0)
            perform.assert_called_once_with(self.repo.resolve(), "v1.2.3", [], False, sync_only=True)

            for argv in (
                ["--release-tag", "v1.2.3"],
                ["--release-tag", "v1.2.3", "--sync-only", "--branch", "release/example"],
                ["--release-tag", "v1.2.3", "--sync-only", "--delete-remote"],
            ):
                with self.subTest(argv=argv), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    module.main(argv)

        def test_sync_only_syncs_default_and_preserves_every_branch(self) -> None:
            self.make_branch("release/merged", merge=True)
            self.make_branch("release/unmerged", merge=False)
            self.make_branch("release/current", merge=True)
            git(self.repo, "switch", "release/current")

            publisher = self.root / "publisher"
            git(self.root, "clone", str(self.remote), str(publisher))
            git(publisher, "config", "user.name", "Cleanup publisher")
            git(publisher, "config", "user.email", "cleanup-publisher@example.invalid")
            (publisher / "published.txt").write_text("advance default branch\n")
            git(publisher, "add", "published.txt")
            git(publisher, "commit", "-m", "chore: advance default")
            published_main = git(publisher, "rev-parse", "HEAD").stdout.strip()
            git(publisher, "push", "origin", "main")

            result = self.run_cleanup("--sync-only")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("no branches were deleted", result.stdout)
            self.assertEqual(git(self.repo, "branch", "--show-current").stdout.strip(), "main")
            self.assertEqual(git(self.repo, "rev-parse", "HEAD").stdout.strip(), published_main)
            for branch in ("main", "release/merged", "release/unmerged", "release/current"):
                self.assert_local_branch(branch, True)
            for branch in ("main", "release/merged", "release/unmerged", "release/current"):
                self.assert_remote_branch(branch, True)

        def test_origin_main_fallback_cleans_only_explicit_local_branch(self) -> None:
            self.make_branch("release/not-selected", merge=True)
            self.make_branch("release/merged", merge=True)
            git(self.remote, "symbolic-ref", "HEAD", "refs/heads/hidden")
            git(self.repo, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
            result = self.run_cleanup("--branch", "release/merged")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("release cleanup completed on main", result.stdout)
            self.assert_local_branch("release/merged", False)
            self.assert_remote_branch("release/merged", True)
            self.assert_local_branch("release/not-selected", True)
            self.assert_remote_branch("release/not-selected", True)
