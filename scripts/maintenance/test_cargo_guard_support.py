"""Shared fixtures for Cargo guard unit tests."""

from __future__ import annotations

import importlib.util
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
EXPECTED_CACHEDIR_TAG = "Signature: 8a477f597d28d172789f06886806bc55"
MODULE_SPEC = importlib.util.spec_from_file_location("kcu_cargo_guard", ROOT / "scripts/maintenance/cargo-guard.py")
assert MODULE_SPEC and MODULE_SPEC.loader
GUARD = importlib.util.module_from_spec(MODULE_SPEC)
MODULE_SPEC.loader.exec_module(GUARD)


class CargoGuardFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture_root = tempfile.TemporaryDirectory(prefix="kcu-build-cache-guard-")
        cls.addClassCleanup(cls.fixture_root.cleanup)
        cls.fixture = Path(cls.fixture_root.name).resolve()
        (cls.fixture / ".gitignore").write_text("target/\n**/target/\nCACHEDIR.TAG\n", encoding="utf-8")
        cls.git_env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        cls.git_env["GIT_TERMINAL_PROMPT"] = "0"
        subprocess.run(["git", "--literal-pathspecs", "init", "-q"], cwd=cls.fixture, env=cls.git_env, check=True)
        checkout = subprocess.run(
            ["git", "--literal-pathspecs", "-C", str(cls.fixture), "rev-parse", "--show-toplevel"],
            cwd=cls.fixture, env=cls.git_env, check=True, capture_output=True, text=True,
        )
        assert Path(checkout.stdout.strip()).resolve() == cls.fixture.resolve()
        for manifest in GUARD.MANIFESTS:
            target = cls.fixture / Path(manifest).parent / "target"
            target.mkdir(parents=True, exist_ok=True)
            (target / "CACHEDIR.TAG").write_text(EXPECTED_CACHEDIR_TAG + "\n", encoding="utf-8")
            (cls.fixture / manifest).write_text("[package]\nname = \"fixture\"\nversion = \"0.0.0\"\n", encoding="utf-8")
        cls.bin = cls.fixture / "bin"
        cls.bin.mkdir(parents=True, exist_ok=True)
        cls.cargo = cls.bin / "cargo"
        cls.cargo.write_text(
            "#!/bin/sh\n"
            "case \"$1\" in metadata) printf '{\"target_directory\":\"%s\"}\n' \"$FIXTURE_TARGET\";; "
            "hold) echo ready > \"$READY_FILE\"; while [ ! -f \"$RELEASE_FILE\" ]; do sleep 0.05; done;; "
            "parallel) echo $$ >> \"$PARALLEL_READY_LOG\"; while [ ! -f \"$PARALLEL_RELEASE_FILE\" ]; do sleep 0.05; done;; "
            "clean) exit 7;; *) exit 0;; esac\n", encoding="utf-8",
        )
        cls.cargo.chmod(cls.cargo.stat().st_mode | stat.S_IXUSR)
        cls.child_failure_cargo = cls.fixture / "child-failure-bin" / "my-cargo"
        cls.child_failure_cargo.parent.mkdir(parents=True, exist_ok=True)
        cls.child_failure_cargo.write_text(
            "#!/bin/sh\n"
            "case \"$1\" in metadata) printf '{\"target_directory\":\"%s\"}\n' \"$FIXTURE_TARGET\";; "
            "clean) case \"$*\" in *host-support*) exit 9;; *) exit 0;; esac;; *) exit 0;; esac\n", encoding="utf-8",
        )
        cls.child_failure_cargo.chmod(cls.child_failure_cargo.stat().st_mode | stat.S_IXUSR)
        cls.proxy = cls.bin / "proxy"
        cls.proxy.write_text("#!/bin/sh\necho \"$*\" >> \"$PREFIX_LOG\"\nexec \"$@\"\n", encoding="utf-8")
        cls.proxy.chmod(cls.proxy.stat().st_mode | stat.S_IXUSR)
        cls.env = os.environ.copy()
        cls.env["FIXTURE_TARGET"] = str(cls.fixture / "target")
        cls.parallel_log = cls.fixture / "parallel.log"
        cls.parallel_release = cls.fixture / "parallel-release"
        cls.env["PARALLEL_READY_LOG"] = str(cls.parallel_log)
        cls.env["PARALLEL_RELEASE_FILE"] = str(cls.parallel_release)
        cls.prefix_log = cls.fixture / "prefix.log"
        cls.env["PREFIX_LOG"] = str(cls.prefix_log)

    def setUp(self) -> None:
        self.env = self.__class__.env.copy()
        self.ready_file = self.fixture / f"ready-{self._testMethodName}"
        self.release_file = self.fixture / f"release-{self._testMethodName}"
        self.env["READY_FILE"] = str(self.ready_file)
        self.env["RELEASE_FILE"] = str(self.release_file)
        os.environ.update({key: self.env[key] for key in ("FIXTURE_TARGET", "PARALLEL_READY_LOG", "PARALLEL_RELEASE_FILE", "READY_FILE", "RELEASE_FILE", "PREFIX_LOG")})

    def _tagged_target(self, relative: str) -> Path:
        target = self.fixture / relative
        target.mkdir(parents=True, exist_ok=True)
        (target / "CACHEDIR.TAG").write_text(EXPECTED_CACHEDIR_TAG + "\n", encoding="utf-8")
        return target
