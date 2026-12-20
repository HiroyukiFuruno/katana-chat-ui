#!/usr/bin/env python3
"""Transport already-reviewed Root documents; no approval or candidate change.

This network-writing CLI is a proposal only and is never executed by UNIT or CI.
It uses the existing Root publisher, not an Actions token or a new approval flag.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import urllib.request
from common import require,InvalidEvidence,sha256
from github_binding import API,REPOSITORY,PIN_MARKER,GitHubReadClient,NoRedirect,verify_reviewed_transport
from io_paths import canonical_path,safe_components
from root_documents import DOCUMENT_KEYS,blob_oid,validate_catalog
from safe_bundle import unique_json,LIMITS
from restore_review import verify_root_documents
from prefix_materialize import validate_roots


class RootPublisher(GitHubReadClient):
    def authenticated_user(self):return self._request('/user')

    def post(self,endpoint,value):
        prefix='/repos/'+REPOSITORY
        import re
        require(endpoint==prefix+'/git/blobs' or re.fullmatch(re.escape(prefix)+r'/issues/[1-9][0-9]*/comments',endpoint),'unsupported Root publication endpoint')
        request=urllib.request.Request(API+endpoint,data=json.dumps(value).encode(),headers={
            'Accept':'application/vnd.github+json','Authorization':'Bearer '+self.token,
            'Content-Type':'application/json','X-GitHub-Api-Version':'2022-11-28'},method='POST')
        with urllib.request.build_opener(NoRedirect).open(request,timeout=30) as response:
            require(response.status==201 and response.url==API+endpoint,'unexpected Root publication response')
            raw=response.read(16*1024*1024+1);require(len(raw)<=16*1024*1024,'Root publication response limit')
            return unique_json(raw)


def local_documents(index,pins,workspace,head,pr):
    require(isinstance(index,dict) and set(index)==DOCUMENT_KEYS,'all six document paths required')
    catalog={};bodies={};files={}
    for name,record in index.items():
        require(set(record)=={'path','physical','sha256'},'Root local document index differs')
        canonical_path(record['path']);physical=safe_components(canonical_path(record['physical']))
        require(physical.is_relative_to(workspace) and physical.is_file() and physical.stat().st_size<=LIMITS.manifest,'Root document outside checkout or size limit')
        raw=physical.read_bytes();digest=hashlib.sha256(raw).hexdigest()
        require(digest==record['sha256'],'Root local document differs from technical review')
        catalog[name]={'path':record['path'],'sha256':digest,'size':len(raw),'blob_oid':blob_oid(raw)}
        bodies[name]=raw
        files[record['path']]={'physical':str(physical),'sha256':digest,'size':len(raw),'mode':'100644'}
    validate_catalog(catalog,pins)
    verified=verify_root_documents({'root-documents':{'files':files}},pins,workspace,head,pr)
    require(verified['documents']=={name:catalog[name]['path'] for name in verified['documents']},'local Root document roles differ')
    return catalog,bodies


def publish(client,source_comment_id,head,index,roots,workspace):
    require(os.environ.get('GITHUB_ACTIONS')!='true','Actions cannot publish Root technical pins')
    prefix='/repos/'+REPOSITORY
    repo=client.get(prefix);user=client.authenticated_user()
    require(repo['full_name']==REPOSITORY and user['id']==repo['owner']['id'],'publisher is not existing Root identity')
    comment=client.get(prefix+'/issues/comments/'+str(source_comment_id))
    require(comment['body'].startswith(PIN_MARKER),'existing Root handoff absent')
    payload=unique_json(comment['body'][len(PIN_MARKER):].encode())
    source_schema=payload['schema']
    require(source_schema in {'root-coverage-transport-v3','root-coverage-transport-v5-draft','root-coverage-transport-v6-draft'},'final Root source handoff schema differs')
    original=verify_reviewed_transport(client,source_comment_id,head,payload['pins'],schema=source_schema)
    require(hashlib.sha256(comment['body'].encode()).hexdigest()==original['comment_body_sha256'],'source Root handoff changed')
    validate_roots(roots)
    catalog,bodies=local_documents(index,payload['pins'],workspace,head,original['pr'])
    for name,raw in sorted(bodies.items()):
        result=client.post(prefix+'/git/blobs',{'content':base64.b64encode(raw).decode(),'encoding':'base64'})
        require(result['sha']==catalog[name]['blob_oid'],'published Git blob OID differs')
        from root_documents import read_blob
        require(read_blob(client,catalog[name])==raw,'published Git blob not readable identically')
    require(local_documents(index,payload['pins'],workspace,head,original['pr'])==(catalog,bodies),'local reviewed bytes changed during publication')
    require(verify_reviewed_transport(client,source_comment_id,head,payload['pins'],schema=source_schema)==original,'source Root metadata changed during publication')
    payload.update(schema='root-coverage-transport-v6' if source_schema=='root-coverage-transport-v6-draft' else ('root-coverage-transport-v5' if source_schema=='root-coverage-transport-v5-draft' else 'root-coverage-transport-v4'),documents=catalog,canonical_roots=roots)
    body=PIN_MARKER+json.dumps(payload,sort_keys=True,separators=(',',':'))
    require(len(body)<=65536,'Root comment size limit')
    result=client.post(prefix+'/issues/'+str(original['pr'])+'/comments',{'body':body})
    from github_binding import verify_complete_transport
    from v7_binding import verify_v7_complete_transport
    from v8_binding import verify_v8_complete_transport
    verifier=verify_v8_complete_transport if source_schema=='root-coverage-transport-v6-draft' else (verify_v7_complete_transport if source_schema=='root-coverage-transport-v5-draft' else verify_complete_transport)
    final=verifier(client,result['id'],head,payload['pins'])
    require(final['comment_body_sha256']==hashlib.sha256(body.encode()).hexdigest(),'published Root comment bytes differ')
    return {'comment_id':result['id'],'comment_body_sha256':final['comment_body_sha256'],
            'four_external_pins':payload['pins'],'formal_admission':False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-comment-id',type=int,required=True);parser.add_argument('--head',required=True)
    parser.add_argument('--document-index',required=True);parser.add_argument('--canonical-roots',required=True)
    args=parser.parse_args(argv);root=Path(__file__).resolve().parents[2]
    def read(path):
        path=safe_components(canonical_path(path));require(path.is_relative_to(root) and path.stat().st_size<=LIMITS.manifest,'Root publication index outside checkout or too large')
        return unique_json(path.read_bytes())
    result=publish(RootPublisher(os.environ.get('GH_TOKEN')),args.source_comment_id,args.head,
        read(args.document_index),read(args.canonical_roots),root)
    print(json.dumps(result,sort_keys=True));return 0

if __name__=='__main__':
    try:sys.exit(main())
    except (InvalidEvidence,OSError,ValueError,KeyError,TypeError) as error:
        print(str(error),file=sys.stderr);sys.exit(2)
