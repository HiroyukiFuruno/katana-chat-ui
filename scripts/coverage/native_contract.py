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


def validate_fetch_scope(snapshot,origin=None):
    from common import LOCKS
    from native_stages import FETCH_MANIFESTS,FETCH_SCRIPT,fetch_script
    require({name for name in snapshot if name.endswith('Cargo.lock')}==LOCKS
        and set(FETCH_MANIFESTS)|{FETCH_SCRIPT}<=set(snapshot),'native all-seven fetch graph source missing')
    expected=hashlib.sha256(fetch_script().encode()).hexdigest()
    actual=snapshot.get(FETCH_SCRIPT) if origin is None else origin['scripts'].get(FETCH_SCRIPT,{}).get('sha256')
    require(snapshot[FETCH_SCRIPT]==expected and actual==expected,'native all-target locked fetch script differs')


def image_id(value):
    require(isinstance(value,str) and re.fullmatch(r'sha256:[0-9a-f]{64}',value),'immutable native image ID required')
    return value


def interval(record):
    pair=[record['started_at'],record['finished_at']]
    require(all(type(v) in (int,float) and math.isfinite(v) for v in pair) and 0<pair[0]<=pair[1],'native interval differs')
    return pair


def normal(record):
    require(type(record['exit']) is int and record['exit']==0 and record['normal_close'] is True
        and type(record['pid']) is int and record['pid']>0 and 'cleanup_signal' not in record,'native normal flush missing')
    return interval(record)


def docker_run(argv,image):
    require(argv[:2]==['docker','run'],'native stage is not Docker run')
    switches={'--rm','--read-only','--init'}
    valued={'--pull','--network','--cpus','--user','--mount','--tmpfs','--env','--entrypoint','--name'}
    index=2
    while index<len(argv) and argv[index].startswith('--'):
        option=argv[index]
        require(option in switches|valued,'unexpected native Docker option')
        index+=1 if option in switches else 2
    require(index<len(argv) and argv[index]==image and argv.count(image)==1,'native stage used a tag/different image')
    return argv[index+1:]


def validate_image_receipt(receipt,image):
    commands=receipt['commands'];require(len(commands)==4,'native image primary commands incomplete')
    require(all(type(c['exit']) is int and c['exit']==0 for c in commands),'native image primary command failed')
    require(commands[0]['argv']==['docker','pull','--platform','linux/arm64','rust:1.97.1-bookworm']
        and commands[1]['argv']==['docker','image','inspect','rust:1.97.1-bookworm']
        and commands[3]['argv']==['docker','image','inspect',image],'native image primary argv differs')
    base=json.loads(commands[1]['stdout_text']);actual=json.loads(commands[3]['stdout_text'])
    require(not commands[1]['stderr_text'] and not commands[3]['stderr_text'] and len(base)==len(actual)==1,'native image inspect incomplete')
    require(base[0]['Id']==receipt['base_image_id'] and receipt['base_repo_digest'] in base[0]['RepoDigests']
        and receipt['versioned_base'] in base[0]['RepoTags'],'native base primary metadata differs')
    require(all(row['Os']=='linux' and row['Architecture']=='arm64' for row in (base[0],actual[0]))
        and actual[0]['Id']==image==receipt['iidfile_text'].strip(),'native image primary ID/architecture differs')
    argv=commands[2]['argv'];require('--iidfile' in argv,'native image iidfile absent')
    expected=['docker','build','--platform','linux/arm64','--cpu-period','100000','--cpu-quota','200000',
        '--file','scripts/coverage/native/Dockerfile','--build-arg','NATIVE_BASE_IMAGE='+receipt['base_repo_digest'],
        '--iidfile',argv[argv.index('--iidfile')+1],'scripts/coverage/native']
    require(argv==expected,'native image build argv/immutable base differs')


@io_operation
def validate_focus_bindings(plan,records,builds,image,*,io=None):
    manifest=checked_json(records['focus-execution-manifest.json'],io=io)
    snapshot=checked_json(plan['source_snapshot'],io=io)
    paths_record=checked_json(records['execution-paths.json'],io=io)
    modern=paths_record['schema']=='native-execution-paths-v2'
    fields={'schema','source_snapshot','source_count','image_id','files'}|({'code_origin'} if modern else set())
    require(set(manifest)==fields
        and manifest['schema']==('floem-focus-native-execution-v3' if modern else 'floem-focus-native-execution-v2') and manifest['image_id']==image
        and manifest['source_snapshot']=={'container_path':'/artifacts/focus-source.json','sha256':plan['source_snapshot']['sha256']}
        and type(manifest['source_count']) is int and manifest['source_count']==len(snapshot),'focus source/image manifest differs')
    require(records['focus-source.json']['sha256']==plan['source_snapshot']['sha256']
        and checked_json(records['focus-source.json'],io=io)==snapshot,'focus source exact bytes differ')
    paths=focus_paths('/tools' if modern else '/workspace');require(set(manifest['files'])==set(paths),'exact twelve focus roles required')
    for role,path in paths.items():
        record=manifest['files'][role];require(set(record)=={'container_path','sha256'} and record['container_path']==path,'focus role actual-use path differs')
        if path.startswith('/tools/'):
            origin=checked_json(records['code-origin.json'],io=io);expected=origin['scripts'][path[len('/tools/'):]]['sha256']
        elif path.startswith('/workspace/'):expected=snapshot[path[len('/workspace/'):]]
        elif role=='binary':expected=next(b['binary_sha256'] for b in builds if b['role']=='native_focus_contract')
        else:expected=records[Path(path).name]['sha256']
        require(record['sha256']==expected,'focus role SHA/source binding differs')
    if modern:require(manifest['code_origin']=={'container_path':'/artifacts/code-origin.json','sha256':records['code-origin.json']['sha256']},'focus T code-origin binding differs')
    sealed={'verified':True,'external_manifest_sha256':records['focus-execution-manifest.json']['sha256'],
        'source_count':len(snapshot),'locks':7}
    require(checked_json(records['seal-before.json'],io=io)==sealed and checked_json(records['seal-after.json'],io=io)==sealed,'focus before/after seal differs')
    exits=checked_json(records['seal-exits.json'],io=io)
    require(set(exits)=={'before_exit','entry_exit','after_exit'} and all(type(v) is int and v==0 for v in exits.values()),'focus execution/seals failed')
    require(not check_artifact(records['focus-abi.stderr'],io=io).read_bytes(),'focus ABI diagnostics')
    abi=check_artifact(records['focus-abi.stdout'],io=io).read_text()
    require(abi.strip() and 'not found' not in abi,'focus ABI unresolved')


@io_operation
def profiles(record,kind,root,*,io=None):
    low,high=normal(record);result=[]
    require(record['LLVM_PROFILE_FILE']=='/artifacts/native-profiles/'+kind+'-%p-%m.profraw','native profile environment differs')
    require(record['profiles'],'native raw missing')
    for profile in record['profiles']:
        name=Path(profile['path']).name
        require(profile['path']=='/artifacts/native-profiles/'+name and re.fullmatch(re.escape(kind)+'-'+str(record['pid'])+r'-[0-9]+(?:_[0-9]+)?\.profraw',name),'native raw PID/path differs')
        physical=check_artifact({'path':str(root/'native-profiles'/name),'sha256':profile['sha256']},io=io)
        require(type(profile['size']) is int and profile['size']==physical.stat().st_size>0,'native raw size differs')
        require(type(profile['mtime_ns']) is int and low*1e9<=profile['mtime_ns']<=high*1e9,'native raw freshness differs')
        result.append((profile['path'],profile['sha256']))
    require(len(set(result))==len(result),'duplicate case raw')
    return result


@io_operation
def focus_case(case,build,root,image,*,io=None):
    require(case['case'] in FOCUS_CASES and case['status']=='passed'
        and case['marked_clear'] is True and case['draft_preserved'] is True
        and type(case['submit_count']) is int and case['submit_count']==0,'focus SDK contract failed')
    cleanup=case['app_cleanup']
    require(cleanup['natural_exit'] is True and type(cleanup['returncode']) is int and cleanup['returncode']==0
        and not cleanup.get('forced_cleanup') and cleanup['signal_attempted'] is False,'focus process did not naturally finish')
    require(case['argv']==[FOCUS_BINARY] and case['binary_sha256']==build['binary_sha256']
        and case['runtime_image_id']==image,'focus executed binary/image differs')
    return profiles(case,'focus-'+case['case'],root,io=io)


def clipboard_case(case):
    value=case['clipboard_noowner'];before=value['before'];after=value['after'];frame=value['after_frame']
    require(value['selection']=='CLIPBOARD' and value['key']=='ctrl+v' and value['error_branch_measured'] is False
        and value['draft_before']==value['draft_after']==value['actions_before']==value['actions_after']==[],
        'empty private clipboard changed draft/action or claimed measured branch without LLVM')
    for row in (before,after):
        require(row['selection']=='CLIPBOARD' and type(row['owner']) is int and row['owner']==0
            and set(row)=={'selection','owner','display','observed_at'}
            and isinstance(row['display'],str) and re.fullmatch(':[0-9]+',row['display']),'private no-owner query differs')
    ack=value['pointer_ack'];point=value['pointer_window_point'];origin=value['pointer_view_origin']
    chat=next(row['value'] for row in reversed(case['real_view_bounds']) if row['value']['name']=='chat')
    require(point=={'x':int(case['input_point']['x'])+1,'y':int(case['input_point']['y'])}
        and origin=={'x':chat['layout_x0'],'y':chat['layout_y0']},'pointer command/view origin differs from actual input geometry')
    require(set(ack)=={'kind','at','value'} and ack['kind']=='sdk-pointer-move'
        and all(isinstance(row,dict) and set(row)=={'x','y'} and all(type(v) in (int,float) and math.isfinite(v) for v in row.values()) for row in (point,origin,ack['value']))
        and ack['value']=={'x':point['x']-origin['x'],'y':point['y']-origin['y']},'actual intended view-local pointer acknowledgement differs')
    require(before['display']==after['display'] and type(value['before_seq']) is int and value['before_seq']>=0
        and type(value['pointer_before_seq']) is int and value['pointer_before_seq']>=value['before_seq']
        and type(frame['seq']) is int and frame['seq']>value['pointer_before_seq'] and frame['marked'] is False
        and frame['source']=='floem-kuc-runtime-frame' and value['quit_observations']==[]
        and value['latest_frame']==frame,
        'fresh actual input frame after pointer missing or app already quit')
    times=[before['observed_at'],value['input_fence'],value['key_finished_at'],value['pointer_started_at'],ack['at'],frame['observed_at'],after['observed_at']]
    require(all(type(v) in (int,float) and math.isfinite(v) for v in times)
        and times==sorted(times) and case['started_at']<=times[0]<=times[-1]<=case['finished_at']
        and type(value['pointer_finished_at']) in (int,float) and math.isfinite(value['pointer_finished_at'])
        and value['pointer_started_at']<=value['pointer_finished_at']<=after['observed_at'],
        'private paste/pointer/paint interval differs')


@io_operation
def storybook_cases(probe,build,root,image,*,io=None):
    require([case['case'] for case in probe['cases']]==['smoke','interactive'],'both Storybook smoke and interactive cases required')
    require(len({case['pid'] for case in probe['cases']})==2,'Storybook case PID reused')
    collected=[]
    for case in probe['cases']:
        expected=[build['binary']]+(['--smoke'] if case['case']=='smoke' else [])
        require(case['argv']==expected and case['binary_sha256']==build['binary_sha256'] and case['runtime_image_id']==image,
            'Storybook actual case binary/argv/image differs')
        collected+=profiles(case,'storybook-'+case['case'],root,io=io)
        if case['case']=='interactive':
            require(case['finished_at']-case['started_at']<=30,'Storybook interactive exceeded original30s')
            life=case['lifecycle'];close=life['close'];rows=life['paint_observations']
            require(life['timeout_seconds']==30 and life['normal_close'] is True and type(life['exit']) is int and life['exit']==0
                and close['protocol']=='WM_DELETE_WINDOW' and close['delivered'] is True and close['pid']==case['pid'],
                'Storybook did not close naturally via public WM protocol')
            require(len(rows)>=2 and rows[-1]['signature']==rows[-2]['signature'],'Storybook stable actual paint missing')
            for index,row in enumerate(rows):
                require(row['width']==1280 and row['height']==900 and row['colors']>1
                    and row['path']=='/artifacts/storybook-interactive-frames/'+str(index).zfill(4)+'.png','Storybook paint geometry/path differs')
                check_artifact({'path':str(root/'storybook-interactive-frames'/Path(row['path']).name),'sha256':row['sha256']},io=io)
    require(sorted(collected)==sorted((row['path'],row['sha256']) for row in probe['profiles']),'Storybook aggregate lost/extra raw')
    return collected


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
        and receipt['versioned_base']=='rust:1.97.1-bookworm'
        and re.fullmatch(r'(?:docker.io/library/)?rust@sha256:[0-9a-f]{64}',receipt['base_repo_digest'])
        and receipt['dockerfile_sha256']==snapshot['scripts/coverage/native/Dockerfile']
        and receipt['source_snapshot']==plan['source_snapshot'],'native CI image provenance differs')
    require(receipt['build_exit']==0 and type(receipt['build_exit']) is int and receipt['inspect_id']==image,'native CI image build/inspect failed')
    validate_image_receipt(receipt,image)
    require(check_artifact(records['cargo-llvm-cov-version.txt'],io=io).read_text().strip()=='cargo-llvm-cov 0.9.1','native cargo-llvm-cov version differs')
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
