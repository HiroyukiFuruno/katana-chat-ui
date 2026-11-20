#!/usr/bin/env python3
"""Validate already-staged Root inputs; no repeat download or formal admission."""
import argparse
import json
import os
from pathlib import Path
import sys
from common import InvalidEvidence,require,sha256,save_json
from github_binding import GitHubReadClient,verify_reviewed_transport
from restore_review import verify_root_documents
from io_paths import safe_components
from safe_bundle import unique_json,verify_staging,CONTEXT_FIELDS
from directory_io import existing_directory


def prepare(client,comment_id,head,directory,workspace):
    root=safe_components(Path(directory).absolute())
    require(root.is_relative_to(workspace/'tmp/coverage-required/transport') and root.is_dir(),'input staging root differs')
    def read(name):
        path=safe_components(root/name)
        require(path.is_file() and path.stat().st_size<=32*1024*1024,'staging control metadata size limit')
        return unique_json(path.read_bytes())
    pins=read('pins.json');binding=verify_reviewed_transport(client,comment_id,head,pins)
    require(read('binding.json')==binding,'staged binding changed')
    archives=read('archives.json');saved=read('restored.json');restored={}
    for record in binding['producers']:
        archive=safe_components(Path(archives[record['producer']]))
        require(archive.is_relative_to(root) and archive.is_file() and archive.stat().st_size==record['archive_size']
                and sha256(archive)==record['archive_sha256'],'archive changed after fetch')
        context={key:record[key] for key in CONTEXT_FIELDS}
        restored[record['producer']]=verify_staging(root/'restored'/record['producer'],
            record['bundle_manifest_sha256'],context,record['archive_sha256'])
    require(restored==saved,'mutable staging index differs from pinned manifest')
    result=verify_root_documents(restored,pins,root,head,binding["pr"])
    require(verify_reviewed_transport(client,comment_id,head,pins)==binding,'Root metadata changed during preparation')
    require(read('pins.json')==pins and read('binding.json')==binding and read('restored.json')==saved,
            'staging control documents changed')
    for record in binding['producers']:
        require(sha256(safe_components(Path(archives[record['producer']])))==record['archive_sha256'],
                'archive changed during preparation')
    with existing_directory(root) as directory:
        directory.write_json('review-inputs.json',result)
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--comment-id',type=int,required=True);parser.add_argument('--head',required=True)
    parser.add_argument('--input',required=True);args=parser.parse_args(argv)
    result=prepare(GitHubReadClient(os.environ.get('GH_TOKEN')),args.comment_id,args.head,args.input,
                   Path(__file__).resolve().parents[2])
    print(json.dumps(result,sort_keys=True));return 0

if __name__=='__main__':
    try:sys.exit(main())
    except (InvalidEvidence,OSError,ValueError,KeyError,TypeError) as error:
        print(str(error),file=sys.stderr);sys.exit(2)
