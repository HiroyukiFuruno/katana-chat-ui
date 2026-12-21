#!/usr/bin/env python3
"""Fresh local and same-run CI coverage; only aggregate official JSON admits quality."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts/coverage'),str(ROOT/'scripts/coverage/matrix'),str(ROOT/'scripts/coverage/native')]
from common import require,InvalidEvidence,snapshot,source_modes,head,artifact,save_json,checked_json,threshold
from io_paths import canonical_path,safe_components,IdentityIO
from execution_authority import GitAuthority,CodeAuthority
from cohort_origin import create_origin
from chain_context import ChainClient,runtime,needs_file,coherent
from chain_artifacts import metadata,discover,fetch_data,packet,unchanged
from chain_native import install_mac,run_native
from chain_package import package
from common_engine import prepare_plan,gate
from directory_io import fresh_directory
from measure_mac import measure


def source_sha(source):
    return hashlib.sha256((json.dumps(snapshot(source),ensure_ascii=False,indent=2)+'\n').encode()).hexdigest()


def output_values(value):
    allowed=('bundle_directory','manifest_sha256','source_sha256','source_head')
    require(all(name in value and isinstance(value[name],str) and '\n' not in value[name] and '\r' not in value[name] for name in allowed),'job output identity incomplete')
    target=os.environ.get('GITHUB_OUTPUT')
    if target:
        with safe_components(canonical_path(target)).open('a') as stream:
            for name in allowed:stream.write(name+'='+value[name]+'\n')
    return {name:value[name] for name in allowed}


def bind_source(source,clean):
    hashes=snapshot(source);modes=source_modes(source,hashes);base=head(source)
    authority=GitAuthority(source,base)
    binding=authority.bind(hashes,modes) if clean else {'context':'worktree-quality','base_head':base,'candidate_head':None,'git_directory':str(source/'.git')}
    return hashes,modes,base,authority,binding


def mac_binding(base,binding):
    if binding['candidate_head'] is None:
        require(binding['base_head']==base,'Mac worktree HEAD differs')
    else:
        require(binding['candidate_head']==base,'Mac candidate HEAD differs')
    return dict(binding,base_head=base)


def mac(source,out,bundle,context=None):
    hashes,modes,base,authority,binding=bind_source(source,context is not None)
    code=CodeAuthority(ROOT,hashes,modes)
    record=measure(source,out);anchor=checked_json(record)
    origin=create_origin(ROOT,source,anchor['source_snapshot'],context,io=IdentityIO())
    save_json(out/'code-origin.json',origin)
    _,_,result=package('mac',out,source,bundle,context,record,None,artifact(out/'code-origin.json'),mac_binding(base,binding),io=IdentityIO())
    require(snapshot(source)==hashes and source_modes(source,hashes)==modes and head(source)==base,'Mac source changed during packaging');authority.verify();code.verify()
    require(create_origin(ROOT,source,anchor['source_snapshot'],context,io=IdentityIO())==origin,'Mac executing T changed during packaging')
    return record,result


def native(client,context,source,out,bundle,args):
    tag=str(context['run_id'])+'-'+str(context['run_attempt'])
    require(out==source/'tmp/coverage-required/native'/tag,'native output is not exact current cohort')
    sha=source_sha(source)
    binding=metadata(client,context,'mac-workspace-all-features',args.mac_artifact_id,args.mac_artifact_digest,args.mac_manifest_sha256,sha)
    restored=fetch_data(client,binding,source/'tmp/coverage-required/received'/('mac-'+tag),source)
    mac_packet=packet(restored,'mac')
    coherent(mac_packet['context'],dict(context,run_attempt=binding['context']['run_attempt']))
    io,_,_,_=install_mac({'mac':restored},mac_packet,source,source.parent/'tmp/coverage-required/installed'/tag)
    staging=source/'tmp/coverage-required/native-control'/tag
    logical,producer,origin,bound=run_native(source,ROOT,mac_packet['anchor'],io,tag,staging,context,True)
    _,_,result=package('native',logical,mac_packet['workspace'],bundle,context,mac_packet['anchor'],producer,origin,bound,io=io)
    unchanged(client,context,'mac-workspace-all-features',binding)
    return result


def aggregate(client,context,source,out,needs_path):
    needs=needs_file(needs_path);sha=source_sha(source)
    bindings={};restored={}
    with fresh_directory(source.parent,out):pass
    for phase,role in [('mac','mac-workspace-all-features'),('native','native')]:
        values=needs[role]['outputs']
        require(values['source_sha256']==sha and values['source_head']==context['source_head'],'predecessor outputs differ from actual source')
        binding=metadata(client,context,role,values['artifact_id'],values['artifact_digest'],values['manifest_sha256'],sha,all_prerequisites=True)
        bindings[role]=binding;restored[phase]=fetch_data(client,binding,out/phase,source.parent)
    from chain_aggregate import aggregate as collect_cohort
    attempts={role:binding['context']['run_attempt'] for role,binding in bindings.items()}
    packaged,status,summary=collect_cohort(restored,context,source,ROOT,out,attempts=attempts)
    for role,binding in bindings.items():unchanged(client,context,role,binding)
    needs_file(needs_path)
    require(runtime(client,source,ROOT,'coverage')==context,'CI context changed during aggregate')
    return packaged,status


def local(source,require_clean=False):
    require(os.environ.get('GITHUB_ACTIONS')!='true','CI cannot fall back to local measurement')
    hashes,modes,base,authority,binding=bind_source(source,require_clean)
    tag=str(time.time_ns())+'-'+str(os.getpid());workspace=source/'tmp/coverage-required'
    anchor,_=mac(source,workspace/'mac'/tag,None)
    io=IdentityIO();native_out,producer,origin,bound=run_native(source,ROOT,anchor,io,tag,workspace/'native-control'/tag,None,require_clean)
    plan_path=workspace/'common-plans'/tag/'plan.json'
    with fresh_directory(source,plan_path.parent) as directory:
        plan,record=prepare_plan(anchor,producer,plan_path,directory=directory,io=io)
    result,status=gate(plan,record,source,ROOT,workspace/'common'/tag,require_clean=require_clean,io=io)
    require(snapshot(source)==hashes and source_modes(source,hashes)==modes and head(source)==base,'local source changed during fresh chain')
    authority.verify()
    if require_clean:require(authority.bind(hashes,modes)==binding,'pre-push exact committed source changed')
    return result,status


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='mode',required=True)
    for mode in ('mac','native','aggregate','local','consume'):
        item=sub.add_parser(mode);item.add_argument('--source',required=mode!='local',default=str(Path.cwd()))
        if mode in {'mac','native','aggregate'}:item.add_argument('--output',required=True)
        if mode in {'mac','native'}:item.add_argument('--bundle-output',required=True)
        if mode=='native':
            for name in ('mac-artifact-id','mac-artifact-digest','mac-manifest-sha256'):item.add_argument('--'+name,required=True)
        if mode=='aggregate':item.add_argument('--needs-json-file',required=True)
        if mode=='local':item.add_argument('--require-clean-head',action='store_true')
        if mode=='consume':item.add_argument('--mode',dest='consumer_mode',choices=('release','preflight'),required=True)
    args=parser.parse_args(argv);threshold();source=safe_components(canonical_path(args.source))
    require(source.is_dir(),'source checkout missing')
    if args.mode=='local':result,status=local(source,args.require_clean_head)
    elif args.mode=='consume':
        from chain_consume import consume
        tag=str(time.time_ns())+'-'+str(os.getpid());out=source/'tmp/coverage-required/consume'/tag
        with fresh_directory(source,out):pass
        result=consume(ChainClient(os.environ.get('GH_TOKEN')),source,ROOT,args.consumer_mode,out);status=0
        save_json(out/'consumer-result.json',result)
    else:
        if args.mode=='aggregate':needs_file(args.needs_json_file)
        role={'mac':'mac-workspace-all-features','native':'native','aggregate':'coverage'}[args.mode]
        client=ChainClient(os.environ.get('GH_TOKEN'));context=runtime(client,source,ROOT,role)
        tag=str(context['run_id'])+'-'+str(context['run_attempt']);out=canonical_path(args.output)
        if args.mode=='mac':
            require(out==source/'tmp/coverage-required/mac'/tag,'Mac output is not current exact cohort')
            _,result=mac(source,out,canonical_path(args.bundle_output),context);status=0
        elif args.mode=='native':result=native(client,context,source,out,canonical_path(args.bundle_output),args);status=0
        else:result,status=aggregate(client,context,source,out,args.needs_json_file)
        require(runtime(client,source,ROOT,role)==context,'CI context changed before producer exit')
        output_values(result)
    print(json.dumps(result,ensure_ascii=False,sort_keys=True));return status


if __name__=='__main__':
    try:sys.exit(main())
    except (InvalidEvidence,OSError,ValueError,KeyError,TypeError,StopIteration) as error:
        print(str(error),file=sys.stderr);sys.exit(2)
