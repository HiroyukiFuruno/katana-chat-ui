"""Collect official LLVM evidence and apply the fixed matrix admission gate."""
from io_paths import io_operation
from pathlib import Path
from artifacts import artifact, check_artifact, check_sources, checked_json, require, save_json
from coverage_data import preserve_mapping, same_measurement, source_identity, strict_gate
from llvm_tools import LLVM
from plan import context, validate
from profiles import reject_cross_producer_alias, verify_merge, verify_names
from source_scope import validate_scoped, workspace_sources

@io_operation
def _export(llvm, plan, producer, snapshot, scope, profile=None, audit=False, label='empty', *, io=None):
    path = llvm.export(producer['objects'], '' if audit else plan['ignore_filename_regex'], f"{producer['id']}-{label}", profile, None if audit else scope['sources'])
    result = checked_json(llvm.generated[str(path.absolute())], io=io)
    source_identity(result, plan['workspace'], snapshot, io=io)
    return (result, path)

@io_operation
def _paired_exports(llvm, plan, producer, snapshot, scope, profile=None, label='empty', *, io=None):
    full, full_path = _export(llvm, plan, producer, snapshot, scope, profile, audit=True, label=f'{label}-unfiltered', io=io)
    scoped, path = _export(llvm, plan, producer, snapshot, scope, profile, label=label, io=io)
    comparison = validate_scoped(full, scoped, scope, plan['ignore_filename_regex'])
    return {'full': full, 'scoped': scoped, 'full_export': artifact(full_path, io=io), 'export': artifact(path, io=io), 'scope_comparison': comparison}

@io_operation
def _producer(llvm, plan, producer, baseline, snapshot, scope, *, io=None):
    producer_id = producer['id']
    require(producer_id.replace('-', '').replace('_', '').isalnum(), 'unsafe producer id')
    empty = _paired_exports(llvm, plan, producer, snapshot, scope, io=io)
    inputs = [llvm.records(item['path'], f'{producer_id}-raw-{index}', raw=True) for index, item in enumerate(producer['profiles'])]
    profile = llvm.merge(producer['profiles'], f'{producer_id}-merge')
    records = llvm.records(profile, f'{producer_id}-merged-records')
    verify_merge(inputs, records)
    real = _paired_exports(llvm, plan, producer, snapshot, scope, profile, 'real', io=io)
    for kind in ('full', 'scoped'):
        preserve_mapping(empty[kind], real[kind], counters=False)
        preserve_mapping(real[kind], empty[kind], counters=False)
    verify_names(records, real['full'])
    if producer['kind'] == 'baseline':
        same_measurement(baseline, real['scoped'])
        original = llvm.records(producer['auxiliary_profiles'][0]['path'], f'{producer_id}-original-indexed-records')
        require(all((records.get(key) == value for key, value in original.items())), 'original indexed profile counters differ')
        require(all((not any(value) for key, value in records.items() if key not in original)), 'new nonzero profile record absent from original')
    return {'id': producer_id, 'profile': artifact(profile, io=io), 'empty': empty, 'real': real, 'records': records}

def _matrix_objects(plan):
    objects = {}
    for producer in plan["producers"]:
        for item in producer["objects"]:
            require(item["path"] not in objects or objects[item["path"]] == item,
                    "object path has multiple identities")
            objects[item["path"]] = item
    return {"id": "matrix", "objects": list(objects.values())}

@io_operation
def collect(plan, output, reviewed_manifest, external_anchor_sha256=None, *, io=None, trusted_code=None, git_authority=None, tool_authority=None):
    require((trusted_code is None)==(git_authority is None),'collector executing-code/Git authority pair incomplete')
    if trusted_code is not None:
        trusted_code.verify();git_authority.verify()
    require(checked_json(reviewed_manifest, io=io) == plan, 'plan differs from reviewed manifest')
    expected = context(plan, external_anchor_sha256, io=io)
    baseline = validate(plan, external_anchor_sha256, io=io)
    output = Path(output)
    actual_output = io.physical(output)
    protected = [io.physical(plan['workspace']) / name for name in ('scripts', 'crates', 'tools', '.git')]
    protected += [io.physical(value) for producer in plan['producers'] for value in producer['profile_roots']]
    for forbidden in protected:
        require(not (actual_output.is_relative_to(forbidden) or forbidden.is_relative_to(actual_output)),
                'collector output overlaps source/input root')
    actual_output.mkdir(parents=True, exist_ok=False)
    save_json(output / 'input-plan.json', plan, io=io)
    script_root = Path(plan['workspace'])/'scripts/coverage/matrix' if trusted_code is not None else io.canonical(Path(__file__).resolve().parent)
    infrastructure = [artifact(path, io=io) for path in io.files(script_root, '*.py')]
    infrastructure.append(artifact(script_root / 'CONTRACT.md', io=io))
    save_json(output / 'infrastructure-source.json', infrastructure, io=io)
    llvm = LLVM(plan['tools'], output, io=io, executors=tool_authority)
    snapshot = check_sources(plan, expected['source_count'], io=io)
    scope = workspace_sources(plan, snapshot, expected['member_manifests'], io=io)
    save_json(output / 'workspace-scope.json', scope, io=io)
    for tool in plan['tools']:
        version_path = llvm.run(tool, ['--version'], f'{tool}-version')
        version = io.physical(version_path).read_text()
        expected_version = plan['tool_versions'][tool] if tool_authority is None else tool_authority.records[tool]['version']
        require(version == expected_version, 'LLVM version changed')
    producers = [_producer(llvm, plan, producer, baseline, snapshot, scope, io=io) for producer in plan['producers']]
    reject_cross_producer_alias([(p['id'], p['records'], p['real']['full']) for p in producers])
    matrix_profile = llvm.merge([p['profile'] for p in producers], 'matrix-merge')
    matrix_records = llvm.records(matrix_profile, 'matrix-records')
    verify_merge([p['records'] for p in producers], matrix_records)
    objects = _matrix_objects(plan)
    empty = _paired_exports(llvm, plan, objects, snapshot, scope, io=io)
    matrix = _paired_exports(llvm, plan, objects, snapshot, scope, matrix_profile, 'real', io=io)
    for kind in ('full', 'scoped'):
        preserve_mapping(empty[kind], matrix[kind], counters=False)
        preserve_mapping(matrix[kind], empty[kind], counters=False)
        for producer in producers:
            preserve_mapping(producer['empty'][kind], empty[kind], counters=False)
            preserve_mapping(producer['real'][kind], matrix[kind])
    preserve_mapping(baseline, matrix['scoped'])
    verify_names(matrix_records, matrix['full'])
    validate(plan, external_anchor_sha256, io=io)
    require(not io.files(output, '*.profraw'), 'unexpected collector profile producer')
    check_artifact(reviewed_manifest, io=io)
    llvm.verify_outputs()
    for record in infrastructure:
        check_artifact(record, io=io)
    if trusted_code is not None:
        trusted_code.verify();git_authority.verify()
        save_json(output/'executing-code-authority.json',trusted_code.records,io=io)
    result = strict_gate(matrix['scoped'])
    result.update({'schema': 'coverage-matrix-result-v3' if 'anchor' in plan else 'coverage-matrix-result-v2', 'exit': 0 if result['admission'] else 1, 'manifest_sha256': reviewed_manifest['sha256'], 'reviewed_manifest': reviewed_manifest, 'input_plan': artifact(output / 'input-plan.json', io=io), 'infrastructure_source': artifact(output / 'infrastructure-source.json', io=io), 'workspace_scope': artifact(output / 'workspace-scope.json', io=io), 'official_json': matrix['export'], 'unfiltered_json': matrix['full_export'], 'profile': artifact(matrix_profile, io=io), 'producer_exports': [p['real']['export'] for p in producers], 'unfiltered_producer_exports': [p['real']['full_export'] for p in producers], 'scope_comparison': matrix['scope_comparison'], 'original_baseline': plan['baseline']['json'], 'source_snapshot': plan['source_snapshot'], 'official_invocations': llvm.sequence, 'measurement': 'Mac+Linux workspace matrix' if len(producers) > 1 else 'Mac baseline replay', 'required_gate_integrated': False})
    if 'anchor' in plan:
        result['reviewed_anchor'] = plan['anchor']
        result['external_anchor_sha256'] = external_anchor_sha256
    save_json(output / 'result.json', result, io=io)
    return result
