"""Use a disposable checkout to exercise the real Cargo maintenance entry point."""
import os
from pathlib import Path
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest


SCRIPTS = Path(__file__).resolve().parent
MANIFESTS = runpy.run_path(str(SCRIPTS / "maintenance/cargo-guard.py"))["MANIFESTS"]
BUILD = r"""
use std::{env, os::unix::process::CommandExt, process::Command};
fn main() {
    panic!("{}", Command::new(env::var("PROBE_PYTHON").unwrap())
        .args(["-B", "worker.py"]).exec());
}
"""
# 実行中の build.rs 自体が lsof に検出されるため、外部の実行ファイルに置き換える。
WORKER = r"""
import os, signal, time
from pathlib import Path

signal.signal(signal.SIGTERM, signal.SIG_IGN)
owner = os.getppid()
mode = os.environ["PROBE_MODE"]
if mode != "group":
    os.setsid()
if mode == "orphan":
    if os.fork():
        os._exit(0)
    with open(os.devnull, "r+b") as sink:
        for fd in range(3):
            os.dup2(sink.fileno(), fd)
if mode == "closed":
    os.closerange(3, os.sysconf("SC_OPEN_MAX"))
target = Path(os.environ["CARGO_TARGET_DIR"])
marker = target / "marker"
marker.write_text("before")
held = marker.open() if mode == "open" else None
Path("ready.tmp").write_text(str(target))
Path("ready.tmp").rename("ready")
deadline = time.monotonic() + 60
while not Path("finish").exists() and time.monotonic() < deadline:
    try:
        os.kill(owner, 0)
    except ProcessLookupError:
        Path("drained").touch()
        break
    time.sleep(0.02)
while not Path("finish").exists() and time.monotonic() < deadline:
    time.sleep(0.02)
try:
    kept = marker.read_text() == "before" and marker.write_text("after") == 5
except FileNotFoundError:
    kept = False
Path("result.tmp").write_text("kept" if kept else "lost")
Path("result.tmp").rename("result")
"""


def wait_for(path, process=None):
    end = time.monotonic() + 45
    while not path.exists():
        if time.monotonic() >= end or (process and process.poll() is not None):
            raise AssertionError(f"Missing {path.name}")
        time.sleep(0.02)


@unittest.skipUnless(os.name == "posix", "POSIX process groups")
class CargoLifetimeTests(unittest.TestCase):
    def test_parallel_cleanup(self):
        self.exercise("group")

    def test_new_session_open_file(self):
        self.exercise("open")

    def test_new_session_reopen_after_drain(self):
        self.exercise("reopen")

    def test_new_session_closes_inherited_descriptors(self):
        self.exercise("closed")

    def test_lease_outlives_original_session(self):
        self.exercise("orphan")

    def exercise(self, mode):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith(("GIT_", "CARGO_", "RUSTC_", "SCCACHE_")) and k != "CI"}
            env.update(TMPDIR=str(root), PROBE_PYTHON=sys.executable, PROBE_MODE=mode, WORKSPACE_RUST_CACHE="0",
                       CARGO_NET_OFFLINE="true")

            def run(*args, check=True):
                return subprocess.run(args, env=env, cwd=root, check=check,
                                      capture_output=True, text=True, timeout=30)

            run("git", "init", "-q")
            (root / ".gitignore").write_text("target/\n")
            modules = sorted(p.relative_to(SCRIPTS) for p in (SCRIPTS / "maintenance").glob("cargo_guard_*.py"))
            for name in ("dev-cargo.py", "dev_cargo_cache.py", "maintenance/cargo-guard",
                         "maintenance/cargo-guard.py", *modules):
                dest = root / "scripts" / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(SCRIPTS / name, dest)
            for manifest in MANIFESTS:
                path = root / manifest
                (path.parent / "src").mkdir(parents=True)
                path.write_text('[package]\nname="probe"\nversion="0.1.0"\nedition="2021"\n[workspace]\n')
                (path.parent / "src/lib.rs").touch()
                run("cargo", "generate-lockfile", "--offline", "--manifest-path", str(path))
            run("cargo", "build", "--locked", "--offline")
            ordinary = root / "target" / "debug" / "libprobe.rlib"
            self.assertTrue(ordinary.is_file())
            (root / "build.rs").write_text(BUILD)
            (root / "worker.py").write_text(WORKER)
            clean = ["scripts/maintenance/cargo-guard", "cleanup", "--", "cargo", "clean"]
            evidence = root / "evidence"
            evidence.write_text("keep")
            proc = subprocess.Popen([sys.executable, "-B", "scripts/dev-cargo.py", "build", "--offline"],
                                    cwd=root, env=env, start_new_session=True)
            try:
                wait_for(root / "ready", proc)
                target = Path((root / "ready").read_text())
                self.assertEqual(root, target.parent)
                if mode != "orphan":
                    proc.send_signal(signal.SIGTERM)
                wait_for(root / "drained")
                attempt = run(*clean, check=False)
                observed = (proc.poll(), attempt.returncode, (target / "marker").exists())
            finally:
                (root / "finish").touch()
                status = proc.wait(timeout=45)
            wait_for(root / "result")
            self.assertEqual((*observed, (root / "result").read_text(), target.exists(), status),
                             (None, 3, True, "kept", False, 0 if mode == "orphan" else 143), attempt.stderr)
            self.assertIn("guarded cargo command is active", attempt.stderr)
            self.assertTrue(ordinary.is_file())
            run(*clean)
            self.assertFalse(ordinary.exists())
            run(*clean)
            self.assertEqual(evidence.read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
