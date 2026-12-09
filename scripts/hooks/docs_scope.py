#!/usr/bin/env python3
"""Conservatively classify and validate documentation-only Git changes."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit


# README is public prose; other documents may be inputs to release or product checks.
ALLOWED = frozenset({"README.md", "README.ja.md"})
OID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
REGULAR = b"100644"


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "--no-replace-objects", *args])


def revision(value: str) -> str:
    if not OID.fullmatch(value) or not any(c != "0" for c in value):
        raise ValueError("expected nonzero full commit id")
    return git("rev-parse", "--verify", value + "^{commit}").decode().strip()


def changes(*args: str) -> list[str] | None:
    raw = git("diff", "--raw", "--no-ext-diff", "--no-renames", "-z", *args, "--")
    if not raw or not raw.endswith(b"\0"):
        return None
    rows = raw[:-1].split(b"\0")
    if len(rows) % 2:
        return None
    paths = []
    for meta, name in zip(rows[::2], rows[1::2], strict=True):
        old, new, _, _, status = meta.removeprefix(b":").split()
        path = name.decode("utf-8")
        if path not in ALLOWED or new != REGULAR:
            return None
        if not ((status == b"M" and old == REGULAR) or (status == b"A" and old == b"000000")):
            return None
        paths.append(path)
    return paths


def range_paths(base: str, head: str) -> list[str] | None:
    base, head = revision(base), revision(head)
    if subprocess.run(["git", "merge-base", "--is-ancestor", base, head]).returncode:
        return None
    return changes(base, head)


def push_ranges(text: str) -> list[tuple[str, str]] | None:
    ranges = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) != 4:
            return None
        local, head, remote, base = fields
        if not remote.startswith("refs/heads/") or not OID.fullmatch(head) or not OID.fullmatch(base):
            return None
        if set(head) == {"0"}:
            return None
        if set(base) == {"0"}:
            default = git("symbolic-ref", "refs/remotes/origin/HEAD").decode().strip()
            if default not in {"refs/remotes/origin/master", "refs/remotes/origin/main"}:
                return None
            base = git("merge-base", default, head).decode().strip()
        # Every pushed commit must be docs-only; a mixed change reverted in a later
        # commit cannot be hidden by the net diff.
        if range_paths(base, head) is None:
            return None
        for commit in git("rev-list", f"{base}..{head}").decode().splitlines():
            parents = git("rev-list", "--parents", "-n", "1", commit).decode().split()
            if len(parents) != 2 or range_paths(parents[1], commit) is None:
                return None
        ranges.append((base, head))
    return ranges or None


def validate_content(path: str, body: bytes, tree: str) -> None:
    text = body.decode("utf-8")
    if "\0" in text or not text.endswith("\n"):
        raise ValueError(f"{path}: invalid text or missing final newline")
    # Ignore fenced and inline code before checking Markdown/HTML links.
    text = re.sub(r"(?ms)^\s*(?:```|~~~)[^\n]*\n.*?^\s*(?:```|~~~)\s*$", "", text)
    text = re.sub(r"`[^`\n]*`", "", text)
    links = re.findall(r"!?\[[^\]\n]*\]\(\s*<?([^\s)>]+)>?", text)
    links += re.findall(r'(?:href|src)=["\']([^"\']+)["\']', text)
    links += re.findall(r"(?m)^\s*\[[^\]\n]+\]:\s*<?([^\s>]+)>?", text)
    for target in links:
        if target.startswith("#"):
            continue
        url = urlsplit(target)
        if url.scheme in {"http", "https"}:
            if not url.hostname:
                raise ValueError(f"{path}: invalid URL {target}")
            continue
        if url.scheme in {"mailto"}:
            continue
        if url.scheme or url.netloc or not url.path:
            raise ValueError(f"{path}: unsupported link {target}")
        dest = PurePosixPath(path).parent / unquote(url.path)
        if dest.is_absolute() or ".." in dest.parts:
            raise ValueError(f"{path}: invalid local link {target}")
        git("cat-file", "-e", f"{tree}:{dest}")


def validate(paths: list[str], tree: str) -> None:
    for path in paths:
        spec = f"{tree}:{path}" if tree else f":{path}"
        validate_content(path, git("show", spec), tree)
        print(f"Documentation validated: {path}", file=sys.stderr)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["classify", "validate"])
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--push", action="store_true")
    group.add_argument("--base")
    p.add_argument("--head")
    args = p.parse_args()
    try:
        if args.staged and not args.head:
            candidates = [(changes("--cached"), git("write-tree").decode().strip())]
        elif args.push and not args.head:
            ranges = push_ranges(sys.stdin.read())
            candidates = [(range_paths(base, head), head) for base, head in ranges] if ranges else []
        elif args.base and args.head:
            candidates = [(range_paths(args.base, args.head), args.head)]
        else:
            candidates = []
        scoped = bool(candidates) and all(paths for paths, _ in candidates)
        if args.action == "classify":
            print("documentation" if scoped else "full")
            return 0
        if not scoped:
            raise ValueError("change is not documentation-only")
        if args.staged:
            git("diff", "--cached", "--check")
        elif args.push:
            for base, head in ranges:
                git("diff", "--check", base, head)
        else:
            git("diff", "--check", args.base, args.head)
        for paths, tree in candidates:
            assert paths
            validate(paths, tree)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        if args.action == "classify":
            print("full")
            return 0
        print(f"Documentation validation failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
