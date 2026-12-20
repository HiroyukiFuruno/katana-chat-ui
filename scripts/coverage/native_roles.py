"""Exact additional native requirements; original Storybook/Floem remain required."""
from pathlib import PurePosixPath
import re
from artifacts import require

ROLE_SPECS=(
    ('kcu-storybook','storybook','bin','tools/kcu-storybook/Cargo.toml','tools/kcu-storybook/src/main.rs','dev'),
    ('manual-host-floem','floem','bin','tools/manual-host-floem/Cargo.toml','tools/manual-host-floem/src/main.rs','dev'),
    ('ui_document_extent_contracts','document-extent','test','crates/katana-chat-ui/Cargo.toml','crates/katana-chat-ui/tests/ui_document_extent_contracts.rs','dev'),
    ('native_focus_contract','focus','example','tools/manual-host-floem/Cargo.toml','tools/manual-host-floem/examples/native_focus_contract.rs','release'),
)
ROLE_NAMES=tuple(row[0] for row in ROLE_SPECS)
PROBE_KINDS=tuple(row[1] for row in ROLE_SPECS)
# `just check` 前の実admission専用。正式four-role contractには使わない。
RECHECK_ROLES=('kcu-storybook','native_focus_contract')
TARGET='aarch64-unknown-linux-gnu'
FOCUS_BINARY='/cov-target/'+TARGET+'/release/examples/native_focus_contract'
FOCUS_CASES=('sibling','window-blur')
FOCUS_DIAGNOSTICS='tools/manual-host-floem/examples/native_focus_contract/diagnostics.rs'
FOCUS_INPUT_OBSERVER='tools/manual-host-floem/examples/native_focus_contract/input_observer.rs'


def spec(role):
    rows=[row for row in ROLE_SPECS if row[0]==role]
    require(len(rows)==1,'unknown native role')
    return dict(zip(('name','probe','kind','manifest','source','profile'),rows[0]))


def role_sources(role):
    return (spec(role)['source'],)+( (FOCUS_DIAGNOSTICS,FOCUS_INPUT_OBSERVER) if role=='native_focus_contract' else () )


def focus_paths(code_root="/workspace"):
    prefix=code_root+'/scripts/coverage/native/focus/'
    result={role:prefix+name for role,name in [('driver','driver.py'),('support','support_probe.py'),('observations','observations.py'),
        ('display','run-display.sh'),('boot','boot-ibus.sh'),('wrapper','run-sealed.sh'),('verify','verify.py')]}
    result.update(binary=FOCUS_BINARY,**{'compiler-receipt':'/artifacts/rustc-linux.txt',
        'build-receipt':'/artifacts/build-results.json','program':'/workspace/'+spec('native_focus_contract')['source'],
        'consumer-manifest':'/workspace/tools/manual-host-floem/Cargo.toml','consumer-lock':'/workspace/tools/manual-host-floem/Cargo.lock'})
    return result


def build_argv(role):
    row=spec(role)
    command=['cargo','test' if row['kind']=='test' else ('rustc' if row['probe'] in ('floem','focus') else 'build')]
    if row['kind']=='test':command+=['--no-run']
    command+=['--locked','--all-features','-j','2','--target',TARGET,'--message-format=json']
    if row['profile']=='release':command+=['--release']
    command+=['--manifest-path',row['manifest'],'--'+row['kind'],row['name']]
    if row['probe'] in ('floem','focus'):command+=['--','-C','instrument-coverage']
    return command


def metadata_argv(role):
    return ['cargo','metadata','--locked','--all-features','--format-version','1','--manifest-path',spec(role)['manifest']]


def validate_artifact(message,role):
    row=spec(role)
    require(isinstance(message,dict) and message.get('reason')=='compiler-artifact'
        and isinstance(message.get('executable'),str) and message['executable'],'missing executable Cargo artifact')
    target=message['target']
    require(isinstance(target,dict) and isinstance(message['profile'],dict)
        and target['name']==role and target['kind']==[row['kind']]
        and target['src_path']=='/workspace/'+row['source']
        and message['manifest_path']=='/workspace/'+row['manifest'],'Cargo artifact role/name/kind/source/manifest differs')
    require(message['profile']['test'] is (row['kind']=='test'),'Cargo artifact test profile differs')
    binary=PurePosixPath(message['executable'])
    expected=PurePosixPath('/cov-target')/TARGET/('release' if row['profile']=='release' else 'debug')
    if row['kind']=='example':expected/='examples'
    elif row['kind']=='test':
        match=re.fullmatch(re.escape(role)+r'-([0-9a-f]{16})',binary.name)
        require(match is not None,'Cargo test executable identifier differs')
        package=PurePosixPath(row['manifest']).parent.name
        expected=expected/'build'/package/match.group(1)/'out'
    require(str(binary)==message['executable'],'noncanonical Cargo executable path')
    require('..' not in binary.parts and binary.parent==expected,'Cargo executable path/profile differs')
    require(row['kind']=='test' or binary.name==role,
        'Cargo executable name differs')
    return str(binary)


def select_artifact(messages,role):
    candidates=[m for m in messages if m.get('reason')=='compiler-artifact' and m.get('target',{}).get('name')==role and m.get('executable')]
    require(len(candidates)==1,'missing/ambiguous native Cargo artifact')
    validate_artifact(candidates[0],role)
    return candidates[0]


def validate_metadata(metadata,role):
    row=spec(role)
    require(isinstance(metadata,dict) and type(metadata.get('version')) is int and metadata['version']==1
        and isinstance(metadata.get('packages'),list),'native metadata schema differs')
    packages=[p for p in metadata['packages'] if p['manifest_path']=='/workspace/'+row['manifest']]
    require(metadata['version']==1 and len(packages)==1,'native metadata manifest missing/ambiguous')
    targets=[t for t in packages[0]['targets'] if t['name']==role and t['kind']==[row['kind']] and t['src_path']=='/workspace/'+row['source']]
    require(len(targets)==1,'native metadata target differs')


def validate_build_roles(builds):
    require(isinstance(builds,list) and len(builds)==4 and [b['role'] for b in builds]==list(ROLE_NAMES),
        'exact four native roles required in declared order')
    require(len({b['binary_sha256'] for b in builds})==4,'four unique native objects required')
    for build in builds:
        row=spec(build['role'])
        require(build['kind']==row['probe'] and build['argv']==build_argv(build['role'])
            and type(build['exit']) is int and build['exit']==0,'native role build argv/exit differs')
        require(build['binary']==validate_artifact(build['cargo_artifact'],build['role']),'native binary differs from Cargo artifact')
