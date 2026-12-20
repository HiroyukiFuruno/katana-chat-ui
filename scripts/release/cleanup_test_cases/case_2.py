from __future__ import annotations

from .support import ReleaseCleanupFixture, git, module


class ReleaseCleanupCase2(ReleaseCleanupFixture):
        def test_dirty_or_untracked_worktree_is_rejected_before_cleanup(self) -> None:
            self.make_branch("release/merged", merge=True)
            self.write("untracked.txt", b"keep me\n")
            result = self.run_cleanup("--branch", "release/merged")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("untracked files", result.stderr)
            self.assert_local_branch("release/merged", True)
            self.assert_remote_branch("release/merged", True)
            self.assertTrue((self.repo / "untracked.txt").exists())

        def test_unmerged_branch_is_retained_and_reported(self) -> None:
            self.make_branch("release/unmerged", merge=False)
            result = self.run_cleanup("--branch", "release/unmerged", "--delete-remote")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unmerged local branch", result.stderr)
            self.assert_local_branch("release/unmerged", True)
            self.assert_remote_branch("release/unmerged", True)

        def test_used_by_worktree_reads_existing_checkout_ref(self) -> None:
            self.make_branch("release/used", merge=True)
            git(self.repo, "switch", "release/used")
            self.assertTrue(module.used_by_worktree(self.repo, "release/used"))
            self.assertFalse(module.used_by_worktree(self.repo, "release/not-selected"))

        def test_remote_deletion_requires_opt_in_and_preserves_default(self) -> None:
            self.make_branch("release/not-selected", merge=True)
            self.make_branch("release/remote", merge=True)
            without_opt_in = self.run_cleanup("--branch", "release/remote")
            self.assertEqual(without_opt_in.returncode, 0, without_opt_in.stderr)
            self.assert_local_branch("release/remote", False)
            self.assert_remote_branch("release/remote", True)

            with_opt_in = self.run_cleanup("--branch", "release/remote", "--delete-remote")
            self.assertEqual(with_opt_in.returncode, 0, with_opt_in.stderr)
            self.assert_remote_branch("release/remote", False)
            self.assert_local_branch("release/not-selected", True)
            self.assert_remote_branch("release/not-selected", True)

            default = self.run_cleanup("--branch", "main", "--delete-remote")
            self.assertNotEqual(default.returncode, 0)
            self.assertIn("default branch", default.stderr)
            self.assert_local_branch("main", True)
            self.assert_remote_branch("main", True)

        def test_remote_tip_change_after_fetch_is_retained(self) -> None:
            self.make_branch("release/live", merge=True)
            other = self.root / "other-clone"
            git(self.root, "clone", str(self.remote), str(other))
            git(other, "config", "user.name", "Cleanup test")
            git(other, "config", "user.email", "cleanup-test@example.invalid")
            git(other, "switch", "--track", "origin/release/live")
            path = other / "remote-advance.txt"
            path.write_text("advanced remote tip\n")
            git(other, "add", "remote-advance.txt")
            git(other, "commit", "-m", "chore: advance selected branch")
            git(other, "push", "origin", "release/live")

            retained = module.cleanup_target(self.repo, "main", "release/live", True)
            self.assertFalse(retained)
            self.assert_local_branch("release/live", True)
            self.assert_remote_branch("release/live", True)

        def test_compare_and_swap_refuses_remote_advance_after_tip_read(self) -> None:
            self.make_branch("release/cas", merge=True)
            expected = module.remote_tip(self.repo, "release/cas")
            self.assertIsNotNone(expected)
            other = self.root / "other-clone"
            git(self.root, "clone", str(self.remote), str(other))
            git(other, "config", "user.name", "Cleanup test")
            git(other, "config", "user.email", "cleanup-test@example.invalid")
            git(other, "switch", "--track", "origin/release/cas")
            (other / "advance.txt").write_text("retain this newer commit\n")
            git(other, "add", "advance.txt")
            git(other, "commit", "-m", "chore: advance remote tip")
            advanced = git(other, "rev-parse", "HEAD").stdout.strip()
            git(other, "push", "origin", "release/cas")

            with self.assertRaisesRegex(module.CleanupError, "expected tip"):
                module.delete_remote_at_tip(self.repo, "release/cas", str(expected))
            self.assertEqual(module.remote_tip(self.repo, "release/cas"), advanced)
