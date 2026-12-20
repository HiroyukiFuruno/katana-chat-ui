"""Exact native cohort command-line pins."""
import argparse

def parse_args(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument('out')
    parser.add_argument('--reprobe-from')
    parser.add_argument('--source-snapshot')
    parser.add_argument('--source-snapshot-sha256')
    parser.add_argument('--reviewed-anchor')
    parser.add_argument('--reviewed-anchor-sha256')
    parser.add_argument('--canonical-cargo')
    parser.add_argument('--image-id')
    parser.add_argument('--image-receipt')
    parser.add_argument('--image-receipt-sha256')
    parser.add_argument('--cohort-id')
    parser.add_argument('--workspace')
    parser.add_argument('--code-origin')
    parser.add_argument('--code-origin-sha256')
    parser.add_argument('--execution-source')
    parser.add_argument('--execution-source-sha256')
    parser.add_argument('--io-bindings')
    parser.add_argument('--io-bindings-sha256')
    args = parser.parse_args(argv)
    if bool(args.io_bindings) != bool(args.io_bindings_sha256):
        parser.error('I/O mapping requires external binding SHA')
    fresh = (args.source_snapshot, args.source_snapshot_sha256, args.reviewed_anchor, args.reviewed_anchor_sha256)
    if any((value is not None for value in fresh)) and (not all(fresh)):
        parser.error('fresh cohort requires explicit snapshot/anchor paths and external SHAs')
    return args
