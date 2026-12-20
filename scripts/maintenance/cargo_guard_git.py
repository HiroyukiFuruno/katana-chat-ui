"""Git and ownership boundaries for Cargo target directories."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

CACHEDIR_TAG = "Signature: 8a477f597d28d172789f06886806bc55"


def _path_has_symlink(path: Path, root: Path) -> bool:
    current = root
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        return False
    for part in parts:
        current /= part
        if current.is_symlink():
            return True
    return False


def _git_environment() -> dict[str, str]:
    environment = os.environ.copy()
    for key in tuple(environment):
        if key.startswith("GIT_"):
            environment.pop(key)
    environment["GIT_TERMINAL_PROMPT"] = "0"
    return environment


def _git_output(root: Path, arguments: list[str], runner=subprocess.run) -> str:
    try:
        result = runner(
            ["git", "--literal-pathspecs", "-C", str(root), *arguments],
            cwd=root, env=_git_environment(), capture_output=True, text=True, check=False,
        )
    except OSError as error:
        raise ValueError(f"git inspection unavailable: {error}") from error
    if result.returncode != 0:
        detail = (result.stderr or "").strip()
        suffix = f": {detail}" if detail else ""
        raise ValueError(f"git inspection failed{suffix}")
    return result.stdout


def _validate_git_checkout(root: Path, runner=subprocess.run) -> None:
    output = _git_output(root, ["rev-parse", "--show-toplevel"], runner=runner).strip()
    if not output:
        raise ValueError("git checkout root is empty")
    reported = Path(output).resolve()
    if reported != root:
        raise ValueError(f"git checkout root mismatch: {reported}")


def _validate_git_target_contents(root: Path, target: Path, runner=subprocess.run) -> None:
    relative = target.relative_to(root).as_posix()
    contents = _git_output(
        root, ["ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", f"{relative}/"], runner=runner
    )
    if any(contents.split("\0")):
        raise ValueError(f"target contains repository files: {target}")


def owned_target(path: Path) -> bool:
    tag = path / "CACHEDIR.TAG"
    descriptor: int | None = None
    try:
        initial = tag.lstat()
        if not stat.S_ISREG(initial.st_mode):
            return False
        if os.name != "nt":
            nofollow = getattr(os, "O_NOFOLLOW", 0)
            if not nofollow:
                return False
            descriptor = os.open(tag, os.O_RDONLY | os.O_NONBLOCK | nofollow)
        else:
            descriptor = os.open(tag, os.O_RDONLY)
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode):
            return False
        return os.read(descriptor, len(CACHEDIR_TAG)) == CACHEDIR_TAG.encode("ascii")
    except (OSError, UnicodeError):
        return False
    finally:
        if descriptor is not None:
            os.close(descriptor)
