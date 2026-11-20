#!/usr/bin/env python3
"""Execute the existing Git-checkout cargo guard against explicit subject S."""
import argparse
import importlib.util
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts/coverage'),str(ROOT/'scripts/coverage/matrix')]
from common import require
from io_paths import safe_components,canonical_path


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source',required=True)
    parser.add_argument('command',nargs=argparse.REMAINDER);args=parser.parse_args(argv)
    command=args.command[1:] if args.command[:1]==['--'] else args.command
    require(command and command[0]=='cargo','subject guard only wraps Cargo')
    source=safe_components(canonical_path(args.source));path=ROOT/'scripts/maintenance/cargo-guard.py'
    definition=importlib.util.spec_from_file_location('trusted_measurement_cargo_guard',path)
    module=importlib.util.module_from_spec(definition);definition.loader.exec_module(module)
    return module.run(command,False,source)

if __name__=='__main__':sys.exit(main())
