#!/usr/bin/env python3
"""Initialize ownership metadata for a new or empty repository Cargo target."""

from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
from pathlib import Path


GUARD_PATH = Path(__file__).with_name("cargo-guard.py")
SPEC = importlib.util.spec_from_file_location("kcu_cargo_guard_init", GUARD_PATH)
assert SPEC and SPEC.loader
GUARD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GUARD)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=GUARD.repo_root())
    parser.add_argument("--target-dir", type=Path, default=Path("target"))
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    target = args.target_dir if args.target_dir.is_absolute() else root / args.target_dir
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    try:
        lease_path = GUARD.lock_path(root)
        lease_path.parent.mkdir(parents=True, exist_ok=True)
        with lease_path.open("a+") as lease:
            GUARD.acquire(lease, blocking=True)
            GUARD.initialize_target(target, root)
            if command:
                return subprocess.run(command, check=False).returncode
    except (OSError, ValueError) as error:
        print(f"Cargo target initialization refused safely: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
