#!/usr/bin/env python3
"""実装の物理行数を200行以下に制限し、対象縮小や閾値変更を受け付けない。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from source_files import candidates, implementation


LIMIT = 200


def physical_lines(content: bytes) -> int:
    return content.count(b"\n") + int(bool(content) and not content.endswith(b"\n"))


def inspect(root: Path, *, changed: bool, base: str) -> dict:
    rows = []
    excluded_data = 0
    for path in candidates(root, changed=changed, base=base):
        if not implementation(path):
            excluded_data += 1
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"implementation must be a regular file: {path.relative_to(root)}")
        rows.append({"path": str(path.relative_to(root)), "lines": physical_lines(path.read_bytes())})
    violations = [row for row in rows if row["lines"] > LIMIT]
    return {
        "schema": "kcu-source-length-v1", "limit": LIMIT,
        "scope": "changed" if changed else "all", "base": base if changed else None,
        "implementation_files": len(rows), "non_implementation_data_files": excluded_data,
        "violations": violations, "admission": not violations,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--changed", action="store_true")
    parser.add_argument("--base", default="origin/master")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = inspect(args.root.resolve(), changed=args.changed, base=args.base)
    except (OSError, ValueError, UnicodeError) as error:
        print(f"source length check failed: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"source length: {result['scope']}, {result['implementation_files']} files, limit={LIMIT}")
        for row in result["violations"][:30]:
            print(f"{row['path']}: {row['lines']} lines exceeds {LIMIT}")
        print(f"violations={len(result['violations'])}; admission={result['admission']}")
    return 0 if result["admission"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
