"""Validate the native collector's SHA-linked, normally closed run bundle."""
from io_paths import io_operation
from pathlib import Path
import shlex
from artifacts import check_artifact, checked_json, require

def _successful(record):
    require(type(record["exit"]) is int and record["exit"] == 0, "native command failed")
    require(isinstance(record["argv"], list) and record["argv"]
            and all(isinstance(arg, str) for arg in record["argv"]), "missing native argv")

def _pairs(records):
    return sorted((item["path"], item["sha256"]) for item in records)

def _transferred(original, local, root):
    require('..' not in Path(original).parts and '..' not in Path(local).parts, 'native transfer traversal')
    require(Path(original).is_relative_to('/artifacts'), 'unknown native transfer prefix')
    require(Path(local).relative_to(root) == Path(original).relative_to('/artifacts'), 'native transferred path mismatch')

@io_operation
def validate_native(producer, plan, *, io=None):
    links = producer['evidence']
    require(isinstance(links, list) and len(links) == 1, 'native run manifest required')
    check_artifact(links[0], io=io)
    root = Path(links[0]['path']).parent
    evidence = checked_json(links[0], io=io)
    require(set(evidence) == {'source_snapshot', 'compiler', 'objects', 'profiles', 'evidence', 'normal_exit', 'role_contract'}, 'unknown native evidence schema')
    require(evidence['source_snapshot'] == plan['source_snapshot'], 'native source differs')
    check_artifact(evidence['source_snapshot'], io=io)
    require(evidence['compiler'] == plan['compiler'], 'native compiler differs')
    require(_pairs(evidence['objects']) == _pairs(producer['objects']) and _pairs(evidence['profiles']) == _pairs(producer['profiles']), 'native object/profile evidence differs')
    require(evidence['normal_exit'] is True, 'native normal exit missing')
    records = {}
    for item in evidence['evidence']:
        path = check_artifact(item, io=io)
        require(path.name not in records, 'duplicate native evidence name')
        records[path.name] = item
    required = {'build-results.json', 'build-environment.json', 'source-before.json', 'source-after.json', 'rustc-linux.txt', 'llvm-cov-version.txt', 'llvm-profdata-version.txt', 'container-build.log.result.json', 'container-probe.log.result.json'}
    require(required <= records.keys(), 'missing native build/run/source/version evidence')
    snapshot = checked_json(plan['source_snapshot'], io=io)
    identities = [checked_json(records[name], io=io) for name in ('source-before.json', 'source-after.json')]
    for identity in identities:
        require(identity['files'] == snapshot, 'native reviewed source identity differs')
        require(identity.get('source_snapshot') == plan['source_snapshot'], 'native snapshot binding differs')
        if plan.get('schema') == 'coverage-matrix-plan-v3':
            require(identity.get('reviewed_anchor') == plan['anchor'], 'native reviewed anchor binding differs')
        locks = {name: digest for name, digest in snapshot.items() if name.endswith('Cargo.lock')}
        require(identity.get('locks') == locks, 'native lock identity differs')
    for key in ('files', 'locks', 'native_test_infra', 'source_snapshot', 'reviewed_anchor'):
        require(identities[0].get(key) == identities[1].get(key), 'native before/after identity differs: ' + key)
    rustc = check_artifact(records['rustc-linux.txt'], io=io).read_text()
    require(f"release: {plan['compiler']['release']}" in rustc and f"commit-hash: {plan['compiler']['commit']}" in rustc and (f"LLVM version: {plan['compiler']['llvm']}" in rustc), 'native rustc differs')
    for name in ('llvm-cov-version.txt', 'llvm-profdata-version.txt'):
        require('23.1.5-rust-1.100.1-stable' in check_artifact(records[name], io=io).read_text(), 'native LLVM build differs')
    for name in ('container-build.log.result.json', 'container-probe.log.result.json'):
        _successful(checked_json(records[name], io=io))
    environment = checked_json(records['build-environment.json'], io=io)
    flag = f"--remap-path-prefix=/workspace={plan['workspace']}"
    require(flag in shlex.split(environment['RUSTFLAGS']), 'missing compile-time remap')
    require(environment['CARGO_ENCODED_RUSTFLAGS'] is None, 'unvalidated overriding encoded rustflags')
    builds = checked_json(records['build-results.json'], io=io)
    require(len(builds) == len(producer['objects']), 'native build count differs')
    built = {}
    for build in builds:
        _successful(build)
        require(build['binary_sha256'] not in built, 'duplicate native binary')
        built[build['binary_sha256']] = build
    claimed_profiles = []
    for item in producer['objects']:
        require(item['sha256'] in built, 'native object not built by declared command')
        build = built[item['sha256']]
        probe_name = f"{build['kind']}-probe-result.json"
        require(probe_name in records, 'native producer has no probe')
        probe = checked_json(records[probe_name], io=io)
        _successful(probe)
        require(probe['normal_close'] is True and type(probe['pid']) is int and (probe['pid'] > 0), 'native profile did not normally flush')
        require(probe['finished_at'] >= probe['started_at'], 'invalid native run interval')
        require(probe['argv'][0] == build['binary'] and probe['binary_sha256'] == probe['object_sha256'] == item['sha256'], 'native executed binary differs')
        _transferred(probe['object'], item['path'], root)
        for profile in probe['profiles']:
            require('..' not in Path(profile['path']).parts, 'native profile traversal')
            local = str(root / Path(profile['path']).relative_to('/artifacts'))
            claimed_profiles.append({'path': local, 'sha256': profile['sha256']})
    require(_pairs(claimed_profiles) == _pairs(producer['profiles']), 'unknown/missing native profile producer')

    from native_contract import validate_four_role_contract
    validate_four_role_contract(producer,plan,evidence,records,builds,io=io)
