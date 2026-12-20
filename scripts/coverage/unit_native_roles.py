"""UNIT-only Cargo/SDK/image/profile evidence; never real build or coverage."""
import json
import hashlib
from pathlib import Path
import time
from artifacts import artifact
from native_roles import ROLE_NAMES,ROLE_SPECS,FOCUS_CASES,FOCUS_BINARY,spec,role_sources,focus_paths,build_argv,metadata_argv
from plan import COMPILER
from common import LOCKS,FIXTURE

IMAGE='sha256:'+'2'*64
BASE='sha256:'+'1'*64
DIGEST='rust@sha256:'+'3'*64


def unit_docker_image(argv,**kwargs):
    """Fake only the Docker transport, preserving production image builder IO."""
    import subprocess
    value=''
    if argv[:3]==['docker','image','inspect']:
        row={'Id':BASE if argv[3]=='rust:1.100.1-bookworm' else IMAGE,'Os':'linux','Architecture':'arm64'}
        if argv[3]=='rust:1.100.1-bookworm':row.update(RepoTags=['rust:1.100.1-bookworm'],RepoDigests=[DIGEST])
        else:assert argv[3]==IMAGE
        value=json.dumps([row])
    elif argv[:2]==['docker','build']:
        Path(argv[argv.index('--iidfile')+1]).write_text(IMAGE+'\n')
    else:assert argv==['docker','pull','--platform','linux/arm64','rust:1.100.1-bookworm']
    if kwargs.get('stdout') is not None:kwargs['stdout'].write(value.encode())
    return subprocess.CompletedProcess(argv,0)


def cargo_artifact(role):
    row=spec(role);directory='/cov-target/aarch64-unknown-linux-gnu/'+('release' if row['profile']=='release' else 'debug')
    if row['kind']=='example':directory+='/examples'
    elif row['kind']=='test':directory+='/build/katana-chat-ui/0123456789abcdef/out'
    binary=directory+'/'+role+('-0123456789abcdef' if row['kind']=='test' else '')
    target={'name':role,'kind':[row['kind']],'src_path':'/workspace/'+row['source']}
    return {'reason':'compiler-artifact','manifest_path':'/workspace/'+row['manifest'],
        'target':target,'profile':{'test':row['kind']=='test'},'executable':binary}


def image_receipt(f,source):
    base={'Id':BASE,'Os':'linux','Architecture':'arm64','RepoTags':['rust:1.100.1-bookworm'],'RepoDigests':[DIGEST]}
    native={'Id':IMAGE,'Os':'linux','Architecture':'arm64'}
    argv=['docker','build','--platform','linux/arm64','--cpu-period','100000','--cpu-quota','200000',
        '--file','scripts/coverage/native/Dockerfile','--build-arg','NATIVE_BASE_IMAGE='+DIGEST,'--iidfile','/UNIT/native.iid','scripts/coverage/native']
    pairs=[(['docker','pull','--platform','linux/arm64','rust:1.100.1-bookworm'],''),
        (['docker','image','inspect','rust:1.100.1-bookworm'],json.dumps([base])),(argv,''),
        (['docker','image','inspect',IMAGE],json.dumps([native]))]
    return {'schema':'native-ci-image-v1','versioned_base':'rust:1.100.1-bookworm','base_repo_digest':DIGEST,
        'base_image_id':BASE,'image_id':IMAGE,'inspect_id':IMAGE,'iidfile_text':IMAGE+'\n','build_exit':0,
        'dockerfile_sha256':f.snapshot['scripts/coverage/native/Dockerfile'],'source_snapshot':source,
        'commands':[{'argv':argv,'cwd':'/UNIT','exit':0,'stdout_text':text,'stderr_text':''} for argv,text in pairs]}


def native_fixture(f,source):
    objects=[];raws=[];builds=[];links=[];start=time.time()-10;finish=time.time()+10
    for index,role in enumerate(ROLE_NAMES):
        row=spec(role);kind=row['probe'];cargo=cargo_artifact(role)
        obj=f.file('native/objects/'+role,'UNIT '+role+' object');objects.append(obj)
        log=f.file('native/'+role+'-build.jsonl',json.dumps(cargo)+'\n')
        metadata=f.file('native/'+role+'-metadata.json',{'version':1,'packages':[
            {'manifest_path':cargo['manifest_path'],'targets':[cargo['target']]}]})
        build={'role':role,'kind':kind,'argv':build_argv(role),'exit':0,'started_at':start,'finished_at':finish,
            'binary':cargo['executable'],'binary_sha256':obj['sha256'],'cargo_artifact':cargo,
            'cargo_jsonl_sha256':log['sha256'],'metadata_argv':metadata_argv(role),'metadata_sha256':metadata['sha256'],
            'source_sha256':f.snapshot[row['source']],'manifest_sha256':f.snapshot[row['manifest']],
            'source_files':{n:f.snapshot[n] for n in role_sources(role)}}
        builds.append(build);links += [log,metadata]
        cases=[];role_profiles=[]
        for case_index,case in enumerate(FOCUS_CASES if kind=='focus' else (None,)):
            prefix=kind+('-'+case if case else '');pid=100+index*10+case_index
            name=prefix+'-'+str(pid)+'-123_0.profraw';raw=f.file('native/native-profiles/'+name,'UNIT_PROFILE:'+str(f.counter));raws.append(raw)
            profile={'path':'/artifacts/native-profiles/'+name,'sha256':raw['sha256'],
                'size':Path(raw['path']).stat().st_size,'mtime_ns':int((start+1)*1e9)};role_profiles.append(profile)
            if case:
                cases.append({'case':case,'status':'passed','marked_clear':True,'draft_preserved':True,'submit_count':0,
                    'app_cleanup':{'natural_exit':True,'returncode':0,'signal_attempted':False},'argv':[FOCUS_BINARY],
                    'binary_sha256':obj['sha256'],'runtime_image_id':IMAGE,'pid':pid,'started_at':start,'finished_at':finish,
                    'normal_close':True,'exit':0,'profiles':[profile],
                    'LLVM_PROFILE_FILE':'/artifacts/native-profiles/'+prefix+'-%p-%m.profraw'})
        args=['--smoke'] if kind=='storybook' else (['--nocapture','--test-threads=1'] if kind=='document-extent' else ([] if kind=='focus' else ['--kcu-surface','/artifacts/floem-surface.json','--kcu-viewport','1280','900']))
        probe={'role':role,'kind':kind,'argv':[build['binary'],*args],'exit':0,'normal_close':True,'pid':100+index*10,
            'started_at':start,'finished_at':finish,'binary_sha256':obj['sha256'],'object_sha256':obj['sha256'],
            'object':'/artifacts/objects/'+role,'profiles':role_profiles,'runtime_image_id':IMAGE,
            'LLVM_PROFILE_FILE':'/artifacts/native-profiles/'+kind+'-%p-%m.profraw'}
        if cases:probe['cases']=cases
        links.append(f.file('native/'+kind+'-probe-result.json',probe))
    indexed=f.file('native/native-profiles/native.profdata','UNIT_PROFILE:'+str(5*f.counter))
    identity={'files':f.snapshot,'locks':{n:f.snapshot[n] for n in LOCKS},
        'native_test_infra':{n:f.snapshot[n] for n in (FIXTURE,'scripts/coverage/native/run.py')},
        'source_snapshot':source,'reviewed_anchor':f.anchor_record,'git_head':'b'*40}
    environment={'RUSTFLAGS':'--remap-path-prefix=/workspace='+str(f.workspace)+' --remap-path-prefix=/cov-cargo=/UNIT/cargo',
        'CARGO_ENCODED_RUSTFLAGS':None,'CARGO_TARGET_DIR':'/cov-target','CARGO_INCREMENTAL':'0','CARGO_BUILD_JOBS':'2',
        'RUSTC_WRAPPER':'/usr/local/bin/cargo-llvm-cov','LLVM_PROFILE_FILE':'/artifacts/build-profiles/build-%p-%m.profraw',
        '__CARGO_LLVM_COV_RUSTC_WRAPPER_CRATE_NAMES':'katana_chat_ui,katana_chat_ui_floem,ui_document_extent_contracts',
        '__CARGO_LLVM_COV_RUSTC_WRAPPER_RUSTFLAGS':'-C\x1finstrument-coverage\x1f--cfg=coverage'}
    values={'source-before.json':identity,'source-after.json':identity,'build-environment.json':environment,
        'build-results.json':builds,'image-build-receipt.json':image_receipt(f,source),'image.json':{'UNIT':True},
        'version-match.json':{'UNIT':True},'llvm-commands.json':{'UNIT':True},'native-paint-functions.json':{'UNIT':True},'native-profile-result.json':{'UNIT':True}}
    entries={'fetch':['bash','/workspace/scripts/coverage/native/fetch.sh'],'build':['bash','/workspace/scripts/coverage/native/build.sh'],
        'probe':['bash','/workspace/scripts/screenshot/linux/run-xvfb.sh','python3','/workspace/scripts/coverage/native/probe.py'],
        'export':['python3','/workspace/scripts/coverage/native/export.py'],
        'focus':['-i','LLVM_PROFILE_FILE=/artifacts/native-profiles/focus-%p-%m.profraw','bash','/UNIT']}
    for name,tail in entries.items():values['container-'+name+'.log.result.json']={'argv':['docker','run','--rm',IMAGE,*tail],'exit':0}
    contract={'schema':'native-four-role-v1','roles':list(ROLE_NAMES),'source_snapshot':source,'compiler':COMPILER,
        'canonical_workspace':str(f.workspace),'canonical_cargo':'/UNIT/cargo','image_id':IMAGE}
    values['role-contract.json']=contract
    links += [f.file('native/'+n,v) for n,v in values.items()]
    links.append(f.file('native/floem-surface.json','{"UNIT":true}'))
    links.append(f.file('native/document-extent-app.log','test result: ok. 5 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out;\n'))
    links.append(f.file('native/rustc-linux.txt','release: '+COMPILER['release']+'\ncommit-hash: '+COMPILER['commit']+'\nLLVM version: '+COMPILER['llvm']))
    for name in ('llvm-cov-version.txt','llvm-profdata-version.txt'):links.append(f.file('native/'+name,'23.1.5-rust-1.100.1-stable'))
    links.append(f.file('native/cargo-llvm-cov-version.txt','cargo-llvm-cov 0.9.4'))
    for name in ('coverage-env.sh','floem-wm-protocols.txt'):links.append(f.file('native/'+name,'UNIT only'))
    lookup={Path(r['path']).name:r for r in links}
    files={}
    for role,path in focus_paths().items():
        if path.startswith('/workspace/'):digest=f.snapshot[path[len('/workspace/'):]]
        elif role=='binary':digest=objects[-1]['sha256']
        else:digest=lookup[Path(path).name]['sha256']
        files[role]={'container_path':path,'sha256':digest}
    focus_manifest=f.file('native/focus-execution-manifest.json',{'schema':'floem-focus-native-execution-v2',
        'source_snapshot':{'container_path':'/artifacts/focus-source.json','sha256':source['sha256']},
        'source_count':len(f.snapshot),'image_id':IMAGE,'files':files})
    from native_stages import execution_paths,stage_argv
    paths=execution_paths(str(f.workspace),str(f.origin/'native'),'123-1')
    links.append(f.file('native/execution-paths.json',paths))
    links.append(f.file('native/snapshot-receipt.json',{'schema':'native-independent-snapshot-v1',
        'source_path':paths['output']+'/focus-binary/native_focus_contract',
        'snapshot_path':paths['snapshot']+'/native_focus_contract','source_inode':[1,2],'snapshot_inode':[1,3],
        'binary_sha256':objects[-1]['sha256'],'size':Path(objects[-1]['path']).stat().st_size,'mode':'100755'}))
    for stage in ('init','fetch','build','probe','focus','export'):
        command=f.origin/('native/volume-init.log.result.json' if stage=='init' else 'native/container-'+stage+'.log.result.json')
        command.write_text(json.dumps({'argv':stage_argv(stage,paths,IMAGE,str(f.workspace),'/UNIT/cargo',
            seal=focus_manifest['sha256'],source_sha=source['sha256']),'exit':0}))
        if stage=='init':links.append(artifact(command))
        else:next(row for row in links if Path(row['path'])==command).update(artifact(command))
    sealed={'verified':True,'external_manifest_sha256':focus_manifest['sha256'],'source_count':len(f.snapshot),'locks':7}
    links += [focus_manifest,f.file('native/focus-source.json',f.snapshot),
        f.file('native/seal-before.json',sealed),f.file('native/seal-after.json',sealed),
        f.file('native/seal-exits.json',{'before_exit':0,'entry_exit':0,'after_exit':0}),
        f.file('native/focus-results.json',cases),f.file('native/focus-abi.stdout','UNIT lib => /lib/UNIT.so'),f.file('native/focus-abi.stderr','')]
    record=f.file('native/run-manifest.json',{'source_snapshot':source,'compiler':COMPILER,'objects':objects,'profiles':raws,
        'evidence':links,'normal_exit':True,'role_contract':contract})
    return {'id':'native','kind':'native','objects':objects,'profiles':raws,'auxiliary_profiles':[indexed],
        'profile_roots':[str(f.origin/'native/native-profiles')],'source_snapshot_sha256':source['sha256'],
        'compiler':COMPILER,'evidence':[record]}


def rebind_unit_execution(directory,workspace,execution_output,cohort='123-1'):
    """UNIT-only primary recipe creation, never relocation of real measurement bytes."""
    from native_stages import execution_paths,stage_argv
    directory=Path(directory);paths=execution_paths(str(workspace),str(execution_output),cohort)
    manifest_path=directory/'run-manifest.json';manifest=json.loads(manifest_path.read_text())
    contract=manifest['role_contract'];focus=json.loads((directory/'focus-execution-manifest.json').read_text())
    (directory/'execution-paths.json').write_text(json.dumps(paths))
    copied=json.loads((directory/'snapshot-receipt.json').read_text())
    copied.update(source_path=paths['output']+'/focus-binary/native_focus_contract',snapshot_path=paths['snapshot']+'/native_focus_contract')
    (directory/'snapshot-receipt.json').write_text(json.dumps(copied))
    for stage in ('init','fetch','build','probe','focus','export'):
        name='volume-init.log.result.json' if stage=='init' else 'container-'+stage+'.log.result.json'
        (directory/name).write_text(json.dumps({'argv':stage_argv(stage,paths,contract['image_id'],contract['canonical_workspace'],
            contract['canonical_cargo'],seal=hashlib.sha256((directory/'focus-execution-manifest.json').read_bytes()).hexdigest(),
            source_sha=contract['source_snapshot']['sha256']),'exit':0}))
    manifest['evidence']=[dict(row,sha256=hashlib.sha256((directory/Path(row['path']).name).read_bytes()).hexdigest()) for row in manifest['evidence']]
    manifest_path.write_text(json.dumps(manifest))
