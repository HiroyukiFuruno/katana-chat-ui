"""Validation and initialization of repository-owned target directories."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from cargo_guard_git import (
    CACHEDIR_TAG,
    _path_has_symlink,
    _validate_git_checkout,
    _validate_git_target_contents,
    owned_target,
)
from cargo_guard_leases import _acquire_target_init_lock


def validate_targets(root: Path, candidates: list[Path], runner=subprocess.run) -> list[Path]:
    root = root.resolve()
    _validate_git_checkout(root, runner=runner)
    targets: list[Path] = []
    for candidate in candidates:
        candidate = candidate.absolute()
        if _path_has_symlink(candidate, root):
            raise ValueError(f"target path contains symlink: {candidate}")
        path = candidate.resolve()
        try:
            relative = path.relative_to(root)
        except ValueError as error:
            raise ValueError(f"target is outside repository scope: {candidate}") from error
        if not relative.parts or ".git" in relative.parts:
            raise ValueError(f"target overlaps repository metadata: {path}")
        if "src" in relative.parts:
            raise ValueError(f"target overlaps source: {path}")
        if path.exists() and not path.is_dir():
            raise ValueError(f"target is not a directory: {path}")
        if path.exists() and not owned_target(path):
            raise ValueError(f"target ownership tag missing or invalid: {path}")
        if path.exists():
            _validate_git_target_contents(root, path, runner=runner)
        if path not in targets:
            targets.append(path)
    return targets


def initialize_target(path: Path, root: Path) -> Path:
    """Tag only a newly created or completely empty in-repository target directory."""
    root = root.resolve()
    _validate_git_checkout(root)
    lease_path = root / "tmp" / "maintenance" / "target-init.lock"
    lease_path.parent.mkdir(parents=True, exist_ok=True)
    with lease_path.open("a+") as lock:
        _acquire_target_init_lock(lock)
        return _initialize_target_locked(path, root)


def _initialize_target_locked(path: Path, root: Path) -> Path:
    candidate = path.absolute()
    if _path_has_symlink(candidate, root):
        raise ValueError(f"target path contains symlink: {candidate}")
    target = candidate.resolve()
    try:
        relative = target.relative_to(root)
    except ValueError as error:
        raise ValueError(f"target is outside repository scope: {candidate}") from error
    if not relative.parts or ".git" in relative.parts:
        raise ValueError(f"target overlaps repository metadata: {target}")
    if "src" in relative.parts:
        raise ValueError(f"target overlaps source: {target}")
    if target.exists() and not target.is_dir():
        raise ValueError(f"target is not a directory: {target}")
    if target.exists() and owned_target(target):
        return target
    if target.exists():
        try:
            next(target.iterdir())
        except StopIteration:
            pass
        else:
            raise ValueError(f"target ownership tag missing or invalid: {target}")
        _validate_git_target_contents(root, target)
    else:
        target.mkdir(parents=True)
    tag = target / "CACHEDIR.TAG"
    try:
        descriptor = os.open(tag, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        if owned_target(target):
            return target
        raise ValueError(f"target ownership tag missing or invalid: {target}")
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(CACHEDIR_TAG.encode("ascii") + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    return target


def target_paths(root: Path, manifests: tuple[str, ...], cwd: Path | None = None) -> list[Path]:
    base = (cwd or Path.cwd()).resolve()
    candidates = [root / Path(manifest).parent / "target" for manifest in manifests]
    explicit = os.environ.get("CARGO_TARGET_DIR")
    if explicit:
        candidates.append(base / explicit)
    return validate_targets(root, candidates)
