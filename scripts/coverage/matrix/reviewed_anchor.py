"""Validate a caller-pinned baseline anchor; never create or approve one."""
from io_paths import io_operation
from pathlib import Path
import re
from artifacts import check_artifact, checked_json, require
from coverage_data import document
SCHEMA = 'coverage-matrix-anchor-v1'
PLAN_SCHEMA = 'coverage-matrix-plan-v3'
COPIED_FIELDS = {'workspace', 'workspace_metadata', 'source_snapshot', 'baseline', 'compiler', 'tools', 'tool_versions', 'ignore_filename_regex'}
FIELDS = COPIED_FIELDS | {'schema', 'workspace_manifest', 'workspace_manifests', 'expected', 'review_evidence', 'evidence', 'scope'}
COUNT_FIELDS = {'source_count', 'objects', 'raw_profiles', 'auxiliary_profiles', 'files', 'function_records'}

def integer_totals(data):
    return {kind: {field: values[field] for field in ("count", "covered")}
            for kind, values in data["totals"].items()}

@io_operation
def load_anchor(record, external_sha256, *, io=None):
    require(isinstance(external_sha256, str) and re.fullmatch('[0-9a-f]{64}', external_sha256) is not None, 'external reviewed anchor SHA is required')
    require(record['sha256'] == external_sha256, 'external anchor SHA mismatch')
    anchor = checked_json(record, io=io)
    require(set(anchor) == FIELDS and anchor['schema'] == SCHEMA, 'unknown anchor schema/fields')
    require(anchor['scope'] == 'workspace/all-features', 'anchor narrows required scope')
    expected = anchor['expected']
    require(set(expected) == COUNT_FIELDS | {'totals'}, 'incomplete anchor expectations')
    require(all((type(expected[key]) is int and expected[key] > 0 for key in COUNT_FIELDS)), 'anchor counts must be reviewed positive integers')
    require(expected['auxiliary_profiles'] == 1, 'exactly one original indexed profile required')
    require(set(anchor['baseline']) == {'capture', 'json'}, 'invalid anchor baseline')
    require(check_artifact(anchor['review_evidence'], io=io).stat().st_size > 0, 'empty Root review evidence')
    require(isinstance(anchor['evidence'], list) and anchor['evidence'], 'missing baseline run/review evidence')
    for item in anchor['evidence']:
        check_artifact(item, io=io)
    require(set(anchor['tools']) == {'llvm_cov', 'llvm_profdata'} and set(anchor['tool_versions']) == set(anchor['tools']), 'invalid anchor tools')
    for item in anchor['tools'].values():
        check_artifact(item, io=io)
    snapshot = checked_json(anchor['source_snapshot'], io=io)
    require(len(snapshot) == expected['source_count'], 'anchor source count differs')
    root = Path(anchor['workspace'])
    require(root.is_absolute(), 'anchor workspace must be absolute')
    check_artifact(anchor['workspace_manifest'], io=io)
    root_manifest = Path(anchor['workspace_manifest']['path'])
    require(root_manifest == root / 'Cargo.toml' and snapshot.get('Cargo.toml') == anchor['workspace_manifest']['sha256'], 'anchor workspace manifest differs from snapshot')
    require(isinstance(anchor['workspace_manifests'], list) and anchor['workspace_manifests'], 'missing workspace member manifests')
    members = []
    for item in anchor['workspace_manifests']:
        check_artifact(item, io=io)
        path = Path(item['path'])
        require(path.is_relative_to(root) and snapshot.get(str(path.relative_to(root))) == item['sha256'], 'anchor member manifest differs from snapshot')
        members.append(str(path))
    require(len(members) == len(set(members)), 'duplicate anchor member manifest')
    checked_json(anchor['workspace_metadata'], io=io)
    capture = checked_json(anchor['baseline']['capture'], io=io)
    if 'source_snapshot' in capture:
        require(capture['source_snapshot'] == anchor['source_snapshot']['path'], 'capture source snapshot differs from anchor')
    baseline = checked_json(anchor['baseline']['json'], io=io)
    data = document(baseline)
    require(len(data['files']) == expected['files'] and len(data['functions']) == expected['function_records'], 'anchor file/function expectations differ')
    totals = expected['totals']
    require(isinstance(totals, dict) and set(totals) == set(data['totals']), 'missing anchor summary kinds')
    for values in totals.values():
        require(isinstance(values, dict) and set(values) == {'count', 'covered'} and all((type(v) is int and v >= 0 for v in values.values())) and (values['covered'] <= values['count']), 'invalid anchor integer totals')
    require(integer_totals(data) == totals, 'anchor integer totals differ')
    from plan import captured_sets, original_ignore
    objects, profiles, auxiliary = captured_sets(capture, expected)
    for item in objects + profiles + auxiliary:
        check_artifact(item, io=io)
    require(original_ignore(capture, str(root), expected) == anchor['ignore_filename_regex'], 'anchor ignore differs from original capture')
    return anchor

@io_operation
def bind_plan(plan, external_sha256, *, io=None):
    anchor = load_anchor(plan['anchor'], external_sha256, io=io)
    require(all((plan[key] == anchor[key] for key in COPIED_FIELDS)), 'plan and reviewed anchor identity differ')
    return anchor
