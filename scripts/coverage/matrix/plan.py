"""Create and verify a reviewed, immutable measurement plan."""
from io_paths import io_operation
from pathlib import Path
import subprocess
from artifacts import artifact, check_artifact, check_profile_closure, check_sources, checked_json, read_json, require
from coverage_data import document
SCHEMA = 'coverage-matrix-plan-v2'
COMPILER = {'release': '1.100.1', 'commit': '20ddd01716a87c0fcf06ae4752d85a4abc15bcdf', 'llvm': '23.1.5'}
FIELDS = {'schema', 'workspace', 'source_snapshot', 'baseline', 'tools', 'tool_versions', 'compiler', 'ignore_filename_regex', 'expected_producers', 'producers', 'workspace_metadata'}
PRODUCER_FIELDS = {'id', 'kind', 'objects', 'profiles', 'auxiliary_profiles', 'profile_roots', 'source_snapshot_sha256', 'compiler', 'evidence'}

def captured_sets(capture, expected=None):
    limits = {"objects": 24, "raw_profiles": 25, "auxiliary_profiles": 1} if expected is None else expected
    objects, profiles, auxiliary = [], [], []
    for item in capture["files"]:
        record = {"path": item["saved"], "sha256": item["sha256"]}
        suffix = Path(item["original"]).suffix
        if suffix == ".profraw":
            profiles.append(record)
        elif suffix == ".profdata":
            auxiliary.append(record)
        else:
            objects.append(record)
    require(len(objects) == capture["objects"] == limits["objects"],
            f"original {limits['objects']} objects required")
    require(len(profiles) == capture["raw_profiles"] == limits["raw_profiles"],
            f"original {limits['raw_profiles']} profiles required")
    require(len(auxiliary) == limits["auxiliary_profiles"], "original merged profile required")
    return objects, profiles, auxiliary

def original_ignore(capture, workspace, expected_counts=None):
    argv = capture["original_export_argv"]
    require(argv[-2] == "-ignore-filename-regex", "missing original ignore policy")
    objects, _, _ = captured_sets(capture, expected_counts)
    expected = {item["original"] for item in capture["files"]
                if not item["original"].endswith((".profraw", ".profdata"))}
    observed = {str((Path(workspace) / argv[i + 1]).absolute())
                for i, item in enumerate(argv[:-1]) if item == "-object"}
    require(observed == expected and len(observed) == len(objects), "capture object argv differs")
    return argv[-1]

@io_operation
def tool_version(path, *, io=None):
    result = subprocess.run([str(io.physical(path)), '--version'], capture_output=True, text=True, check=False)
    require(result.returncode == 0 and (not result.stderr), 'tool version failed')
    require('23.1.5-rust-1.100.1-stable' in result.stdout, 'unexpected LLVM build')
    return result.stdout

@io_operation
def prepare(capture_path, baseline_path, snapshot_path, workspace, workspace_metadata, *, io=None):
    capture = read_json(capture_path, io=io)
    objects, profiles, auxiliary = captured_sets(capture)
    cov = Path(capture['original_export_argv'][0])
    tools = {'llvm_cov': artifact(cov, io=io), 'llvm_profdata': artifact(cov.with_name('llvm-profdata'), io=io)}
    source = artifact(snapshot_path, io=io)
    producer = {'id': 'mac-workspace-all-features', 'kind': 'baseline', 'objects': objects, 'profiles': profiles, 'auxiliary_profiles': auxiliary, 'profile_roots': sorted({str(Path(p['path']).parent) for p in profiles}), 'source_snapshot_sha256': source['sha256'], 'compiler': COMPILER, 'evidence': artifact(capture_path, io=io)}
    plan = {'schema': SCHEMA, 'workspace': str(Path(workspace).absolute()), 'workspace_metadata': artifact(workspace_metadata, io=io), 'source_snapshot': source, 'baseline': {'capture': artifact(capture_path, io=io), 'json': artifact(baseline_path, io=io)}, 'tools': tools, 'tool_versions': {k: tool_version(v['path'], io=io) for k, v in tools.items()}, 'compiler': COMPILER, 'ignore_filename_regex': original_ignore(capture, workspace), 'expected_producers': [producer['id']], 'producers': [producer]}
    validate(plan, io=io)
    return plan

def _same_artifacts(left, right):
    def pairs(items):
        return sorted((item["path"], item["sha256"]) for item in items)
    require(pairs(left) == pairs(right), "baseline object/profile set differs")

def check_expected_producers(plan):
    expected = plan["expected_producers"]
    require(isinstance(expected, list) and expected and len(expected) == len(set(expected)),
            "invalid expected producers")
    require([p["id"] for p in plan["producers"]] == expected, "unknown/missing producer")
    baseline_producers = [p for p in plan["producers"] if p["kind"] == "baseline"]
    require(len(baseline_producers) == 1, "exactly one baseline producer required")

@io_operation
def context(plan, external_anchor_sha256=None, *, io=None):
    if plan['schema'] == SCHEMA:
        require(set(plan) == FIELDS, 'unknown legacy plan fields')
        require(external_anchor_sha256 is None, 'legacy v2 does not accept an anchor override')
        return {'source_count': 628, 'objects': 24, 'raw_profiles': 25, 'auxiliary_profiles': 1, 'files': 146, 'function_records': 5860, 'member_manifests': None, 'totals': None}
    from reviewed_anchor import PLAN_SCHEMA, bind_plan
    require(plan['schema'] == PLAN_SCHEMA and set(plan) == FIELDS | {'anchor'}, 'unknown plan schema/fields')
    anchor = bind_plan(plan, external_anchor_sha256, io=io)
    return {**anchor['expected'], 'member_manifests': anchor['workspace_manifests']}

@io_operation
def prepare_reviewed(anchor_path, external_anchor_sha256, *, io=None):
    from reviewed_anchor import COPIED_FIELDS, PLAN_SCHEMA, load_anchor
    record = {'path': str(Path(anchor_path).absolute()), 'sha256': external_anchor_sha256}
    anchor = load_anchor(record, external_anchor_sha256, io=io)
    capture = checked_json(anchor['baseline']['capture'], io=io)
    objects, profiles, auxiliary = captured_sets(capture, anchor['expected'])
    producer = {'id': 'mac-workspace-all-features', 'kind': 'baseline', 'objects': objects, 'profiles': profiles, 'auxiliary_profiles': auxiliary, 'profile_roots': sorted({str(Path(p['path']).parent) for p in profiles}), 'source_snapshot_sha256': anchor['source_snapshot']['sha256'], 'compiler': anchor['compiler'], 'evidence': anchor['baseline']['capture']}
    plan = {key: anchor[key] for key in COPIED_FIELDS}
    plan.update({'schema': PLAN_SCHEMA, 'anchor': record, 'expected_producers': [producer['id']], 'producers': [producer]})
    validate(plan, external_anchor_sha256, io=io)
    return plan

@io_operation
def validate(plan, external_anchor_sha256=None, *, io=None):
    expected = context(plan, external_anchor_sha256, io=io)
    require(plan['compiler'] == COMPILER, 'compiler identity differs')
    require(set(plan['tools']) == {'llvm_cov', 'llvm_profdata'}, 'unknown/missing tool')
    require(set(plan['tool_versions']) == set(plan['tools']), 'missing tool versions')
    for record in plan['tools'].values():
        check_artifact(record, io=io)
    snapshot = check_sources(plan, expected['source_count'], io=io)
    from source_scope import workspace_sources
    workspace_sources(plan, snapshot, expected['member_manifests'], io=io)
    capture = checked_json(plan['baseline']['capture'], io=io)
    baseline = checked_json(plan['baseline']['json'], io=io)
    data = document(baseline)
    require(baseline.get('cargo_llvm_cov', {}).get('manifest_path') == str(Path(plan['workspace']) / 'Cargo.toml'), 'baseline workspace differs')
    require(len(data['files']) == expected['files'] and len(data['functions']) == expected['function_records'], 'original Mac baseline file/function count differs')
    if plan['schema'] == SCHEMA:
        require(data['totals']['lines']['count'] == 10293 and data['totals']['lines']['covered'] == 10127, 'original Mac baseline differs')
    else:
        from reviewed_anchor import integer_totals
        require(integer_totals(data) == expected['totals'], 'reviewed baseline totals differ')
    require(plan['ignore_filename_regex'] == original_ignore(capture, plan['workspace'], expected), 'new/changed ignore policy')
    objects, profiles, auxiliary = captured_sets(capture, expected)
    check_expected_producers(plan)
    used_profiles = set()
    for producer in plan['producers']:
        require(set(producer) == PRODUCER_FIELDS, 'unknown producer fields')
        require(producer['kind'] in {'baseline', 'native'}, 'unknown producer kind')
        require(producer['source_snapshot_sha256'] == plan['source_snapshot']['sha256'] and producer['compiler'] == COMPILER, 'producer source/compiler differs')
        require(producer['objects'] and producer['profiles'], 'missing object/profile')
        paths = [str(check_artifact(record, io=io)) for record in producer['objects']]
        require(len(paths) == len(set(paths)), 'duplicate object path')
        check_profile_closure(producer, io=io)
        for record in producer['profiles']:
            require(record['path'] not in used_profiles, 'profile reused by multiple producers')
            used_profiles.add(record['path'])
        if producer['kind'] == 'baseline':
            _same_artifacts(producer['objects'], objects)
            _same_artifacts(producer['profiles'], profiles)
            _same_artifacts(producer['auxiliary_profiles'], auxiliary)
            require(producer['evidence'] == plan['baseline']['capture'], 'baseline evidence differs')
        else:
            from native_evidence import validate_native
            validate_native(producer, plan, io=io)
    return baseline
