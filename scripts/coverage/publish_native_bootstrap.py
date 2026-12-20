#!/usr/bin/env python3
"""Publish existing Root pre-native technical pins, without final native success."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts/coverage'),str(ROOT/'scripts/coverage/matrix')]
from common import require,InvalidEvidence,LOCKS,FIXTURE
from github_binding import REPOSITORY
from publish_root_documents import RootPublisher
from root_documents import blob_oid,read_blob
from native_bootstrap import MARKER,validate_bootstrap_payload,verify_bootstrap
from io_paths import safe_components,canonical_path
from safe_bundle import unique_json,LIMITS


def publish(client,payload,index,workspace):
    require(os.environ.get('GITHUB_ACTIONS')!='true','Actions cannot publish Root bootstrap pins')
    prefix='/repos/'+REPOSITORY;repo=client.get(prefix);user=client.authenticated_user()
    require(repo['full_name']==REPOSITORY and repo['fork'] is False and user['id']==repo['owner']['id'],'bootstrap publisher differs from existing Root')
    require(set(index)=={'anchor','source_snapshot','anchor_review'},'three Root bootstrap documents required')
    payload=dict(payload);documents={};bodies={}
    for name,record in index.items():
        require(set(record)=={'path','physical','sha256'},'bootstrap local index differs')
        canonical_path(record['path']);physical=safe_components(canonical_path(record['physical']))
        require(physical.is_relative_to(workspace) and physical.is_file() and 0<physical.stat().st_size<=LIMITS.manifest,'bootstrap local file outside checkout/size')
        raw=physical.read_bytes();require(hashlib.sha256(raw).hexdigest()==record['sha256'],'bootstrap reviewed local bytes changed')
        documents[name]={'path':record['path'],'sha256':record['sha256'],'size':len(raw),'blob_oid':blob_oid(raw)};bodies[name]=raw
    payload['documents']=documents
    anchor=unique_json(bodies['anchor']);snapshot=unique_json(bodies['source_snapshot'])
    require(anchor['workspace']==payload['canonical_workspace'] and anchor['source_snapshot']=={key:documents['source_snapshot'][key] for key in ('path','sha256')}
            and anchor['review_evidence']=={key:documents['anchor_review'][key] for key in ('path','sha256')},'pre-native Root anchor/source/review link differs')
    require({name for name in snapshot if name.endswith('Cargo.lock')}==LOCKS and FIXTURE in snapshot
            and len(snapshot)==anchor['expected']['source_count'],'pre-native full source/locks/fixture differ')
    binding=validate_bootstrap_payload(client,payload,payload['candidate_head'],repo)
    for name,raw in sorted(bodies.items()):
        result=client.post(prefix+'/git/blobs',{'content':base64.b64encode(raw).decode(),'encoding':'base64'})
        require(result['sha']==documents[name]['blob_oid'] and read_blob(client,documents[name])==raw,'bootstrap Git blob differs')
    for name,record in index.items():
        physical=safe_components(canonical_path(record['physical']))
        require(physical.read_bytes()==bodies[name],'bootstrap local bytes changed during publication')
    require(validate_bootstrap_payload(client,payload,payload['candidate_head'],repo)==binding,'bootstrap primary metadata changed during publication')
    body=MARKER+json.dumps(payload,sort_keys=True,separators=(',',':'));require(len(body)<=65536,'bootstrap Root comment size limit')
    result=client.post(prefix+'/issues/'+str(binding['pr'])+'/comments',{'body':body})
    final=verify_bootstrap(client,result['id'],payload['candidate_head'])
    require(final['comment_body_sha256']==hashlib.sha256(body.encode()).hexdigest(),'bootstrap published comment differs')
    return final


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--payload',required=True);parser.add_argument('--documents',required=True);args=parser.parse_args(argv)
    def read(name):
        path=safe_components(canonical_path(name));require(path.is_relative_to(ROOT) and path.stat().st_size<=LIMITS.manifest,'bootstrap publication control outside checkout/size')
        return unique_json(path.read_bytes())
    result=publish(RootPublisher(os.environ.get('GH_TOKEN')),read(args.payload),read(args.documents),ROOT)
    print(json.dumps(result,sort_keys=True));return 0

if __name__=='__main__':
    try:sys.exit(main())
    except (InvalidEvidence,OSError,ValueError,KeyError,TypeError) as error:
        print(str(error),file=sys.stderr);sys.exit(2)
