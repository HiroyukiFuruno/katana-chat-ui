"""Shared fixtures and helpers for issue-gate tests."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_MANIFEST = b'''[package]\nname = "sample"\nversion = "0.1.0"\nedition = "2021"\n\n[dependencies]\nalpha = "1"\n'''
BASE_LOCK = b'''version = 4\n\n[[package]]\nname = "sample"\nversion = "0.1.0"\ndependencies = ["alpha 1.0.0"]\n\n[[package]]\nname = "alpha"\nversion = "1.0.0"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\n\n[[package]]\nname = "transitive"\nversion = "1.0.0"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\n'''
REGISTRY_SOURCE = "registry+https://github.com/rust-lang/crates.io-index"


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(["git", "-C", str(repo), *args], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {result.stderr}")
    return result


def write(repo: Path, relative: str, content: bytes) -> None:
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-m", message)
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def unit_environment(directory: Path) -> tuple[dict[str, str], Path]:
    commands = directory / "commands"
    commands.mkdir()
    marker = directory / "docker-refused"
    docker = commands / "docker"
    docker.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$KCU_UNIT_DOCKER_MARKER"\nexit 97\n')
    docker.chmod(0o755)
    environment = dict(os.environ)
    environment.update({"PATH": str(commands) + os.pathsep + environment.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1", "KCU_UNIT_DOCKER_MARKER": str(marker)})
    return environment, marker


def repository_fixture(root: Path) -> tuple[Path, str]:
    remote = root / "remote.git"
    repo = root / "repo"
    git(root, "init", "--bare", "--initial-branch=main", str(remote))
    git(root, "init", "--initial-branch=main", str(repo))
    git(repo, "config", "user.name", "Issue gate test")
    git(repo, "config", "user.email", "issue-gate@example.invalid")
    write(repo, "Cargo.toml", BASE_MANIFEST)
    write(repo, "Cargo.lock", BASE_LOCK)
    write(repo, "Justfile", b'COVERAGE_MIN_LINES := env_var_or_default("COVERAGE_MIN_LINES", "77")\n')
    base = commit(repo, "chore: initial fixture")
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-u", "origin", "main")
    git(repo, "fetch", "origin")
    git(repo, "remote", "set-head", "origin", "main")
    return repo, base


def lock_with_versions(alpha: str, transitive: str) -> bytes:
    return f'''version = 4

[[package]]
name = "sample"
version = "0.1.0"
dependencies = ["alpha {alpha}"]

[[package]]
name = "alpha"
version = "{alpha}"
source = "registry+https://github.com/rust-lang/crates.io-index"

[[package]]
name = "transitive"
version = "{transitive}"
source = "registry+https://github.com/rust-lang/crates.io-index"
'''.encode()


def evidence_for(repo: Path, changed_files: list[str], lock: bytes, *, alpha: str, transitive: str, local_sample_version: str | None = None) -> bytes:
    manifest_hash = hashlib.sha256((repo / "Cargo.toml").read_bytes()).hexdigest()
    lock_hash = hashlib.sha256(lock).hexdigest()
    direct = []
    transitive_changes = []
    if alpha != "1.0.0":
        direct.append({"name": "alpha", "source": REGISTRY_SOURCE, "from": "1.0.0", "to": alpha})
    if transitive != "1.0.0":
        transitive_changes.append({"name": "transitive", "source": REGISTRY_SOURCE, "from": "1.0.0", "to": transitive})
    if local_sample_version is not None:
        transitive_changes.append({"name": "sample", "source": "local", "from": "0.1.0", "to": local_sample_version})
    value = {"upstream_release": {"url": "https://example.invalid/releases/v2", "version": "2.0.0"}, "api_migration_note": "No migration required for this fixture.", "scopes": [{"manifest": "Cargo.toml", "manifest_sha256": manifest_hash, "lockfile": "Cargo.lock", "lock_sha256": lock_hash, "changed_files": sorted(changed_files), "direct_changes": direct, "transitive_changes": transitive_changes}], "verification": {"commands": ["just unit-test"], "strict_quality_gate": "just release-verify"}}
    return (json.dumps(value, indent=2) + "\n").encode()


def evidence_for_scope(repo: Path, manifest_path: str, lockfile_path: str, changed_files: list[str], old_manifest: bytes, old_lock: bytes) -> bytes:
    import issue_gate
    manifest = (repo / manifest_path).read_bytes()
    lock = (repo / lockfile_path).read_bytes()
    direct_names = issue_gate._direct_dependency_names(old_manifest, manifest_path) | issue_gate._direct_dependency_names(manifest, manifest_path)
    direct, transitive = issue_gate._package_changes(issue_gate._cargo_packages(old_lock, lockfile_path), issue_gate._cargo_packages(lock, lockfile_path), direct_names)
    value = {"upstream_release": {"url": "https://example.invalid/releases/v2", "version": "2.0.0"}, "api_migration_note": "No migration required for this fixture.", "scopes": [{"manifest": manifest_path, "manifest_sha256": hashlib.sha256(manifest).hexdigest(), "lockfile": lockfile_path, "lock_sha256": hashlib.sha256(lock).hexdigest(), "changed_files": sorted(changed_files), "direct_changes": direct, "transitive_changes": transitive}], "verification": {"commands": ["just unit-test"], "strict_quality_gate": "just release-verify"}}
    return (json.dumps(value, indent=2) + "\n").encode()
