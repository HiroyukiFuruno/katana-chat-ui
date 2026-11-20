#!/usr/bin/env python3
"""Read primary metadata and verify already-downloaded archive bytes; no formal admission."""
import argparse
import json
import os
import sys
from pathlib import Path
from common import InvalidEvidence, require, sha256
from github_binding import GitHubReadClient, verify_reviewed_transport


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comment-id", type=int, required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--pins", required=True)
    parser.add_argument("--archives", required=True)
    args = parser.parse_args(argv)
    client = GitHubReadClient(os.environ.get("GH_TOKEN"))
    pins = json.loads(Path(args.pins).read_text())
    result = verify_reviewed_transport(client, args.comment_id, args.head, pins)
    from github_binding import REPOSITORY, PIN_MARKER
    comment = client.get("/repos/" + REPOSITORY + "/issues/comments/" + str(args.comment_id))
    require(sha256_bytes(comment["body"].encode()) == result["comment_body_sha256"], "Root comment changed")
    payload = json.loads(comment["body"][len(PIN_MARKER):])
    archives = json.loads(Path(args.archives).read_text())
    require(set(archives) == {record["producer"] for record in payload["producers"]}, "archive set differs")
    for record in payload["producers"]:
        archive = Path(archives[record["producer"]])
        require(archive.is_file() and not archive.is_symlink() and sha256(archive) == record["archive_sha256"],
                "downloaded archive bytes differ from primary API digest")
    print(json.dumps(result, sort_keys=True))
    return 0


def sha256_bytes(value):
    import hashlib
    return hashlib.sha256(value).hexdigest()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (InvalidEvidence, OSError, ValueError, KeyError, TypeError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
