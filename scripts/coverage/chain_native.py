"""Install verified Mac data next to actual Git S, then execute isolated four roles."""
import json
from pathlib import Path
import subprocess
import sys
from common import require,artifact,checked_json,save_json,snapshot,source_modes,head,sha256
from io_paths import IdentityIO,canonical_path,load_io
from restore_review import merged_files
from prefix_materialize import assigned,_tree
from directory_io import fresh_directory,existing_directory
from execution_authority import GitAuthority,CodeAuthority
from cohort_origin import create_origin
from native_image import build_image


def install_mac(restored,packet,source,staging):
    source=canonical_path(source);staging=canonical_path(staging)
    require(not staging.is_relative_to(source) and not source.is_relative_to(staging),'external tool staging overlaps actual Git S')
    workspace=Path(packet['workspace']);files=merged_files(restored,source)
    groups=assigned(files,packet['canonical_roots']);hashes={}
    source_row=files[packet['source_snapshot']['path']]
    hashes=json.loads(Path(source_row['physical']).read_bytes())
    modes=json.loads(Path(files[packet['source_modes']['path']]['physical']).read_bytes())
    require(snapshot(source)==hashes and source_modes(source,hashes)==modes,'actual native Git S differs from Mac data')
    bindings={str(workspace):str(source)}
    with fresh_directory(source.parent,staging) as directory:
        with directory.child('external') as external:
            for index,(root,records) in enumerate(sorted(groups.items())):
                if root==str(workspace):continue
                with external.child(str(index)) as child:_tree(child,records);bindings[root]=str(child.path)
        directory.write_json('bindings.json',{'schema':'coverage-canonical-io-v1','canonical_roots':packet['canonical_roots'],'bindings':bindings})
    # Sのsourceは検査のみ。受信データ作成は各captureの新しいtmp prefixだけ。
    records=groups[str(workspace)];temporary={}
    for name,row in records.items():
        if name in hashes:
            require(row['sha256']==hashes[name] and row['mode']==modes[name],'source transfer bytes/modes differ')
        else:
            require(name.startswith('tmp/coverage-required/mac/'),'unexpected writable Mac artifact prefix')
            temporary[name]=row
    tags={Path(name).parts[3] for name in temporary};require(len(tags)==1,'Mac artifact cohort ambiguous')
    tag=next(iter(tags))
    require(tag==str(packet['context']['run_id'])+'-'+str(packet['context']['run_attempt']),'Mac data prefix is from another attempt')
    prefix='tmp/coverage-required/mac/'+tag+'/'
    with fresh_directory(source,source/prefix[:-1]) as directory:_tree(directory,{name[len(prefix):]:row for name,row in temporary.items()})
    path=staging/'bindings.json';io=load_io(path,sha256(path))
    for name,row in files.items():require(artifact(name,io=io)['sha256']==row['sha256'],'installed canonical data differs')
    return io,artifact(path),hashes,modes


def run_native(source,code_root,anchor_record,io,tag,staging,context=None,require_clean=False):
    source=Path(source);code_root=Path(code_root);anchor=checked_json(anchor_record,io=io)
    canonical=Path(anchor['workspace']);hashes=checked_json(anchor['source_snapshot'],io=io)
    from reviewed_anchor import load_anchor
    from source_scope import workspace_sources
    from common import MEMBERS,LOCKS,FIXTURE
    from measurement_v2 import complete_mac
    load_anchor(anchor_record,anchor_record['sha256'],io=io)
    scope=workspace_sources(anchor,hashes,anchor['workspace_manifests'],io=io)
    require(set(scope['members'])=={str(canonical/member) for member in MEMBERS}
        and {name for name in hashes if name.endswith('Cargo.lock')}==LOCKS and FIXTURE in hashes,'native bootstrap original source scope differs')
    complete_mac(anchor,io=io)
    require(snapshot(source)==hashes,'native actual source differs before execution')
    modes=source_modes(source,hashes);base=head(source);authority=GitAuthority(source,base)
    mac_run=checked_json(checked_json(anchor['baseline']['capture'],io=io)['run'],io=io)
    require(base==mac_run['base_head'],'native source HEAD differs from completed Mac measurement')
    binding=authority.bind(hashes,modes) if require_clean or context else {'context':'worktree-quality','base_head':base,'candidate_head':None,'git_directory':str(source/'.git')}
    clean_binding=dict(binding)
    binding=dict(binding,base_head=base,source_modes=artifact(io.canonical(source/'tmp/coverage-required/mac'/tag/'source-modes.json'),io=io))
    code=CodeAuthority(code_root,hashes,modes)
    origin=create_origin(code_root,canonical,anchor['source_snapshot'],context,io=io)
    with fresh_directory(source,staging) as directory:
        directory.write_json('code-origin.json',origin)
        execution={'schema':'coverage-execution-source-v1','subject_root':str(source),'source_snapshot':anchor['source_snapshot'],
            'base_head':base,'candidate_head':base if require_clean or context else None,'binding':binding}
        directory.write_json('execution-source.json',execution)
    image,receipt=build_image(code_root,staging,anchor['source_snapshot'])
    out=canonical/'tmp/coverage-required/native'/tag
    def record(path):return artifact(io.canonical(path),io=io)
    origin_record=record(staging/'code-origin.json');execution_record=record(staging/'execution-source.json');image_record=record(receipt)
    run=checked_json(checked_json(anchor['baseline']['capture'],io=io)['run'],io=io)
    argv=[sys.executable,'-I','-S','-B',str(code_root/'scripts/coverage/native/run.py'),str(out),
        '--workspace',str(source),'--source-snapshot',anchor['source_snapshot']['path'],'--source-snapshot-sha256',anchor['source_snapshot']['sha256'],
        '--reviewed-anchor',anchor_record['path'],'--reviewed-anchor-sha256',anchor_record['sha256'],
        '--canonical-cargo',run['canonical_cargo'],'--cohort-id',tag,'--image-id',image,
        '--image-receipt',image_record['path'],'--image-receipt-sha256',image_record['sha256'],
        '--code-origin',origin_record['path'],'--code-origin-sha256',origin_record['sha256'],
        '--execution-source',execution_record['path'],'--execution-source-sha256',execution_record['sha256']]
    if hasattr(io,'external_pin') and io.external_pin:
        path,pin=io.external_pin;argv+=['--io-bindings',str(path),'--io-bindings-sha256',pin]
    result=subprocess.run(argv,cwd=source,check=False)
    require(type(result.returncode) is int and result.returncode==0,'native four-role measurement failed')
    require(snapshot(source)==hashes and source_modes(source,hashes)==modes and head(source)==base,'native source changed')
    authority.verify();code.verify()
    require(create_origin(code_root,canonical,anchor['source_snapshot'],context,io=io)==origin,'native executing T changed during measurement')
    if require_clean or context:require(authority.bind(hashes,modes)==clean_binding,'native clean source changed')
    return out,artifact(out/'producer.json',io=io),artifact(out/'code-origin.json',io=io),binding
