#!/usr/bin/env python3
"""Concrete V4 Root-documents + producer staging + prefix materialize diagnostic.

It deliberately cannot call required.admit or execute LLVM/native commands.
"""
import argparse
import hashlib
import os
from pathlib import Path
import sys
from common import require,sha256,InvalidEvidence
from directory_io import fresh_directory,existing_directory
from github_binding import GitHubReadClient,REPOSITORY,PIN_MARKER,verify_complete_transport
from root_documents import deliver_documents,verify_documents
from safe_bundle import unique_json,LIMITS,CONTEXT_FIELDS,restore_bundle,verify_staging
from restore_review import merged_files
from safe_output import fresh_output
from io_paths import safe_components,canonical_path
from prefix_materialize import materialize,verify_materialized
from transport_fetch import download_archive


def fetch_complete(client,comment_id,head,output,workspace,*,verify_binding=verify_complete_transport):
    workspace=canonical_path(workspace)
    out=fresh_output(output,[workspace/'tmp/coverage-required/transport'],[workspace/name for name in ('scripts','crates','tools','.git')])
    comment=client.get('/repos/'+REPOSITORY+'/issues/comments/'+str(comment_id))
    require(comment['body'].startswith(PIN_MARKER),'Root handoff marker absent')
    payload=unique_json(comment['body'][len(PIN_MARKER):].encode())
    binding=verify_binding(client,comment_id,head,payload['pins'])
    require(hashlib.sha256(comment['body'].encode()).hexdigest()==binding['comment_body_sha256'],'Root handoff changed before fetch')
    with fresh_directory(workspace,out) as directory:
        archives={};restored={}
        for record in binding['producers']:
            require(type(record['archive_size']) is int and 0<record['archive_size']<=LIMITS.archive,'archive metadata size limit')
            path=out/(record['producer']+'.zip')
            download_archive(client,record['artifact_id'],path,record['archive_sha256'],expected_size=record['archive_size'],directory=directory)
            require(path.stat().st_size==record['archive_size'] and sha256(path)==record['archive_sha256'],'transferred archive identity differs')
            archives[record['producer']]=str(path)
        with directory.child('restored') as parent:
            for record in binding['producers']:
                context={key:record[key] for key in CONTEXT_FIELDS}
                restored[record['producer']]=restore_bundle(archives[record['producer']],record['archive_sha256'],
                    record['bundle_manifest_sha256'],context,parent.path/record['producer'],parent.path,parent_directory=parent)
        restored['root-documents']=deliver_documents(client,binding,directory)
        merged_files(restored,out)
        require(verify_binding(client,comment_id,head,payload['pins'])==binding,'Root metadata changed during fetch')
        for name,value in [('archives.json',archives),('restored.json',restored),('pins.json',payload['pins']),('binding.json',binding)]:directory.write_json(name,value)
        return binding


def read_control(root,name):
    path=safe_components(root/name)
    require(path.is_file() and path.stat().st_size<=32*1024*1024,'staging control metadata size limit')
    return unique_json(path.read_bytes())


def verified_inputs(client,comment_id,head,directory,workspace,*,verify_binding=verify_complete_transport):
    root=safe_components(canonical_path(directory));workspace=canonical_path(workspace)
    require(root.is_relative_to(workspace/'tmp/coverage-required/transport') and root.is_dir(),'staging root differs')
    pins=read_control(root,'pins.json');binding=verify_binding(client,comment_id,head,pins)
    require(read_control(root,'binding.json')==binding,'saved Root binding changed')
    archives=read_control(root,'archives.json');saved=read_control(root,'restored.json');restored={}
    require(set(archives)=={r['producer'] for r in binding['producers']},'producer archives closure differs')
    for record in binding['producers']:
        path=safe_components(canonical_path(archives[record['producer']]))
        require(path.parent==root and path.is_file() and path.stat().st_size==record['archive_size']
                and sha256(path)==record['archive_sha256'],'original archive changed')
        restored[record['producer']]=verify_staging(root/'restored'/record['producer'],record['bundle_manifest_sha256'],
            {key:record[key] for key in CONTEXT_FIELDS},record['archive_sha256'])
    require('root-documents' in saved,'Root document delivery absent')
    restored['root-documents']=saved['root-documents']
    documents=verify_documents(binding,restored['root-documents'],root)
    require(restored==saved,'mutable staging index differs from pinned inputs')
    files=merged_files(restored,root)
    require(verify_binding(client,comment_id,head,pins)==binding,'Root primary metadata changed')
    require(read_control(root,'pins.json')==pins and read_control(root,'binding.json')==binding
            and read_control(root,'restored.json')==saved,'controls changed during validation')
    return binding,restored,files,documents


def materialize_complete(client,comment_id,head,directory,output,workspace,*,verify_binding=verify_complete_transport,publish_ready=True):
    binding,restored,files,documents=verified_inputs(client,comment_id,head,directory,workspace,verify_binding=verify_binding)
    inputs=dict(binding,staging_root=str(directory))
    result=materialize(restored,inputs,output,workspace)
    final=verified_inputs(client,comment_id,head,directory,workspace,verify_binding=verify_binding)
    require(final==(binding,restored,files,documents),'external pins or staged inputs changed during materialization')
    from io_paths import load_io
    io=load_io(result['bindings_path'],result['bindings_sha256'])
    verify_materialized(files,binding['canonical_roots'],{str(k):str(v) for k,v in io.bindings.items()})
    # 同じPinnedReview/BoundPathsへ元のcanonical記録を渡す。
    # 実collectorは実行codeのbindingも含め正式接続前なので閉じたままにする。
    from review_pins import PinnedReview
    frozen=PinnedReview(documents['documents']['review_receipt'],binding['external_pins']['review_receipt'],
        {name:binding['external_pins'][name] for name in ('anchor','source_snapshot','plan')},io=io)
    frozen.verify()
    require(verified_inputs(client,comment_id,head,directory,workspace,verify_binding=verify_binding)==final,'Root inputs changed during final pin validation')
    verify_materialized(files,binding['canonical_roots'],{str(k):str(v) for k,v in io.bindings.items()})
    io.verify_pin()
    result.update(review_documents=documents['documents'],formal_admission=False)
    if publish_ready:
        with existing_directory(Path(output)) as target:target.write_json('transport-ready.json',result)
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--comment-id',type=int,required=True);parser.add_argument('--head',required=True)
    parser.add_argument('--staging',required=True);parser.add_argument('--materialized',required=True)
    args=parser.parse_args(argv);workspace=Path(__file__).resolve().parents[2]
    client=GitHubReadClient(os.environ.get('GH_TOKEN'))
    fetch_complete(client,args.comment_id,args.head,args.staging,workspace)
    materialize_complete(client,args.comment_id,args.head,args.staging,args.materialized,workspace)
    return 0

if __name__=='__main__':
    try:sys.exit(main())
    except (InvalidEvidence,OSError,ValueError,KeyError,TypeError) as error:
        print(str(error),file=sys.stderr);sys.exit(2)

