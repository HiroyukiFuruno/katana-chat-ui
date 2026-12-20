"""Bind the exported native objects, profiles and evidence."""
from pathlib import Path
from io_paths import io_operation
from native_roles import ROLE_NAMES, PROBE_KINDS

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
    evidence_names = ['native-volume-result.json','native-artifacts-saved.json','volume-init.log.result.json','snapshot-receipt.json','execution-paths.json','image-build-receipt.json','container-fetch.log.result.json','container-focus.log.result.json','container-export.log.result.json','document-extent-probe-result.json','document-extent-app.log','focus-probe-result.json','focus-results.json','focus-execution-manifest.json','focus-source.json','seal-before.json','seal-after.json','seal-exits.json','focus-abi.stdout','focus-abi.stderr',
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
