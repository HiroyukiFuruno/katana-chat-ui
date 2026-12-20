#!/usr/bin/env python3
"""Unintegrated, fail-closed official LLVM coverage matrix CLI."""

import argparse
import json
from pathlib import Path
import sys

from artifacts import InvalidEvidence, checked_json, save_json, sha256
from collector import collect
from io_paths import load_io
from plan import prepare, prepare_reviewed


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    mac = commands.add_parser("prepare-mac")
    for name in ("capture", "baseline-json", "source-snapshot", "workspace", "workspace-metadata", "output"):
        mac.add_argument(f"--{name}", required=True)
    reviewed = commands.add_parser("prepare-reviewed")
    for name in ("anchor", "anchor-sha256", "output"):
        reviewed.add_argument(f"--{name}", required=True)
    run = commands.add_parser("collect")
    for name in ("manifest", "manifest-sha256", "output"):
        run.add_argument(f"--{name}", required=True)
    run.add_argument("--anchor-sha256")
    for command in (mac, reviewed, run):
        command.add_argument("--io-bindings")
        command.add_argument("--io-bindings-sha256")
    return parser.parse_args(argv)


def main(argv=None):
    args = arguments(argv)
    io = None
    io_ready = False
    output_existed = False
    try:
        if bool(args.io_bindings) != bool(args.io_bindings_sha256):
            raise InvalidEvidence("I/O mapping requires external binding SHA")
        from io_paths import io_for
        io = load_io(args.io_bindings, args.io_bindings_sha256) if args.io_bindings else io_for(None)
        output_existed = io.physical(args.output).exists()
        io_ready = True
        if args.command == "prepare-mac":
            plan = prepare(args.capture, args.baseline_json, args.source_snapshot, args.workspace,
                           args.workspace_metadata, io=io)
            save_json(args.output, plan, io=io)
            print(json.dumps({"plan": args.output, "sha256": sha256(io.physical(args.output))}, ensure_ascii=False))
            return 0
        if args.command == "prepare-reviewed":
            plan = prepare_reviewed(args.anchor, args.anchor_sha256, io=io)
            save_json(args.output, plan, io=io)
            print(json.dumps({"plan": args.output, "sha256": sha256(io.physical(args.output))}, ensure_ascii=False))
            return 0
        reviewed = {"path": str(Path(args.manifest).absolute()), "sha256": args.manifest_sha256}
        result = collect(checked_json(reviewed, io=io), args.output, reviewed, args.anchor_sha256, io=io)
        print(json.dumps(result, ensure_ascii=False))
        return result["exit"]
    except (InvalidEvidence, OSError, ValueError, KeyError, TypeError, IndexError) as error:
        failure = {"admission": False, "exit": 2, "error": str(error),
                   "required_gate_integrated": False}
        output = None
        if io_ready:
            try:
                output = io.physical(args.output)
            except InvalidEvidence:
                pass
        if output is not None and args.command == "collect" and not output_existed and output.is_dir():
            try:
                logical_failure = io.canonical(output) / "failure.json"
                if not io.physical(logical_failure).exists():
                    save_json(logical_failure, failure, io=io)
            except InvalidEvidence:
                pass
        print(json.dumps(failure, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
