"""Stricter required admission policy above the unchanged standalone collector."""
from pathlib import Path
import os
import re
from common import FIXTURE, LOCKS, MEMBERS, PRODUCERS, checked_json, require
from io_paths import io_operation
from artifacts import check_artifact
from capture import TRACE0, TRACE1, MAC_GATE
from plan import COMPILER
REVIEW_FIELDS = {'schema', 'candidate_head', 'scope', 'source_snapshot', 'anchor', 'plan', 'required_producers', 'draft_pr', 'reviews', 'base_head'}

def external_sha(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value), "external SHA required")
    return value

@io_operation
def review_receipt(path, digest, pins, *, io=None):
    review = checked_json({'path': str(Path(path).absolute()), 'sha256': external_sha(digest)}, io=io)
    require(set(review) == REVIEW_FIELDS and review['schema'] == 'root-coverage-review-v1', 'unknown Root review receipt')
    require(review['scope'] == 'workspace/all-features', 'review scope narrowed')
    require(review['required_producers'] == list(PRODUCERS), 'review producer policy differs')
    if review['candidate_head'] is None:
        require(os.environ.get('GITHUB_ACTIONS') != 'true', 'CI requires an exact committed candidate HEAD')
    else:
        require(isinstance(review['candidate_head'], str) and re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', review['candidate_head']), 'candidate HEAD absent')
    if review['draft_pr'] is None:
        require(os.environ.get('GITHUB_ACTIONS') != 'true', 'CI/release requires the Draft review association')
    else:
        require(isinstance(review['draft_pr'], str) and re.fullmatch('https://github\\.com/[^/]+/[^/]+/pull/[1-9][0-9]*', review['draft_pr']), 'bad Draft PR association')
    require(re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', review['base_head']), 'captured base HEAD absent')
    require(set(review['reviews']) == {'anchor', 'plan'}, 'both independent reviews required')
    for name in ('anchor', 'source_snapshot', 'plan'):
        require(review[name]['sha256'] == external_sha(pins[name]), 'external pin differs: ' + name)
        check_artifact(review[name], io=io)
    for record in review['reviews'].values():
        require(check_artifact(record, io=io).stat().st_size > 0, 'empty independent review evidence')
    return review

def required_scope(plan, snapshot, scope):
    require(plan["schema"] == "coverage-matrix-plan-v3", "legacy plan is not a required matrix")
    require(plan["compiler"] == COMPILER, "required compiler differs")
    require(plan["expected_producers"] == list(PRODUCERS), "Mac and fresh native are mandatory")
    require([(p["id"], p["kind"]) for p in plan["producers"]] ==
            [(PRODUCERS[0], "baseline"), (PRODUCERS[1], "native")], "missing/unknown required producer")
    require({name for name in snapshot if name.endswith("Cargo.lock")} == LOCKS, "all seven locks required")
    root = Path(plan["workspace"])
    require(set(scope["members"]) == {str(root / member) for member in MEMBERS}, "all original seven members required")
    require(FIXTURE in snapshot, "versioned fixture missing from reviewed source")
    for producer in plan["producers"]:
        require(producer["source_snapshot_sha256"] == plan["source_snapshot"]["sha256"], "producer source differs")

@io_operation
def fresh_mac(plan, review, *, io=None):
    capture = checked_json(plan['baseline']['capture'], io=io)
    require('run' in capture and 'reexport' in capture, 'fresh Mac execution/reexport evidence required')
    run = checked_json(capture['run'], io=io)
    require(run['schema'] == 'fresh-mac-coverage-run-v1' and run['base_head'] == review['base_head'] and (run['source_state'] == 'worktree'), 'Mac run/candidate differs')
    require(run['release_admission'] is False, 'capture must not self-authorize admission')
    require(run['source_snapshot'] == plan['source_snapshot'], 'Mac source binding differs')
    require(checked_json(run['source_after'], io=io) == checked_json(plan['source_snapshot'], io=io), 'Mac source changed')
    require(run['workspace_metadata'] == plan['workspace_metadata'], 'Mac metadata differs')
    check_artifact(run['cargo_llvm_cov_binary'], io=io)
    commands = run['commands']
    guard = [str(Path(plan['workspace']) / 'scripts/maintenance/cargo-guard'), 'run', '--', 'cargo']
    for name, flags, trace in (('trace0', TRACE0, '0'), ('trace1', TRACE1, '1')):
        item = commands[name]
        require(item['argv'] == guard + flags and type(item['exit']) is int and (item['exit'] == 0), 'required Mac execution differs')
        require(item['environment']['KCU_IME_STATE_TRACE'] == trace, 'required trace environment differs')
    require(commands['mac-gate']['argv'] == guard + MAC_GATE and type(commands['mac-gate']['exit']) is int and (commands['mac-gate']['exit'] in (0, 1)), 'original Mac gate evidence missing')
    for item in commands.values():
        for stream in ('stdout', 'stderr'):
            check_artifact(item[stream], io=io)
    repeated = checked_json(capture['reexport'], io=io)
    require(repeated['exit'] == 0 and (not check_artifact(repeated['stderr'], io=io).read_bytes()), 'Mac official reexport failed/diagnostic')
    from coverage_data import same_measurement
    same_measurement(checked_json(plan['baseline']['json'], io=io), checked_json(repeated['stdout'], io=io))

@io_operation
def fresh_native(plan, snapshot, review, *, io=None):
    producer = plan['producers'][1]
    run = checked_json(producer['evidence'][0], io=io)
    links = {Path(record['path']).name: record for record in run['evidence']}
    require('floem-surface.json' in links, 'native fixture is not SHA-linked')
    require(links['floem-surface.json']['sha256'] == snapshot[FIXTURE], 'native fixture differs from reviewed source')
    check_artifact(links['floem-surface.json'], io=io)
    builds = checked_json(links['build-results.json'], io=io)
    from native_roles import validate_build_roles
    validate_build_roles(builds)
    for name in ('source-before.json', 'source-after.json'):
        identity = checked_json(links[name], io=io)
        require(identity['git_head'] in {review['base_head'], review['candidate_head']}, 'native HEAD is neither measured base nor committed candidate')
        for relative, digest in identity['native_test_infra'].items():
            require(snapshot.get(relative) == digest, 'native infra is outside reviewed source: ' + relative)
        require(identity['native_test_infra'].get(FIXTURE) == snapshot[FIXTURE], 'native fixture infra binding missing')

@io_operation
def bind_review(plan, anchor, review, root, *, io=None):
    require(plan['workspace'] == str(io.canonical(root)), 'admission must run in the canonical Mac checkout')
    require(plan['anchor'] == review['anchor'] and plan['source_snapshot'] == review['source_snapshot'], 'review/plan identity differs')
    require(anchor['review_evidence'] == review['reviews']['anchor'], 'anchor review evidence differs')
