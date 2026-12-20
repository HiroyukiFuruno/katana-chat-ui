"""Metadata, command-prefix, and Git boundary tests."""

import os

from test_cargo_guard_support import CargoGuardFixture, GUARD


class CargoGuardMetadataTests(CargoGuardFixture):
    def test_metadata_resolver_uses_all_manifests_and_fails_closed(self) -> None:
        class Result:
            def __init__(self, returncode: int, stdout: str = "") -> None:
                self.returncode = returncode
                self.stdout = stdout
                self.stderr = ""
        target = self.fixture / "target"
        calls = []
        def runner(command, **kwargs):
            calls.append(command)
            return Result(0, '{"target_directory":"%s"}' % target)
        resolved = GUARD.metadata_target_paths(self.fixture, ["rtk", str(self.cargo), "clean"], runner=runner)
        self.assertEqual([target], resolved)
        self.assertEqual(len(GUARD.MANIFESTS), len(calls))
        self.assertTrue(all(command[0:2] == ["rtk", str(self.cargo)] for command in calls))
        def failing_runner(command, **kwargs):
            return Result(9)
        with self.assertRaises(RuntimeError):
            GUARD.metadata_target_paths(self.fixture, [str(self.cargo), "clean"], runner=failing_runner)
        self.assertEqual("clean", GUARD.cargo_subcommand(["rtk", str(self.cargo), "+nightly", "--config", "build.target-dir=x", "clean"]))
        with self.assertRaises(ValueError):
            GUARD.metadata_target_paths(self.fixture, [str(self.cargo), "clean", "--manifest-path", "other.toml"], runner=runner)
        with self.assertRaises(ValueError):
            GUARD.metadata_target_paths(self.fixture, [str(self.cargo), "clean", "--target-dir", "other-target"], runner=runner)
        sweep_calls = []
        GUARD.metadata_target_paths(self.fixture, [str(self.cargo), "sweep", "--time", "7"], runner=lambda command, **kwargs: (sweep_calls.append(command) or Result(0, '{"target_directory":"%s"}' % target)))
        self.assertTrue(all("--time" not in command for command in sweep_calls))

    def test_open_file_inspection_fails_closed_when_tool_missing(self) -> None:
        def missing_tool(*args, **kwargs):
            raise FileNotFoundError("lsof")
        self.assertTrue(GUARD.active_open_files([self.fixture / "target"], runner=missing_tool))

    def test_cleanup_preserves_custom_command_prefix_and_arguments(self) -> None:
        result = GUARD.run([str(self.proxy), str(self.child_failure_cargo), "clean", "--color", "never"], True, self.fixture)
        self.assertEqual(9, result)
        lines = self.prefix_log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(GUARD.MANIFESTS) + 2, len(lines))
        clean_lines = [line for line in lines if "clean --color never --manifest-path" in line]
        self.assertEqual(1, len(clean_lines))
        self.assertTrue(all(str(self.child_failure_cargo) in line for line in clean_lines))

    def test_cleanup_propagates_first_child_failure(self) -> None:
        self.assertEqual(9, GUARD.run([str(self.child_failure_cargo), "clean"], True, self.fixture))

    def test_git_missing_fails_closed(self) -> None:
        target = self._tagged_target("missing-git-target")
        def missing_git(*args, **kwargs):
            raise FileNotFoundError("git")
        with self.assertRaises(ValueError):
            GUARD.validate_targets(self.fixture, [target], runner=missing_git)

    def test_git_nonzero_fails_closed(self) -> None:
        target = self._tagged_target("failed-git-target")
        class Result:
            returncode = 1
            stdout = ""
            stderr = "git failed"
        with self.assertRaises(ValueError):
            GUARD.validate_targets(self.fixture, [target], runner=lambda *args, **kwargs: Result())

    def test_git_requires_own_checkout_and_sanitizes_routing_environment(self) -> None:
        target = self._tagged_target("routing-target")
        calls = []
        class Result:
            returncode = 0
            stdout = str(self.fixture) + "\n"
            stderr = ""
        def runner(command, **kwargs):
            calls.append((command, kwargs))
            if "rev-parse" in command:
                return Result()
            result = Result()
            result.stdout = ""
            return result
        old = {key: os.environ.get(key) for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
        os.environ["GIT_DIR"] = str(self.fixture / "foreign.git")
        os.environ["GIT_WORK_TREE"] = str(self.fixture.parent)
        os.environ["GIT_INDEX_FILE"] = str(self.fixture / "foreign.index")
        try:
            GUARD.validate_targets(self.fixture, [target], runner=runner)
        finally:
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        self.assertTrue(calls)
        self.assertTrue(all(call[0][0:3] == ["git", "--literal-pathspecs", "-C"] for call in calls))
        self.assertTrue(all(call[1]["env"].get("GIT_DIR") is None for call in calls))
        self.assertTrue(all(call[1]["env"].get("GIT_WORK_TREE") is None for call in calls))
        self.assertTrue(all(call[1]["env"].get("GIT_INDEX_FILE") is None for call in calls))

    def test_git_unknown_root_fails_closed(self) -> None:
        target = self._tagged_target("unknown-root-target")
        class Result:
            returncode = 0
            stdout = str(self.fixture.parent) + "\n"
            stderr = ""
        with self.assertRaises(ValueError):
            GUARD.validate_targets(self.fixture, [target], runner=lambda *args, **kwargs: Result())
