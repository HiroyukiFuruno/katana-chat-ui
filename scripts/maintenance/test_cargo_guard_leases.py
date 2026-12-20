"""Lease and cleanup concurrency tests."""

import subprocess
import sys
import time

from test_cargo_guard_support import CargoGuardFixture, GUARD, ROOT


class CargoGuardLeaseTests(CargoGuardFixture):
    def test_wrapper_lease_blocks_cleanup_until_exception_unwinds(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            with GUARD.guard_lock(self.fixture, cleanup=False) as build:
                self.assertIsNotNone(build)
                with GUARD.guard_lock(self.fixture, cleanup=True) as cleanup:
                    self.assertIsNone(cleanup)
                raise RuntimeError("interrupted")
        self.assertTrue(build.closed)
        with GUARD.guard_lock(self.fixture, cleanup=True) as cleanup:
            self.assertIsNotNone(cleanup)

    def test_run_serializes_with_cleanup_and_preserves_exit(self) -> None:
        command = [str(self.cargo), "hold"]
        child = (
            "import importlib.util, pathlib, sys; "
            "s=importlib.util.spec_from_file_location('guard', sys.argv[3]); "
            "m=importlib.util.module_from_spec(s); s.loader.exec_module(m); "
            "raise SystemExit(m.run([sys.argv[2], 'hold'], False, pathlib.Path(sys.argv[1])))"
        )
        process = subprocess.Popen(
            [sys.executable, "-c", child, str(self.fixture), str(self.cargo), str(ROOT / "scripts/maintenance/cargo-guard.py")],
            cwd=self.fixture, env=self.env,
        )
        deadline = time.time() + 2
        while time.time() < deadline and not self.ready_file.exists():
            time.sleep(0.02)
        self.assertTrue(self.ready_file.exists())
        refused = GUARD.run([str(self.cargo), "clean"], True, self.fixture)
        self.assertEqual(3, refused)
        self.release_file.touch()
        self.assertEqual(0, process.wait())
        self.assertEqual(7, GUARD.run([str(self.cargo), "clean"], True, self.fixture))

    def test_normal_runs_share_lock(self) -> None:
        child = (
            "import importlib.util, pathlib, sys; "
            "s=importlib.util.spec_from_file_location('guard', sys.argv[3]); "
            "m=importlib.util.module_from_spec(s); s.loader.exec_module(m); "
            "raise SystemExit(m.run([sys.argv[2], 'parallel'], False, pathlib.Path(sys.argv[1])))"
        )
        processes = [subprocess.Popen(
            [sys.executable, "-c", child, str(self.fixture), str(self.cargo), str(ROOT / "scripts/maintenance/cargo-guard.py")],
            cwd=self.fixture, env=self.env,
        ) for _ in range(2)]
        deadline = time.time() + 2
        while time.time() < deadline and (not self.parallel_log.exists() or len(self.parallel_log.read_text().splitlines()) < 2):
            time.sleep(0.05)
        self.assertEqual(2, len(self.parallel_log.read_text().splitlines()))
        self.assertTrue(all(process.poll() is None for process in processes))
        self.parallel_release.touch()
        self.assertEqual([0, 0], [process.wait() for process in processes])

    def test_cleanup_rejects_unguarded_open_target_file(self) -> None:
        target = self.fixture / "target"
        held = target / "held.bin"
        held.write_text("held", encoding="utf-8")
        holder = subprocess.Popen(
            [sys.executable, "-c", "import os, time; f=open('target/held.bin'); open(os.environ['READY_FILE'], 'w').close();\nwhile not os.path.exists(os.environ['RELEASE_FILE']): time.sleep(0.05)"],
            cwd=self.fixture, env=self.env,
        )
        deadline = time.time() + 2
        while time.time() < deadline and not self.ready_file.exists():
            time.sleep(0.02)
        self.assertTrue(self.ready_file.exists())
        try:
            self.assertEqual(3, GUARD.run([str(self.cargo), "clean"], True, self.fixture))
        finally:
            self.release_file.touch()
            holder.wait()
