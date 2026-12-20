#!/usr/bin/env python3
"""Integration coverage for Cargo target ownership initialization."""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GUARD_PATH = ROOT / "scripts/maintenance/cargo-guard.py"
INIT_PATH = ROOT / "scripts/maintenance/init-cargo-target.py"
SPEC = importlib.util.spec_from_file_location("kcu_cargo_guard_integration", GUARD_PATH)
assert SPEC and SPEC.loader
GUARD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GUARD)


class CargoTargetInitializationIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        cargo = shutil.which("cargo")
        if cargo is None:
            self.skipTest("cargo is not installed")
        self.cargo = Path(cargo)
        self.tmp = tempfile.TemporaryDirectory(prefix="kcu-cargo-target-integration-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root / ".gitignore").write_text("target/\ntarget-custom/\ntarget-config/\n", encoding="utf-8")
        (self.root / "Cargo.toml").write_text(
            '[package]\nname = "target-tag-fixture"\nversion = "0.1.0"\nedition = "2021"\n\n[workspace]\n',
            encoding="utf-8",
        )
        (self.root / "src").mkdir()
        (self.root / "src/lib.rs").write_text("pub fn fixture() -> u8 { 1 }\n", encoding="utf-8")
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, env=env)
        self.parent_target_dir = os.environ.get("CARGO_TARGET_DIR")
        self.addCleanup(self._assert_parent_target_dir_restored)
        self.addCleanup(self._restore_parent_target_dir)
        os.environ.pop("CARGO_TARGET_DIR", None)
        self.env = os.environ.copy()
        self.previous_manifests = GUARD.MANIFESTS
        GUARD.MANIFESTS = ("Cargo.toml",)
        self.addCleanup(setattr, GUARD, "MANIFESTS", self.previous_manifests)

    def _restore_parent_target_dir(self) -> None:
        if self.parent_target_dir is None:
            os.environ.pop("CARGO_TARGET_DIR", None)
        else:
            os.environ["CARGO_TARGET_DIR"] = self.parent_target_dir

    def _assert_parent_target_dir_restored(self) -> None:
        self.assertEqual(self.parent_target_dir, os.environ.get("CARGO_TARGET_DIR"))

    def test_init_then_report_directory_then_real_build_and_guarded_reclean(self) -> None:
        target = self.root / "target"
        subprocess.run(
            ["python3", str(INIT_PATH), "--root", str(self.root)],
            check=True,
            cwd=ROOT,
            env=self.env,
        )
        self.assertTrue(GUARD.owned_target(target))
        reports = target / "reports"
        reports.mkdir()
        (reports / "producer.log").write_text("fixture\n", encoding="utf-8")

        build = [str(self.cargo), "build", "--manifest-path", str(self.root / "Cargo.toml"), "--offline"]
        self.assertEqual(0, GUARD.run(build, False, self.root))
        self.assertTrue(GUARD.owned_target(target))

        clean = [str(self.cargo), "clean"]
        self.assertEqual(0, GUARD.run(clean, True, self.root))
        self.assertFalse(target.exists())
        self.assertEqual(0, GUARD.run(clean, True, self.root))

    def test_guarded_real_build_initializes_missing_target(self) -> None:
        target = self.root / "target"
        self.assertNotIn("CARGO_TARGET_DIR", os.environ)
        self.assertNotIn("CARGO_TARGET_DIR", self.env)
        build = [str(self.cargo), "build", "--manifest-path", str(self.root / "Cargo.toml"), "--offline"]
        self.assertEqual(0, GUARD.run(build, False, self.root))
        self.assertTrue(GUARD.owned_target(target))
        self.assertEqual(0, GUARD.run([str(self.cargo), "clean"], True, self.root))
        self.assertFalse(target.exists())
        self.assertEqual(0, GUARD.run([str(self.cargo), "clean"], True, self.root))

    def test_parallel_cli_initializers_share_one_result(self) -> None:
        count = 6
        worker = (
            "import subprocess, sys; "
            "sys.stdin.buffer.read(1); "
            "result = subprocess.run([sys.executable, sys.argv[1], '--root', sys.argv[2]], "
            "capture_output=True, text=True); "
            "print(result.stderr, file=sys.stderr); "
            "raise SystemExit(result.returncode)"
        )
        processes = [
            subprocess.Popen(
                [sys.executable, "-c", worker, str(INIT_PATH), str(self.root)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=self.env,
            )
            for _ in range(count)
        ]
        for process in processes:
            assert process.stdin is not None
            process.stdin.write("x")
            process.stdin.flush()
        results = [process.communicate(timeout=30) for process in processes]
        self.assertEqual([0] * count, [process.returncode for process in processes], results)
        self.assertTrue(GUARD.owned_target(self.root / "target"))

    def test_real_cargo_custom_target_dir_and_config_are_initialized(self) -> None:
        cli_target = self.root / "target-custom"
        build = [
            str(self.cargo), "build", "--manifest-path", str(self.root / "Cargo.toml"),
            "--offline", "--target-dir", str(cli_target),
        ]
        self.assertEqual(0, GUARD.run(build, False, self.root))
        self.assertTrue(GUARD.owned_target(cli_target))
        self.assertFalse((self.root / "target").exists())
        previous_target_dir = os.environ.get("CARGO_TARGET_DIR")
        os.environ["CARGO_TARGET_DIR"] = str(cli_target)
        try:
            self.assertEqual(0, GUARD.run([str(self.cargo), "clean"], True, self.root))
        finally:
            if previous_target_dir is None:
                os.environ.pop("CARGO_TARGET_DIR", None)
            else:
                os.environ["CARGO_TARGET_DIR"] = previous_target_dir
        self.assertFalse(cli_target.exists())

        config_target = self.root / "target-config"
        config = f'build.target-dir="{config_target}"'
        configured_build = [
            str(self.cargo), "build", "--manifest-path", str(self.root / "Cargo.toml"),
            "--offline", "--config", config,
        ]
        self.assertEqual(0, GUARD.run(configured_build, False, self.root))
        self.assertTrue(GUARD.owned_target(config_target))
        self.assertEqual(
            0,
            GUARD.run([str(self.cargo), "clean", "--config", config], True, self.root),
        )

    def test_nonempty_untagged_and_invalid_targets_remain_rejected(self) -> None:
        target = self.root / "target"
        target.mkdir()
        (target / "reports").mkdir()
        with self.assertRaisesRegex(ValueError, "ownership tag missing or invalid"):
            GUARD.initialize_target(target, self.root)
        self.assertFalse((target / "CACHEDIR.TAG").exists())

        tag = target / "CACHEDIR.TAG"
        tag.write_text("invalid\n", encoding="ascii")
        with self.assertRaisesRegex(ValueError, "ownership tag missing or invalid"):
            GUARD.initialize_target(target, self.root)
        self.assertEqual("invalid\n", tag.read_text(encoding="ascii"))

    def test_cli_child_holds_shared_lease_until_completion(self) -> None:
        child = "import sys; print('ready', flush=True); sys.stdin.readline()"
        process = subprocess.Popen(
            [sys.executable, str(INIT_PATH), "--root", str(self.root), "--",
             sys.executable, "-c", child],
            cwd=ROOT, env=self.env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.addCleanup(lambda: process.kill() if process.poll() is None else None)
        assert process.stdout is not None and process.stdin is not None
        self.assertEqual("ready\n", process.stdout.readline())
        with GUARD.lock_path(self.root).open("a+") as lease:
            self.assertFalse(GUARD.acquire(lease, blocking=False))
        process.stdin.write("finish\n")
        process.stdin.flush()
        stdout, stderr = process.communicate(timeout=30)
        self.assertEqual(0, process.returncode, (stdout, stderr))
        with GUARD.lock_path(self.root).open("a+") as lease:
            self.assertTrue(GUARD.acquire(lease, blocking=False))

    def test_cli_preserves_child_failure(self) -> None:
        result = subprocess.run(
            [sys.executable, str(INIT_PATH), "--root", str(self.root), "--",
             sys.executable, "-c", "raise SystemExit(7)"],
            cwd=ROOT, env=self.env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(7, result.returncode, result.stderr)


if __name__ == "__main__":
    unittest.main()
