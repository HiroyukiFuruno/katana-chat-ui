import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from matrix_test_support import configure


class RunMatrixTargetRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="kcu-run-matrix-routing-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.bin, self.log, self.sentinel_state = configure(self.root)
        self.env = os.environ.copy()
        self.env.update(
            PATH=f"{self.bin}{os.pathsep}{self.env['PATH']}",
            DOCKER_SENTINEL_LOG=str(self.log),
            DOCKER_SENTINEL_STATE=str(self.sentinel_state),
            KCU_VERIFY_FREE_FLOOR_GIB="0",
            PYTHONDONTWRITEBYTECODE="1",
        )
        self.env.pop("CARGO_TARGET_DIR", None)
        self.env.pop("KCU_TRUSTED_LOCAL_CACHE", None)
        self.env.pop("KCU_SCCACHE_ARCHIVE", None)

    def _run(self, *args, target=None):
        env = self.env.copy()
        if target is not None:
            env["CARGO_TARGET_DIR"] = str(target)
        return subprocess.run(
            ["bash", "scripts/screenshot/linux/run-matrix.sh", *args],
            cwd=self.root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def _legacy_target(self):
        legacy = self.root / "target"
        legacy.mkdir(exist_ok=True)
        marker = legacy / "preserved-evidence"
        marker.write_text("do not mutate\n", encoding="utf-8")
        return legacy, marker

    def _assert_success(self, result, target, output, mounted_output=None):
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue((target / "CACHEDIR.TAG").is_file())
        self.assertTrue((output / "docker-build.log").is_file())
        self.assertTrue((output / "docker-image.json").is_file())
        calls = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(["build"], calls[0][:1])
        self.assertEqual(["image", "inspect"], calls[1][:2])
        runs = [call for call in calls if call[:1] == ["run"]]
        self.assertEqual(2, len(runs))
        mounted = output.resolve() if mounted_output is None else mounted_output
        self.assertTrue(any(f"type=bind,src={mounted},dst=/artifacts" in call for call in runs))
        self.assertTrue(any(call[:2] == ["volume", "rm"] for call in calls))

    def test_default_target_and_storybook_output_are_unchanged(self):
        result = self._run("--storybook-smoke")
        target = self.root / "target"
        self._assert_success(result, target, target / "storybook-window-smoke")

    def test_matrix_output_follows_selected_target(self):
        target = self.root.resolve() / "selected-target"
        result = self._run(target=target)
        self._assert_success(result, target, target / "native-harness-screenshots")

    def test_matrix_retry_preserves_previous_evidence(self):
        target = self.root / "selected-target"
        output = target / "native-harness-screenshots"
        self._assert_success(self._run(target=target), target, output)
        original = output / "docker-build.log"
        before = original.read_bytes(), original.stat().st_ino
        self.log.unlink()
        retry = self._run(target=target)
        self.assertEqual(0, retry.returncode, retry.stderr)
        saved = list(output.glob("run.*/docker-build.log"))
        self.assertEqual(1, len(saved))
        self._assert_success(retry, target, saved[0].parent)
        self.assertEqual(before, (original.read_bytes(), original.stat().st_ino))

    def test_absolute_selected_target_leaves_unselected_legacy_target_unchanged(self):
        legacy, marker = self._legacy_target()
        target = self.root.resolve() / "build-cache" / "guarded-host-target"
        result = self._run("--storybook-smoke", target=target)
        self._assert_success(result, target, target / "storybook-window-smoke")
        self.assertEqual("do not mutate\n", marker.read_text(encoding="utf-8"))
        self.assertFalse((legacy / "CACHEDIR.TAG").exists())

    def test_relative_selected_target_is_resolved_from_repository_root(self):
        target = Path("tmp/build-cache/guarded-host-target")
        expected = self.root / target
        result = self._run("--storybook-smoke", target=target)
        self._assert_success(result, expected, expected / "storybook-window-smoke")

    def test_explicit_output_directory_is_preserved(self):
        target = self.root / "selected-target"
        output = self.root / "explicit-output"
        result = self._run("--storybook-smoke", str(output), target=target)
        self._assert_success(result, target, output, mounted_output=output)
        self.assertFalse((target / "storybook-window-smoke").exists())

    def test_untagged_selected_target_is_rejected_before_docker(self):
        legacy, marker = self._legacy_target()
        target = self.root / "selected-target"
        target.mkdir()
        selected_marker = target / "unowned-evidence"
        selected_marker.write_text("refuse\n", encoding="utf-8")
        result = self._run("--storybook-smoke", target=target)
        self.assertEqual(2, result.returncode)
        self.assertIn("ownership tag missing or invalid", result.stderr)
        self.assertEqual("refuse\n", selected_marker.read_text(encoding="utf-8"))
        self.assertEqual("do not mutate\n", marker.read_text(encoding="utf-8"))
        self.assertFalse((legacy / "CACHEDIR.TAG").exists())
        self.assertFalse(self.log.exists())

    def test_selected_target_symlink_is_rejected_before_docker(self):
        fixture_root = self.root.resolve()
        real_target = fixture_root / "real-target"
        real_target.mkdir()
        evidence = real_target / "preserved-evidence"
        evidence.write_text("do not mutate\n", encoding="utf-8")
        selected = fixture_root / "selected-target"
        selected.symlink_to(real_target, target_is_directory=True)
        result = self._run("--storybook-smoke", target=selected)
        self.assertEqual(2, result.returncode)
        self.assertIn("target path contains symlink", result.stderr)
        self.assertEqual("do not mutate\n", evidence.read_text(encoding="utf-8"))
        self.assertFalse((real_target / "CACHEDIR.TAG").exists())
        self.assertFalse(self.log.exists())

    def test_selected_target_outside_repository_is_rejected_before_docker(self):
        with tempfile.TemporaryDirectory(prefix="kcu-run-matrix-outside-") as directory:
            target = Path(directory) / "external-target"
            result = self._run("--storybook-smoke", target=target)
        self.assertEqual(2, result.returncode)
        self.assertIn("target is outside repository scope", result.stderr)
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
