"""Create a producer transport directory, not review approval or coverage counts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from common import (LOCKS,MEMBERS,artifact,checked_json,require,head,source_modes,save_json)
from artifacts import check_artifact,check_sources
from io_paths import io_operation,load_io,io_for
from source_scope import workspace_sources
from safe_output import fresh_output
from safe_bundle import LIMITS,validate_context
from directory_io import fresh_directory


@io_operation
def stage_catalog(catalog,context,output,allowed_root,protected=(),*,io=None,trusted_root=None):
    validate_context(context)
    require(isinstance(catalog,list) and 0<len(catalog)<LIMITS.members,'bundle catalog size')
    records={}
    for record in catalog:
        require(set(record)=={'path','sha256','mode'} and record['mode'] in ('100644','100755'),'bad producer catalog')
        require(record['path'] not in records,'duplicate producer catalog path')
        actual=check_artifact({'path':record['path'],'sha256':record['sha256']},io=io)
        require(('100755' if actual.stat().st_mode&0o100 else '100644')==record['mode'],'producer catalog mode differs')
        records[record['path']]=record
    require(any(record['sha256']==context['source_snapshot_sha256'] for record in records.values()),'source snapshot absent from producer catalog')
    out=fresh_output(output,[allowed_root],list(protected)+[io.physical(name) for name in records])
    anchor=Path(allowed_root) if trusted_root is None else Path(trusted_root)
    require(out.is_relative_to(anchor),'producer output outside trusted root')
    with fresh_directory(anchor,out) as directory:
        entries=[];total=0
        with directory.child('payload') as payload:
            for index,name in enumerate(sorted(records)):
                record=records[name];actual=check_artifact({'path':name,'sha256':record['sha256']},io=io)
                basename=format(index,'08d');digest=hashlib.sha256();size=0
                with actual.open('rb') as source,payload.create_file(basename) as target:
                    while block:=source.read(1024*1024):
                        size+=len(block);total+=len(block)
                        require(size<=LIMITS.file and total<=LIMITS.expanded,'producer bundle size limit')
                        target.write(block);digest.update(block)
                require(digest.hexdigest()==record['sha256'],'producer input changed while copied')
                verified=check_artifact({'path':name,'sha256':record['sha256']},io=io)
                require(('100755' if verified.stat().st_mode&0o100 else '100644')==record['mode'],'producer mode changed while copied')
                entries.append({'canonical':name,'archive_path':'payload/'+basename,'sha256':record['sha256'],
                                'size':size,'mode':record['mode']})
        raw=(json.dumps({'schema':'coverage-producer-bundle-v1','context':context,'files':entries},sort_keys=True,indent=2)+'\n').encode()
        require(len(raw)<=LIMITS.manifest and total+len(raw)<=LIMITS.expanded,'producer bundle manifest/expanded limit')
        with directory.create_file('bundle.json') as target:target.write(raw)
        return {'manifest_sha256':hashlib.sha256(raw).hexdigest(),'files':len(entries),'formal_admission':False}


@io_operation
def producer_catalog(producer,directory,workspace,*,io=None):
    directory=Path(directory);workspace=Path(workspace)
    if producer=='mac-workspace-all-features':
        proposal=checked_json(artifact(directory/'anchor-candidate-inputs.json',io=io),io=io)
        capture=checked_json(proposal['baseline']['capture'],io=io)
        run=checked_json(capture['run'],io=io) if 'run' in capture else checked_json(artifact(directory/'run.json',io=io),io=io)
        source_record=run['source_snapshot'];modes=checked_json(run['source_modes'],io=io)
        require(proposal['source_snapshot']==source_record and proposal['workspace']==str(workspace),'capture source differs')
        tools=list(proposal['tools'].values())+[run['cargo_llvm_cov_binary']]
        metadata=run['workspace_metadata'];manifests=proposal['workspace_manifests']
        base_head=run['base_head']
    else:
        require(producer=='native','unknown producer')
        before=checked_json(artifact(directory/'source-before.json',io=io),io=io)
        after=checked_json(artifact(directory/'source-after.json',io=io),io=io)
        require(before==after,'native source before/after differs')
        anchor=checked_json(before['reviewed_anchor'],io=io)
        source_record=before['source_snapshot'];metadata=anchor['workspace_metadata'];manifests=anchor['workspace_manifests']
        require(anchor['workspace']==str(workspace) and anchor['source_snapshot']==source_record,'native source differs')
        modes=source_modes(workspace,before['files'],io=io);base_head=before['git_head'];tools=list(anchor['tools'].values())
    snapshot=check_sources({'workspace':str(workspace),'source_snapshot':source_record},
                           len(checked_json(source_record,io=io)),io=io)
    require({name for name in snapshot if name.endswith('Cargo.lock')}==LOCKS,'all seven locks required')
    scope=workspace_sources({'workspace':str(workspace),'workspace_metadata':metadata},snapshot,manifests,io=io)
    require(set(scope['members'])=={str(workspace/member) for member in MEMBERS},'all original seven members required')
    require(set(modes)==set(snapshot),'source mode catalog differs')
    names=[name for name in io.files(directory,'*') if io.physical(name).is_file()]
    records={str(name):artifact(name,io=io) for name in names}
    records[source_record['path']]=source_record
    records.update({str(workspace/name):{'path':str(workspace/name),'sha256':digest} for name,digest in snapshot.items()})
    records.update({record['path']:record for record in tools})
    catalog=[]
    for name,record in records.items():
        actual=check_artifact(record,io=io)
        mode=modes[str(Path(name).relative_to(workspace))] if Path(name).is_relative_to(workspace) and str(Path(name).relative_to(workspace)) in modes else ('100755' if actual.stat().st_mode&0o100 else '100644')
        catalog.append(dict(record,mode=mode))
    return catalog,source_record['sha256'],base_head


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('producer','input','output','candidate-head'):parser.add_argument('--'+name,required=True)
    parser.add_argument('--io-bindings');parser.add_argument('--io-bindings-sha256');args=parser.parse_args(argv)
    require(bool(args.io_bindings)==bool(args.io_bindings_sha256),'mapping pin missing')
    io=load_io(args.io_bindings,args.io_bindings_sha256) if args.io_bindings else io_for(None)
    root=Path(__file__).resolve().parents[2];workspace=io.canonical(root)
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='pull_request',
            'producer transport requires exact PR context')
    context={'producer':args.producer,'repository':os.environ.get('GITHUB_REPOSITORY'),'candidate_head':args.candidate_head,
             'run_id':int(os.environ['GITHUB_RUN_ID']),'run_attempt':int(os.environ['GITHUB_RUN_ATTEMPT']),
             'job_key':os.environ.get('GITHUB_JOB')}
    catalog,source_sha,base_head=producer_catalog(args.producer,args.input,workspace,io=io)
    context['source_snapshot_sha256']=source_sha;validate_context(context)
    require(base_head==args.candidate_head==head(workspace,io=io),'producer checkout/base differs from exact PR head')
    return stage_catalog(catalog,context,args.output,root/'tmp/coverage-required/bundles',
                         [io.physical(args.input)],io=io,trusted_root=root)


if __name__=='__main__':
    print(json.dumps(main(),sort_keys=True))
