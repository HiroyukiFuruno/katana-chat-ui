#!/usr/bin/env python3
"""Serialize KCU Cargo work and fail closed during build-cache maintenance."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from cargo_guard_arguments import _operation_index, cargo_subcommand
from cargo_guard_git import CACHEDIR_TAG, owned_target
from cargo_guard_leases import acquire, active_open_files, lock_path
from cargo_guard_metadata import metadata_target_paths as _metadata_target_paths
from cargo_guard_metadata import producer_target_paths
from cargo_guard_targets import initialize_target, target_paths as _target_paths, validate_targets

MANIFESTS = (
    "Cargo.toml", "tools/host-support/Cargo.toml", "tools/e2e-host-app/Cargo.toml",
    "tools/manual-host-egui/Cargo.toml", "tools/manual-host-floem/Cargo.toml",
    "tools/manual-host-gpui/Cargo.toml", "scripts/screenshot/Cargo.toml",
)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def target_paths(root: Path, cwd: Path | None = None) -> list[Path]:
    return _target_paths(root, MANIFESTS, cwd=cwd)


def metadata_target_paths(root: Path, command: list[str], runner=subprocess.run) -> list[Path]:
    return _metadata_target_paths(root, command, MANIFESTS, runner=runner)


@contextmanager
def guard_lock(root: Path, cleanup: bool):
    """Keep the build/maintenance lock for the caller's entire operation."""
    path = lock_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as lock:
        yield lock if acquire(lock, blocking=not cleanup) else None


def run(command: list[str], cleanup: bool, root: Path) -> int:
    with guard_lock(root, cleanup) as lock:
        if lock is None:
            print("guarded cargo command is active; refusing cache maintenance", file=sys.stderr)
            return 3
        if cleanup:
            targets = metadata_target_paths(root, command)
        else:
            for target in producer_target_paths(root, command, MANIFESTS):
                initialize_target(target, root)
            targets = []
        if cleanup and active_open_files(targets):
            print("active cargo target files detected; refusing cache maintenance", file=sys.stderr)
            return 3
        result = subprocess.run(command, cwd=root if cleanup else None, check=False)
        if not cleanup or _operation_index(command)[0] != "clean":
            return result.returncode
        if result.returncode != 0:
            return result.returncode
        _, subcommand_index = _operation_index(command)
        prefix = command[:subcommand_index]
        tail_args = command[subcommand_index + 1 :]
        first_failure = result.returncode
        for manifest in MANIFESTS[1:]:
            child = subprocess.run(
                prefix + ["clean"] + tail_args + ["--manifest-path", str(root / manifest)],
                cwd=root, check=False,
            )
            if first_failure == 0 and child.returncode != 0:
                first_failure = child.returncode
            if first_failure != 0:
                break
        return first_failure


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("run", "cleanup"))
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("a Cargo command is required after --")
    if args.mode == "cleanup":
        try:
            _operation_index(command)
        except ValueError as error:
            parser.error(str(error))
    try:
        return run(command, args.mode == "cleanup", repo_root())
    except (OSError, RuntimeError, ValueError) as error:
        print(f"build cache guard failed safely: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
