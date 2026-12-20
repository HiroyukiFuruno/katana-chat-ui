from __future__ import annotations

from .support import ReleaseCleanupFixture, git, module


class ReleaseCleanupCase3(ReleaseCleanupFixture):
        def test_local_delete_uses_default_branch_even_when_tracking_another_branch(self) -> None:
            self.make_branch("release/not-selected", merge=True)
            self.make_branch("release/merged", merge=True)
            git(self.repo, "branch", "--set-upstream-to=origin/release/not-selected", "release/merged")
            config_before = (self.repo / ".git/config").read_bytes()
            result = self.run_cleanup("--branch", "release/merged")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(module.local_branch_exists(self.repo, "release/merged"))
            config_after = (self.repo / ".git/config").read_bytes()
            self.assertNotIn(module.NO_UPSTREAM_REMOTE.encode(), config_after)
            self.assertNotEqual(config_before, config_after)

        def test_git_delete_refuses_tip_that_is_merged_only_to_its_own_upstream(self) -> None:
            self.make_branch("release/unmerged-tip", merge=False)
            config_before = (self.repo / ".git/config").read_bytes()
            result = git(
                self.repo,
                "-c", f"branch.release/unmerged-tip.remote={module.NO_UPSTREAM_REMOTE}",
                "branch", "-d", "--", "release/unmerged-tip", check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("not fully merged", result.stderr)
            self.assertTrue(module.local_branch_exists(self.repo, "release/unmerged-tip"))
            self.assertEqual((self.repo / ".git/config").read_bytes(), config_before)

        def test_reserved_command_remote_name_collision_fails_closed(self) -> None:
            self.make_branch("release/merged", merge=True)
            git(self.repo, "remote", "add", module.NO_UPSTREAM_REMOTE, str(self.remote))
            with self.assertRaisesRegex(module.CleanupError, "reserved"):
                module.delete_local_merged_to_default(self.repo, "main", "release/merged")

        def test_ff_only_failure_aborts_before_target_cleanup(self) -> None:
            self.make_branch("release/merged", merge=True)
            self.write("local-only.txt", b"local divergence\n")
            self.commit("chore: local divergence")
            other = self.root / "other-clone"
            git(self.root, "clone", str(self.remote), str(other))
            git(other, "config", "user.name", "Cleanup test")
            git(other, "config", "user.email", "cleanup-test@example.invalid")
            git(other, "switch", "main")
            path = other / "remote-only.txt"
            path.write_text("remote divergence\n")
            git(other, "add", "remote-only.txt")
            git(other, "commit", "-m", "chore: remote divergence")
            git(other, "push", "origin", "main")

            result = self.run_cleanup("--branch", "release/merged")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("pull --ff-only", result.stderr)
            self.assert_local_branch("release/merged", True)
            self.assert_remote_branch("release/merged", True)

        def test_ambiguous_default_fallback_fails_closed(self) -> None:
            self.make_branch("release/merged", merge=True)
            git(self.repo, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
            git(self.repo, "switch", "-c", "master")
            self.write("master.txt", b"master branch\n")
            self.commit("chore: add remote master")
            git(self.repo, "push", "-u", "origin", "master")
            git(self.repo, "switch", "main")
            git(self.repo, "fetch", "origin")
            git(self.remote, "symbolic-ref", "HEAD", "refs/heads/hidden")
            git(self.repo, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD", check=False)
            result = self.run_cleanup("--branch", "release/merged")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("both origin/master and origin/main", result.stderr)
            self.assert_local_branch("release/merged", True)
            self.assert_remote_branch("release/merged", True)
