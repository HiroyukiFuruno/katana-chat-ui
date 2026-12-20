#!/usr/bin/env python3
"""GET only Root handoff and exact producer archive bytes; never admits coverage."""
import argparse
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request
from common import InvalidEvidence, require, save_json, sha256
import hashlib
from contextlib import contextmanager
from directory_io import existing_directory,fresh_directory
from safe_bundle import LIMITS,CONTEXT_FIELDS,restore_bundle
from restore_review import merged_files
from github_binding import API, REPOSITORY, PIN_MARKER, GitHubReadClient, NoRedirect, verify_reviewed_transport
from safe_output import fresh_output


@contextmanager
def _archive_output(destination,directory):
    destination=Path(destination)
    if directory is not None:
        require(destination.parent==directory.path,'archive directory capability differs')
        with directory.create_file(destination.name) as output:yield output
    else:
        with existing_directory(destination.parent) as parent:
            with parent.create_file(destination.name) as output:yield output


def download_archive(client, artifact_id, destination, expected_sha, *, expected_size=None,directory=None):
    endpoint = "/repos/" + REPOSITORY + "/actions/artifacts/" + str(artifact_id) + "/zip"
    request = urllib.request.Request(API + endpoint, headers={
        "Authorization": "Bearer " + client.token, "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"}, method="GET")
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=30):
            require(False, "archive redirect absent")
    except urllib.error.HTTPError as redirect:
        with redirect:
            require(redirect.code == 302, "archive did not return the primary API redirect")
            location = redirect.headers["Location"]
    parsed = urllib.parse.urlsplit(location)
    require(parsed.scheme == "https" and not parsed.username and not parsed.password
            and parsed.port in (None, 443) and parsed.hostname
            and (parsed.hostname.endswith(".blob.core.windows.net")
                 or parsed.hostname.endswith(".actions.githubusercontent.com")), "unrecognized artifact storage URL")
    # 一次APIの署名先へ匿名GETする。API tokenをstorageへ転送しない。
    anonymous = urllib.request.Request(location, method="GET")
    with urllib.request.build_opener(NoRedirect).open(anonymous, timeout=60) as source, _archive_output(destination,directory) as output:
        require(source.status == 200, "artifact storage failed")
        length=getattr(source,'headers',{}).get('Content-Length')
        if length is not None:
            require(length.isdecimal() and int(length)<=LIMITS.archive,'archive Content-Length limit')
        maximum=LIMITS.archive if expected_size is None else min(LIMITS.archive,expected_size)
        require(type(maximum) is int and maximum>0,'invalid archive transfer bound')
        size=0
        while block := source.read(1024 * 1024):
            size+=len(block)
            require(size<=maximum,"archive transfer size limit")
            output.write(block)
    require(sha256(destination) == expected_sha, "downloaded archive digest differs")


def fetch(client, comment_id, head, output, workspace):
    out = fresh_output(output, [workspace / "tmp/coverage-required/transport"],
                       [workspace / name for name in ("scripts", "crates", "tools", ".git")])
    endpoint = "/repos/" + REPOSITORY + "/issues/comments/" + str(comment_id)
    comment = client.get(endpoint)
    require(comment["body"].startswith(PIN_MARKER), "Root transport body absent")
    payload = json.loads(comment["body"][len(PIN_MARKER):])
    binding = verify_reviewed_transport(client, comment_id, head, payload["pins"])
    require(hashlib.sha256(comment["body"].encode()).hexdigest() == binding["comment_body_sha256"],
            "Root comment changed before archive download")
    with fresh_directory(workspace,out) as directory:
        archives = {}
        for record in binding["producers"]:
            require(type(record["archive_size"]) is int and 0 < record["archive_size"] <= LIMITS.archive,"archive metadata size limit")
            path = out / (record["producer"] + ".zip")
            download_archive(client, record["artifact_id"], path, record["archive_sha256"],expected_size=record["archive_size"],directory=directory)
            require(path.stat().st_size==record["archive_size"] and sha256(path)==record["archive_sha256"],"transferred archive differs from primary metadata")
            archives[record["producer"]] = str(path)
        require(verify_reviewed_transport(client, comment_id, head, payload["pins"]) == binding,
                "Root metadata identity changed during transport")
        restored={}
        with directory.child('restored') as restored_directory:
            for record in binding['producers']:
                context={key:record[key] for key in CONTEXT_FIELDS}
                restored[record['producer']]=restore_bundle(archives[record['producer']],record['archive_sha256'],
                    record['bundle_manifest_sha256'],context,out/'restored'/record['producer'],out/'restored',parent_directory=restored_directory)
        merged_files(restored,out)
        require(verify_reviewed_transport(client,comment_id,head,payload['pins'])==binding,
                'Root metadata changed during archive restore')
        directory.write_json('restored.json',restored)
        directory.write_json("pins.json",payload["pins"])
        directory.write_json("archives.json",archives)
        directory.write_json("binding.json",binding)
        return binding


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comment-id", type=int, required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[2]
    fetch(GitHubReadClient(os.environ.get("GH_TOKEN")), args.comment_id, args.head, args.output, root)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (InvalidEvidence, OSError, ValueError, KeyError, TypeError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
