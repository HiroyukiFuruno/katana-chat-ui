#!/usr/bin/env python3
"""Validate staged README, otherwise retain all existing pre-commit checks."""
from __future__ import annotations
import subprocess
import sys

from issue_gate import GateError, git
from dispatch import default_remote_is_current
from pathlib import Path

def pre_pr(root: Path) -> int:
    try:
        branch = str(git(root, "branch", "--show-current")).strip()
        head = str(git(root, "rev-parse", "HEAD")).strip()
        clean = not str(git(root, "status", "--porcelain")).strip()
        if branch and not branch.startswith("release/") and clean and default_remote_is_current(root):
            updates = f"HEAD {head} refs/heads/{branch} {'0'*len(head)}\n"
            command = [sys.executable, "scripts/hooks/docs_scope.py"]
            scope = subprocess.check_output(command + ["classify", "--push"], cwd=root, input=updates, text=True).strip()
            if scope == "documentation":
                return subprocess.run(command + ["validate", "--push"], cwd=root, input=updates, text=True).returncode
    except (GateError, OSError, subprocess.CalledProcessError):
        pass
    return subprocess.run(["just", "release-verify"], cwd=root).returncode


def main() -> int:
    try:
        root = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip()
        if sys.argv[1:] == ["--pre-pr"]:
            return pre_pr(Path(root))
        if sys.argv[1:]:
            raise ValueError("unknown hook mode")
        scope = subprocess.check_output([sys.executable, "scripts/hooks/docs_scope.py", "classify", "--staged"], cwd=root, text=True).strip()
        status = subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).splitlines()
        if scope == "documentation" and status and all(line[1] == " " for line in status):
            return subprocess.run([sys.executable, "scripts/hooks/docs_scope.py", "validate", "--staged"], cwd=root).returncode
        for target in ("fmt-check", "lint", "ast-lint"):
            code = subprocess.run(["just", target], cwd=root).returncode
            if code:
                return code
        return 0
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(exc, file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
