"""Run the isolated native coverage cohort; no shared target or display mounts."""
import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import time
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'scripts/coverage'),str(ROOT/'scripts/coverage/matrix'),str(ROOT/'scripts/coverage/native')]
from io_paths import IdentityIO, io_for, io_operation, load_io
from artifacts import artifact, save_json, require
from native_roles import ROLE_NAMES,ROLE_SPECS,PROBE_KINDS,role_sources
from native_contract import image_id
VOLUMES = ('kcu-native-coverage-rust1971-target', 'kcu-native-coverage-rust1971-cargo')

@io_operation
def command(argv, path, *, io=None):
    path = io.physical(io.canonical(path))
    with path.open('x') as output:
        result = subprocess.run(argv, stdout=output, stderr=subprocess.STDOUT)
    path.with_suffix(path.suffix + '.result.json').write_text(json.dumps({'argv': argv, 'exit': result.returncode, 'observed_at': time.time()}, indent=2))
    if result.returncode:
        raise SystemExit(result.returncode)

@io_operation
def sha(path, *, io=None):
    return hashlib.sha256(io.physical(io.canonical(path)).read_bytes()).hexdigest()
LOCK_PATHS = frozenset(('Cargo.lock', 'scripts/screenshot/Cargo.lock', 'tools/e2e-host-app/Cargo.lock', 'tools/host-support/Cargo.lock', 'tools/manual-host-egui/Cargo.lock', 'tools/manual-host-floem/Cargo.lock', 'tools/manual-host-gpui/Cargo.lock'))
LEGACY_SNAPSHOT = 'tmp/verification/release-resume-20261119/coverage-100-attempt4-before-source.json'
LEGACY_SOURCE_COUNT = 628

def parse_args(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument('out')
    parser.add_argument('--reprobe-from')
    parser.add_argument('--source-snapshot')
    parser.add_argument('--source-snapshot-sha256')
    parser.add_argument('--reviewed-anchor')
    parser.add_argument('--reviewed-anchor-sha256')
    parser.add_argument('--canonical-cargo')
    parser.add_argument('--image-id')
    parser.add_argument('--image-receipt')
    parser.add_argument('--image-receipt-sha256')
    parser.add_argument('--cohort-id')
    parser.add_argument('--workspace')
    parser.add_argument('--code-origin')
    parser.add_argument('--code-origin-sha256')
    parser.add_argument('--execution-source')
    parser.add_argument('--execution-source-sha256')
    parser.add_argument('--io-bindings')
    parser.add_argument('--io-bindings-sha256')
    args = parser.parse_args(argv)
    if bool(args.io_bindings) != bool(args.io_bindings_sha256):
        parser.error('I/O mapping requires external binding SHA')
    fresh = (args.source_snapshot, args.source_snapshot_sha256, args.reviewed_anchor, args.reviewed_anchor_sha256)
    if any((value is not None for value in fresh)) and (not all(fresh)):
        parser.error('fresh cohort requires explicit snapshot/anchor paths and external SHAs')
    return args

@io_operation
def source_identity(args, *, io=None):
    from artifacts import check_sources
    from reviewed_anchor import load_anchor
    from source_scope import workspace_sources
    subject=Path(getattr(args,'workspace',None) or ROOT)
    canonical_root = io.canonical(subject)
    anchor = None
    if getattr(args,'canonical_cargo',None):
        from io_paths import canonical_path
        canonical_path(args.canonical_cargo)
        require(args.source_snapshot is not None,'canonical cargo override requires fresh external source/anchor pins')
    if args.source_snapshot:
        snapshot = Path(args.source_snapshot)
        record = {'path': str(snapshot), 'sha256': args.source_snapshot_sha256}
        anchor_record = {'path': str(Path(args.reviewed_anchor)), 'sha256': args.reviewed_anchor_sha256}
        anchor = load_anchor(anchor_record, args.reviewed_anchor_sha256, io=io)
        require(anchor['source_snapshot'] == record and anchor['workspace'] == str(canonical_root), 'explicit snapshot differs from reviewed anchor/canonical checkout')
        hashes = check_sources(anchor, anchor['expected']['source_count'], io=io)
        workspace_sources(anchor, hashes, anchor['workspace_manifests'], io=io)
    else:
        require(isinstance(io, IdentityIO), 'relocated producer requires fresh external source/anchor pins')
        snapshot = canonical_root / LEGACY_SNAPSHOT
        record = artifact(snapshot, io=io)
        hashes = check_sources({'source_snapshot': record, 'workspace': str(canonical_root)}, LEGACY_SOURCE_COUNT, io=io)
    locks = {name: digest for name, digest in hashes.items() if name.endswith('Cargo.lock')}
    if set(locks) != LOCK_PATHS:
        raise RuntimeError('all seven original lockfiles required')
    infra = {}
    for path in (subject/'scripts/coverage/native').rglob('*'):
        require(not path.is_symlink(), 'symlink in native infrastructure')
        if path.is_file():
            relative = str(path.relative_to(subject))
            infra[relative] = sha(io.physical(canonical_root / relative), io=io)
    result = {'files': hashes, 'locks': locks, 'native_test_infra': infra, 'source_snapshot': record, 'git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=subject).decode().strip()}
    if anchor is not None:
        result['reviewed_anchor'] = anchor_record
    return result

@io_operation
def validate_reprobe(replay, before, *, io=None):
    for name in ('source-before.json', 'source-after.json'):
        origin = json.loads(io.physical(io.canonical(replay) / name).read_text())
        for key in ('files', 'locks', 'native_test_infra', 'source_snapshot'):
            if origin.get(key) != before[key]:
                raise RuntimeError('reprobe origin source differs: ' + key)
        if origin.get('reviewed_anchor') != before.get('reviewed_anchor'):
            raise RuntimeError('reprobe origin reviewed anchor differs')

@io_operation
def producer(out, before, compiler, *, io=None):
    from artifacts import artifact, read_json, require, save_json
    logical_out = io.canonical(out)

    def record(name):
        return artifact(logical_out / name, io=io)
    records = [read_json(logical_out / (kind + '-probe-result.json'), io=io) for kind in PROBE_KINDS]
    objects, profiles = ([], [])
    for probe in records:
        item = record('objects/' + Path(probe['object']).name)
        require(item['sha256'] == probe['object_sha256'], 'native saved object differs from probe')
        objects.append(item)
        for profile in probe['profiles']:
            item = record('native-profiles/' + Path(profile['path']).name)
            require(item['sha256'] == profile['sha256'], 'native saved profile differs from probe')
            profiles.append(item)
    evidence_names = ['volume-init.log.result.json','snapshot-receipt.json','execution-paths.json','image-build-receipt.json','container-fetch.log.result.json','container-focus.log.result.json','container-export.log.result.json','document-extent-probe-result.json','document-extent-app.log','focus-probe-result.json','focus-results.json','focus-execution-manifest.json','focus-source.json','seal-before.json','seal-after.json','seal-exits.json','focus-abi.stdout','focus-abi.stderr',
        *[role+suffix for role in ROLE_NAMES for suffix in ('-build.jsonl','-metadata.json')],'image.json', 'source-before.json', 'source-after.json', 'version-match.json', 'build-results.json', 'build-environment.json', 'floem-surface.json', 'coverage-env.sh', 'rustc-linux.txt', 'llvm-cov-version.txt', 'llvm-profdata-version.txt', 'cargo-llvm-cov-version.txt', 'container-build.log.result.json', 'container-probe.log.result.json', 'storybook-probe-result.json', 'floem-probe-result.json', 'floem-wm-protocols.txt', 'llvm-commands.json', 'native-paint-functions.json', 'native-profile-result.json']
    evidence = [record(name) for name in evidence_names]
    manifest = {'source_snapshot': before['source_snapshot'], 'compiler': compiler, 'objects': objects, 'profiles': profiles, 'evidence': evidence, 'normal_exit': all((probe['normal_close'] and probe['exit'] == 0 for probe in records)),
        'role_contract':read_json(logical_out/'role-contract.json',io=io)}
    for name in ('code-origin.json','execution-source.json','first-frame-readiness.json', 'reprobe-origin.json'):
        if io.physical(logical_out / name).is_file():
            manifest['evidence'].append(record(name))
    save_json(logical_out / 'run-manifest.json', manifest, io=io)
    result = {'id': 'native', 'kind': 'native', 'objects': objects, 'profiles': profiles, 'profile_roots': [str(logical_out / 'native-profiles')], 'auxiliary_profiles': [record('native-profiles/native.profdata')], 'source_snapshot_sha256': before['source_snapshot']['sha256'], 'compiler': compiler, 'evidence': [record('run-manifest.json')]}
    save_json(logical_out / 'producer.json', result, io=io)
    return result

def main():
    args = sys.argv[1:]
    preliminary = parse_args(args[1:] if args[:1] == ['--lease-held'] else args)
    io = load_io(preliminary.io_bindings, preliminary.io_bindings_sha256) if preliminary.io_bindings else io_for(None)
    return run_native(args, preliminary, io=io)

@io_operation
def run_native(args,preliminary,*,io=None):
    import re
    from artifacts import check_artifact
    from safe_output import fresh_output
    from focus_stage import prepare_focus,runtime_argv,verify_snapshot
    require(all(getattr(preliminary,key,None) for key in ('source_snapshot','source_snapshot_sha256','reviewed_anchor',
        'reviewed_anchor_sha256','image_id','image_receipt','image_receipt_sha256','canonical_cargo','cohort_id')),
        'four-role native requires all fresh source/anchor/image pins')
    require(not preliminary.reprobe_from,'four-role native requires current-source build, not reprobe')
    require(re.fullmatch('[1-9][0-9]*-[1-9][0-9]*',preliminary.cohort_id),'native cohort run/attempt differs')
    subject=Path(preliminary.workspace) if preliminary.workspace else ROOT
    modern=bool(preliminary.workspace)
    require(modern==bool(preliminary.code_origin) and modern==bool(preliminary.code_origin_sha256) and modern==bool(preliminary.execution_source) and modern==bool(preliminary.execution_source_sha256),'separate subject/code origin pins incomplete')
    image=image_id(preliminary.image_id)
    protected=[subject/name for name in ('scripts','crates','tools','.git','Cargo.lock','Cargo.toml')]
    fresh_output(io.physical(preliminary.out),(subject/'tmp/verification/release-resume-20261119/native-coverage',subject/'tmp/coverage-required/native'),protected)
    if args[:1]!=['--lease-held']:
        wrapper=ROOT/'scripts/maintenance/init-cargo-target.py'
        os.execv(sys.executable,[sys.executable,'-I','-S','-B',str(wrapper),'--root',str(subject),'--target-dir',str(subject/'target'),'--',
            sys.executable,'-I','-S','-B',str(Path(__file__).resolve()),'--lease-held',*args])
    options=parse_args(args[1:]);before=source_identity(options,io=io)
    require(all(name in before['files'] for role in ROLE_NAMES for name in role_sources(role)), 'native role/helper source missing')
    out=fresh_output(io.physical(options.out),(subject/'tmp/verification/release-resume-20261119/native-coverage',subject/'tmp/coverage-required/native'),
        [subject/name for name in before['files']]+[subject/'.git'])
    out.mkdir(parents=True,exist_ok=False);out.chmod(0o777)
    logical=io.canonical(out)
    image_receipt=check_artifact({'path':options.image_receipt,'sha256':options.image_receipt_sha256},io=io)
    image_data=json.loads(image_receipt.read_text())
    require(image_data['image_id']==image and image_data['source_snapshot']==before['source_snapshot'],'native CI image/source binding differs')
    shutil.copyfile(image_receipt,out/'image-build-receipt.json')
    save_json(logical/'source-before.json',before,io=io)
    if modern:
        code=check_artifact({'path':options.code_origin,'sha256':options.code_origin_sha256},io=io)
        origin=json.loads(code.read_text());require(origin['code_root']==str(ROOT) and origin['source_snapshot']==before['source_snapshot'],'executing T/source S differs')
        shutil.copyfile(code,out/'code-origin.json')
        binding=check_artifact({'path':options.execution_source,'sha256':options.execution_source_sha256},io=io)
        shutil.copyfile(binding,out/'execution-source.json')
    if modern:
        from artifacts import checked_json
        anchor=checked_json(before['reviewed_anchor'],io=io);capture=checked_json(anchor['baseline']['capture'],io=io)
        mac_run=checked_json(capture['run'],io=io)
        (out/'rustc-macos.txt').write_bytes(check_artifact(mac_run['commands']['rustc']['stdout'],io=io).read_bytes())
    else:(out/'rustc-macos.txt').write_bytes(subprocess.check_output(['rustc','-vV']))
    command(['docker','image','inspect',image],out/'image.json',io=io)
    volumes=('kcu-native4-'+options.cohort_id+'-target','kcu-native4-'+options.cohort_id+'-cargo')
    for volume in volumes:command(['docker','volume','create',volume],out/(volume+'.log'),io=io)
    mounts=['--mount','type=volume,src='+volumes[0]+',dst=/cov-target','--mount','type=volume,src='+volumes[1]+',dst=/cov-cargo']
    from native_stages import execution_paths,stage_argv
    paths=execution_paths(str(subject),str(out),options.cohort_id,str(ROOT) if modern else None)
    save_json(logical/'execution-paths.json',paths,io=io)
    command(stage_argv('init',paths,image,str(io.canonical(subject)),options.canonical_cargo),out/'volume-init.log',io=io)
    for stage in ('fetch','build'):
        command(stage_argv(stage,paths,image,str(io.canonical(subject)),options.canonical_cargo),out/('container-'+stage+'.log'),io=io)
    mac=(out/'rustc-macos.txt').read_text().splitlines();linux=(out/'rustc-linux.txt').read_text().splitlines()
    keys=('commit-hash:','release:','LLVM version:')
    versions={key:[next(line for line in rows if line.startswith(key)) for rows in (mac,linux)] for key in keys}
    require(all(pair[0]==pair[1] for pair in versions.values()),'Mac/native compiler/LLVM differs')
    save_json(logical/'version-match.json',{'matched':True,'versions':versions},io=io)
    compiler={name:pair[1].split(':',1)[1].strip() for name,pair in zip(('commit','release','llvm'),versions.values())}
    command(stage_argv('probe',paths,image,str(io.canonical(subject)),options.canonical_cargo),out/'container-probe.log',io=io)
    seal,snapshot=prepare_focus(out,before,image,subject,code_root=ROOT if modern else None,snapshot_directory=paths['snapshot'],io=io)
    command(stage_argv('focus',paths,image,str(io.canonical(subject)),options.canonical_cargo,
        seal=seal,source_sha=before['source_snapshot']['sha256']),out/'container-focus.log',io=io)
    verify_snapshot(json.loads((out/'snapshot-receipt.json').read_text()),out)
    command(stage_argv('export',paths,image,str(io.canonical(subject)),options.canonical_cargo),out/'container-export.log',io=io)
    after=source_identity(options,io=io);save_json(logical/'source-after.json',after,io=io)
    require(all(before.get(key)==after.get(key) for key in ('files','locks','native_test_infra','source_snapshot','reviewed_anchor')), 'native source/anchor changed')
    contract={'schema':'native-four-role-v1','roles':list(ROLE_NAMES),'source_snapshot':before['source_snapshot'],
        'compiler':compiler,'canonical_workspace':str(io.canonical(subject)),'canonical_cargo':options.canonical_cargo,'image_id':image}
    save_json(logical/'role-contract.json',contract,io=io)
    producer(out,before,compiler,io=io)
    save_json(logical/'cohort-result.json',{'status':'passed','source_unchanged':True,'measured_mac_100':False,'roles':list(ROLE_NAMES)},io=io)

if __name__=='__main__':main()
