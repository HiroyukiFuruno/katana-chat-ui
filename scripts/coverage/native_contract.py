"""Recompute exact four-role native claims from SHA-linked primary files."""
import json
import hashlib
import math
from pathlib import Path
import re
import shlex
from artifacts import check_artifact,checked_json,require
from io_paths import io_operation
from native_roles import ROLE_NAMES,ROLE_SPECS,FOCUS_CASES,FOCUS_BINARY,spec,role_sources,focus_paths,select_artifact,validate_metadata,validate_build_roles,metadata_argv
from native_process_contract import (image_id, interval, normal, docker_run, validate_image_receipt, profiles)
from native_input_contract import (validate_focus_bindings, focus_case, input_geometry, clipboard_case, storybook_cases)



def validate_fetch_scope(snapshot,origin=None):
    from common import LOCKS
    from native_stages import FETCH_MANIFESTS,FETCH_SCRIPT,fetch_script
    require({name for name in snapshot if name.endswith('Cargo.lock')}==LOCKS
        and set(FETCH_MANIFESTS)|{FETCH_SCRIPT}<=set(snapshot),'native all-seven fetch graph source missing')
    expected=hashlib.sha256(fetch_script().encode()).hexdigest()
    actual=snapshot.get(FETCH_SCRIPT) if origin is None else origin['scripts'].get(FETCH_SCRIPT,{}).get('sha256')
    require(snapshot[FETCH_SCRIPT]==expected and actual==expected,'native all-target locked fetch script differs')
























@io_operation
def validate_four_role_contract(producer,plan,evidence,records,builds,*,io=None):
    contract=evidence['role_contract'];root=Path(producer['evidence'][0]['path']).parent
    require(set(contract)=={'schema','roles','source_snapshot','compiler','canonical_workspace','canonical_cargo','image_id'}
        and contract['schema']=='native-four-role-v1' and contract['roles']==list(ROLE_NAMES)
        and contract['source_snapshot']==plan['source_snapshot'] and contract['compiler']==plan['compiler']
        and contract['canonical_workspace']==plan['workspace'],'native four-role contract differs')
    image=image_id(contract['image_id']);snapshot=checked_json(plan['source_snapshot'],io=io)
    execution=checked_json(records['execution-paths.json'],io=io)
    origin=checked_json(records['code-origin.json'],io=io) if execution['schema']=='native-execution-paths-v2' else None
    validate_fetch_scope(snapshot,origin)
    require(all(row[3] in snapshot and row[4] in snapshot for row in ROLE_SPECS),'native role source/manifest outside pinned source')
    require(all(name in snapshot for role in ROLE_NAMES for name in role_sources(role)),'native source helper omitted')
    validate_build_roles(builds)
    validate_focus_bindings(plan,records,builds,image,io=io)
    require(len(producer['objects'])==4 and len({r['sha256'] for r in producer['objects']})==4,'four distinct native objects required')
    receipt=checked_json(records['image-build-receipt.json'],io=io)
    require(receipt['schema']=='native-ci-image-v1' and receipt['image_id']==image
        and receipt['versioned_base']=='rust:1.100.1-bookworm'
        and re.fullmatch(r'(?:docker.io/library/)?rust@sha256:[0-9a-f]{64}',receipt['base_repo_digest'])
        and receipt['dockerfile_sha256']==snapshot['scripts/coverage/native/Dockerfile']
        and receipt['source_snapshot']==plan['source_snapshot'],'native CI image provenance differs')
    require(receipt['build_exit']==0 and type(receipt['build_exit']) is int and receipt['inspect_id']==image,'native CI image build/inspect failed')
    validate_image_receipt(receipt,image)
    require(check_artifact(records['cargo-llvm-cov-version.txt'],io=io).read_text().strip()=='cargo-llvm-cov 0.9.4','native cargo-llvm-cov version differs')
    environment=checked_json(records['build-environment.json'],io=io)
    flags=shlex.split(environment['RUSTFLAGS'])
    require(flags==['--remap-path-prefix=/workspace='+plan['workspace'],
        '--remap-path-prefix=/cov-cargo='+contract['canonical_cargo']]
        and environment['CARGO_ENCODED_RUSTFLAGS'] is None
        and environment['CARGO_TARGET_DIR']=='/cov-target' and environment['CARGO_INCREMENTAL']=='0'
        and environment['CARGO_BUILD_JOBS']=='2' and environment['RUSTC_WRAPPER']=='/usr/local/bin/cargo-llvm-cov','native build environment differs')
    require(environment['__CARGO_LLVM_COV_RUSTC_WRAPPER_RUSTFLAGS']=='-C\x1finstrument-coverage\x1f--cfg=coverage'
        and environment['LLVM_PROFILE_FILE']=='/artifacts/build-profiles/build-%p-%m.profraw','native compiler instrumentation flags differ')
    require({'katana_chat_ui','katana_chat_ui_floem','ui_document_extent_contracts'}<=set(environment['__CARGO_LLVM_COV_RUSTC_WRAPPER_CRATE_NAMES'].split(',')), 'coverage wrapper omitted commercial/document roles')
    capture=checked_json(plan['baseline']['capture'],io=io)
    if 'run' in capture:
        mac=checked_json(capture['run'],io=io)
        if 'canonical_cargo' in mac:require(mac['canonical_cargo']==contract['canonical_cargo'],'Mac/native cargo source identity differs')
    claimed=[]
    for build in builds:
        row=spec(build['role']);role=row['name']
        require(build['source_sha256']==snapshot[row['source']] and build['manifest_sha256']==snapshot[row['manifest']], 'native built source/manifest SHA differs')
        require(build['source_files']=={name:snapshot[name] for name in role_sources(role)},'native helper/source map differs')
        log=check_artifact(records[role+'-build.jsonl'],io=io)
        selected=select_artifact([json.loads(line) for line in log.read_text().splitlines()],role)
        require(selected==build['cargo_artifact'] and build['cargo_jsonl_sha256']==records[role+'-build.jsonl']['sha256'],'native Cargo artifact/log binding differs')
        require(build['metadata_argv']==metadata_argv(role) and build['metadata_sha256']==records[role+'-metadata.json']['sha256'],'native metadata command/binding differs')
        validate_metadata(checked_json(records[role+'-metadata.json'],io=io),role)
        probe=checked_json(records[row['probe']+'-probe-result.json'],io=io)
        require(probe['role']==role and probe['kind']==row['probe'] and probe['runtime_image_id']==image,'native probe role/image differs')
        modern=checked_json(records['execution-paths.json'],io=io)['schema']=='native-execution-paths-v2'
        if row['probe']=='storybook' and modern:
            raw=storybook_cases(probe,build,root,image,io=io)
        elif row['probe']=='focus':
            require([c['case'] for c in probe['cases']]==list(FOCUS_CASES),'both focus cases required exactly')
            if modern:
                for case in probe['cases']:clipboard_case(case)
            raw=[pair for case in probe['cases'] for pair in focus_case(case,build,root,image,io=io)]
            require(sorted(raw)==sorted((p['path'],p['sha256']) for p in probe['profiles']),'focus aggregate lost/extra raw')
        else:
            raw=profiles(probe,row['probe'],root,io=io)
            expected=[build['binary']]+(['--smoke'] if row['probe']=='storybook' else (['--nocapture','--test-threads=1'] if row['probe']=='document-extent' else ['--kcu-surface','/artifacts/floem-surface.json','--kcu-viewport','1280','900']))
            require(probe['argv']==expected,'native probe argv differs')
            if row['probe']=='document-extent':
                text=check_artifact(records['document-extent-app.log'],io=io).read_text()
                require(re.search(r'^test result: ok\. 5 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out;',text,re.MULTILINE),'document extent tests incomplete')
        claimed+=raw
    require(len(set(claimed))==len(claimed),'native raw aliases between roles/cases')
    from native_stages import execution_paths,stage_argv
    paths=checked_json(records['execution-paths.json'],io=io)
    require(paths==execution_paths(paths['workspace'],paths['output'],paths['cohort'],paths.get('code_root')),'native execution path descriptor differs')
    if paths['schema']=='native-execution-paths-v2':
        source=checked_json(records['execution-source.json'],io=io)
        require(set(source)=={'schema','subject_root','source_snapshot','base_head','candidate_head','binding'}
            and source['schema']=='coverage-execution-source-v1' and source['subject_root']==paths['workspace']
            and source['source_snapshot']==plan['source_snapshot'],'native actual S execution binding differs')
        before=checked_json(records['source-before.json'],io=io)
        require(source['base_head']==before['git_head'] and source['binding']['git_directory']==paths['workspace']+'/.git',
            'native S Git directory/head differs')
        require(paths['output']==paths['workspace']+'/tmp/coverage-required/native/'+paths['cohort'],'native S output/cohort differs')
        from cohort_origin import origin_shape
        origin=checked_json(records['code-origin.json'],io=io)
        captured=checked_json(plan['baseline']['capture'],io=io);mac=checked_json(captured['run'],io=io)
        origin_shape(origin,snapshot,checked_json(mac['source_modes'],io=io),plan['source_snapshot'])
        require(origin['code_root']==paths['code_root'],'native actual T code root differs')
        require('kcu_storybook' in environment['__CARGO_LLVM_COV_RUSTC_WRAPPER_CRATE_NAMES'].split(','),'storybook omitted from instrumentation')
    elif 'bootstrap-receipt.json' in records:
        bootstrap=checked_json(records['bootstrap-receipt.json'],io=io)
        checkout=str(Path(bootstrap['candidate']['git_directory']).parent)
        require(paths['workspace']==checkout and paths['output']==checkout+'/tmp/coverage-required/native/'+paths['cohort'],
            'native physical execution differs from bootstrap Git authority')
    else:
        require(paths['workspace']==plan['workspace'] and paths['output']==str(root),'local native physical execution identity differs')
    copied=checked_json(records['snapshot-receipt.json'],io=io)
    binary=next(build['binary_sha256'] for build in builds if build['role']=='native_focus_contract')
    require(set(copied)=={'schema','source_path','snapshot_path','source_inode','snapshot_inode','binary_sha256','size','mode'}
        and copied['schema']=='native-independent-snapshot-v1' and copied['source_path']==paths['output']+'/focus-binary/native_focus_contract'
        and copied['snapshot_path']==paths['snapshot']+'/native_focus_contract' and copied['binary_sha256']==binary
        and copied['mode']=='100755' and type(copied['size']) is int and copied['size']>0,'snapshot primary paths/bytes differ')
    executed=next(record for record in producer['objects'] if record['sha256']==binary)
    require(check_artifact(executed,io=io).stat().st_size==copied['size'],'snapshot/preserved executed object size differs')
    for key in ('source_inode','snapshot_inode'):
        require(isinstance(copied[key],list) and len(copied[key])==2 and all(type(v) is int and v>=0 for v in copied[key]),'snapshot inode metadata missing')
    require(copied['source_inode']!=copied['snapshot_inode']
        and not Path(paths['snapshot']).is_relative_to(paths['output'])
        and not Path(paths['output']).is_relative_to(paths['snapshot']),'snapshot aliases writable artifacts')
    for stage in ('init','fetch','build','probe','focus','export'):
        command=checked_json(records['volume-init.log.result.json' if stage=='init' else 'container-'+stage+'.log.result.json'],io=io)
        require(type(command['exit']) is int and command['exit']==0,'native stage failed')
        expected=stage_argv(stage,paths,image,plan['workspace'],contract['canonical_cargo'],
            seal=records['focus-execution-manifest.json']['sha256'],source_sha=plan['source_snapshot']['sha256'])
        require(command['argv']==expected,'exact native '+stage+' Docker recipe differs')
    return contract
