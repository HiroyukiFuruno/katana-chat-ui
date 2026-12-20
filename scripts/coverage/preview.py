#!/usr/bin/env python3
"""Local candidate diagnostics only; never substitutes for formal coverage."""
import sys
from common import InvalidEvidence
from required import arguments, verify_candidate
from io_paths import load_io
from common import require

if __name__ == "__main__":
    try:
        args = arguments()
        require(bool(args.io_bindings) == bool(args.io_bindings_sha256), "I/O mapping needs external SHA")
        io = load_io(args.io_bindings, args.io_bindings_sha256) if args.io_bindings else None
        sys.exit(verify_candidate(args, io=io))
    except (InvalidEvidence, OSError, ValueError, KeyError, TypeError, IndexError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
