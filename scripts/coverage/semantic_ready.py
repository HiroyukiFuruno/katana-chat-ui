"""Required semantic and execution authorities for the real transport-ready entry."""
from pathlib import Path
from common import require,checked_json
from artifacts import check_sources
from reviewed_anchor import load_anchor,bind_plan
from source_scope import workspace_sources
from required_policy import required_scope,fresh_mac,fresh_native
from plan import validate
from review_pins import PinnedReview
from execution_authority import CodeAuthority,GitAuthority
from commit_binding import bind_reviewed_candidate
from io_paths import io_operation


@io_operation
def semantic_ready(result,trusted_root,git_authority,*,io=None):
    require(isinstance(git_authority,GitAuthority),'explicit readonly candidate Git authority required')
    pins=result['external_pins'];documents=result['review_documents']
    frozen=PinnedReview(documents['review_receipt'],pins['review_receipt'],
        {name:pins[name] for name in ('anchor','source_snapshot','plan')},io=io)
    review=frozen.review;plan=checked_json(review['plan'],io=io)
    require(plan['schema']=='coverage-matrix-plan-v3','semantic entry refuses legacy plan')
    anchor=load_anchor(review['anchor'],pins['anchor'],io=io)
    require(bind_plan(plan,pins['anchor'],io=io)==anchor,'Root plan anchor differs')
    snapshot=check_sources(plan,anchor['expected']['source_count'],io=io)
    scope=workspace_sources(plan,snapshot,anchor['workspace_manifests'],io=io)
    required_scope(plan,snapshot,scope)
    validate(plan,pins['anchor'],io=io)
    fresh_mac(plan,review,io=io);fresh_native(plan,snapshot,review,io=io)
    capture=checked_json(plan['baseline']['capture'],io=io)
    require('run' in capture,'fresh Mac run/modes are required at semantic entry')
    run=checked_json(capture['run'],io=io);modes=checked_json(run['source_modes'],io=io)
    code=CodeAuthority(trusted_root,snapshot,modes)
    candidate=bind_reviewed_candidate(Path(plan['workspace']),review,snapshot,modes,io=io,git_authority=git_authority)
    frozen.verify();code.verify();git_authority.verify()
    require(check_sources(plan,anchor['expected']['source_count'],io=io)==snapshot,'source changed during semantic authority binding')
    return {'schema':'coverage-semantic-ready-v1','candidate':candidate,'scope':scope,'code_authority':code.records,
            'external_pins':dict(pins),'formal_admission':False}
