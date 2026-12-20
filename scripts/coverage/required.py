"""Formal entry stays closed until transport and canonical I/O have live acceptance."""
import argparse
from pathlib import Path
import sys
import uuid
from common import artifact, checked_json, require, save_json, threshold
from io_paths import io_operation
from artifacts import InvalidEvidence, check_sources
from collector import collect
from coverage_data import strict_gate
from plan import validate
from reviewed_anchor import load_anchor
from source_scope import workspace_sources
from commit_binding import bind_reviewed_candidate
from review_pins import PinnedReview, collect_pinned
from safe_output import fresh_output
from required_policy import bind_review, external_sha, fresh_mac, fresh_native, required_scope, review_receipt
ROOT = Path(__file__).resolve().parents[2]

def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('review-receipt', 'review-sha256', 'anchor-sha256', 'source-sha256', 'plan-sha256'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--output')
    parser.add_argument('--io-bindings')
    parser.add_argument('--io-bindings-sha256')
    return parser.parse_args(argv)

@io_operation
def verify_candidate(args, root=ROOT, *, io=None):
    threshold()
    import os
    require(os.environ.get('GITHUB_ACTIONS') != 'true', 'local preview is not a CI/release admission path')
    require(sys.platform == 'darwin', 'required final collector must run on Mac')
    pins = {'anchor': args.anchor_sha256, 'source_snapshot': args.source_sha256, 'plan': args.plan_sha256}
    frozen = PinnedReview(args.review_receipt, args.review_sha256, pins, io=io)
    review = frozen.review
    plan = checked_json(review['plan'], io=io)
    require(plan.get('schema') == 'coverage-matrix-plan-v3', 'required admission refuses legacy plan')
    anchor = load_anchor(review['anchor'], external_sha(args.anchor_sha256), io=io)
    bind_review(plan, anchor, review, root, io=io)
    validate(plan, args.anchor_sha256, io=io)
    snapshot = check_sources(plan, anchor['expected']['source_count'], io=io)
    scope = workspace_sources(plan, snapshot, anchor['workspace_manifests'], io=io)
    required_scope(plan, snapshot, scope)
    fresh_mac(plan, review, io=io)
    fresh_native(plan, snapshot, review, io=io)
    capture_record = checked_json(plan['baseline']['capture'], io=io)
    mac_run = checked_json(capture_record['run'], io=io)
    measured_modes = checked_json(mac_run['source_modes'], io=io)
    committed = bind_reviewed_candidate(io.canonical(root), review, snapshot, measured_modes, io=io)
    requested = args.output or io.canonical(root) / 'tmp/coverage-required/preview' / uuid.uuid4().hex
    protected = frozen.protected() + [io.physical(io.canonical(root) / name) for name in snapshot] + [root / '.git']
    protected += [io.physical(value) for producer in plan['producers'] for value in producer['profile_roots']]
    output = fresh_output(io.physical(requested), [root / 'tmp'], protected)
    output.mkdir(parents=True, exist_ok=False)
    output = io.canonical(output)
    result = collect_pinned(frozen, lambda: collect(plan, output / 'collector', review['plan'], args.anchor_sha256, io=io))
    final, status = final_result(result, io=io)
    require(bind_reviewed_candidate(io.canonical(root), review, snapshot, measured_modes, io=io) == committed, 'candidate context changed during official collection')
    validate(plan, args.anchor_sha256, io=io)
    fresh_mac(plan, review, io=io)
    fresh_native(plan, snapshot, review, io=io)
    frozen.verify()
    receipt = {'schema': 'coverage-required-preview-v2', 'required_gate_integrated': False, 'formal_admission': False, 'candidate_head': review['candidate_head'], 'base_head': review['base_head'], 'candidate_binding': committed, 'release_admission': False, 'committed_candidate_coverage': committed['context'] == 'committed-candidate' and final['admission'], 'review_receipt': dict(frozen.receipt), 'draft_pr': review['draft_pr'], 'anchor': review['anchor'], 'plan': review['plan'], 'source_snapshot': review['source_snapshot'], 'required_producers': review['required_producers'], 'collector_result': artifact(output / 'collector/result.json', io=io), 'official_json': result['official_json'], 'exit': status, **final}
    require(bind_reviewed_candidate(io.canonical(root), review, snapshot, measured_modes, io=io) == committed, 'candidate changed during final evidence validation')
    frozen.verify()
    save_json(output / 'preview-result.json', receipt, io=io)
    return status

@io_operation
def final_result(result, *, io=None):
    final = strict_gate(checked_json(result['official_json'], io=io))
    require(all((final[key] == result[key] for key in final)), 'required/collector official JSON differs')
    status = 0 if final['admission'] else 1
    require(type(result['exit']) is int and result['exit'] == status, 'collector exit/result differs')
    return (final, status)

def admit(args, root=ROOT):
    require(False, "formal matrix admission unavailable: GitHub transport and canonical I/O acceptance not connected")

def main(argv=None):
    threshold()
    return admit(arguments(argv))
if __name__ == '__main__':
    try:
        sys.exit(main())
    except (InvalidEvidence, OSError, ValueError, KeyError, TypeError, IndexError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
