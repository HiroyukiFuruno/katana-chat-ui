"""Pinned diagnostic official collection; formal admission remains a separate gate."""
from pathlib import Path
import sys
from common import require,checked_json,artifact,threshold
from semantic_ready import semantic_ready
from review_pins import PinnedReview,collect_pinned
from execution_authority import CodeAuthority
from commit_binding import bind_reviewed_candidate
from required import final_result
from collector import collect
from artifacts import check_sources,save_json
from safe_output import fresh_output
from io_paths import io_operation


@io_operation
def collect_checked(result,trusted_root,git_authority,output,*,io=None):
    threshold();require(sys.platform=='darwin','official final matrix collector must run on Mac')
    semantic=semantic_ready(result,trusted_root,git_authority,io=io)
    if 'producer_binding' in result:
        from mac_measurement import verify_complete_mac
        model=checked_json({'path':result['review_documents']['plan'],'sha256':result['external_pins']['plan']},io=io)
        primary=next(record for record in result['producer_binding']['producers'] if record['producer']=='mac-workspace-all-features')
        verify_complete_mac(model,primary,io=io)
    pins=result['external_pins'];documents=result['review_documents']
    frozen=PinnedReview(documents['review_receipt'],pins['review_receipt'],{name:pins[name] for name in ('anchor','source_snapshot','plan')},io=io)
    review=frozen.review;plan=checked_json(review['plan'],io=io);snapshot=checked_json(plan['source_snapshot'],io=io)
    capture=checked_json(plan['baseline']['capture'],io=io);run=checked_json(capture['run'],io=io);modes=checked_json(run['source_modes'],io=io)
    code=CodeAuthority(trusted_root,snapshot,modes)
    actual=fresh_output(io.physical(output),[io.physical(Path(plan['workspace'])/'tmp/coverage-required/collector')],
        frozen.protected()+[io.physical(Path(plan['workspace'])/name) for name in snapshot]+[git_authority.gitdir])
    measured=collect_pinned(frozen,lambda:collect(plan,output,review['plan'],pins['anchor'],io=io,trusted_code=code,git_authority=git_authority))
    final,status=final_result(measured,io=io)
    require(semantic_ready(result,trusted_root,git_authority,io=io)==semantic,'semantic/code/Git authority changed during official collection')
    if 'producer_binding' in result:verify_complete_mac(plan,primary,io=io)
    code.verify();git_authority.verify();frozen.verify()
    receipt={'schema':'coverage-checked-execution-v1','formal_admission':False,'required_gate_integrated':False,
        'exit':status,'official_json':measured['official_json'],'collector_result':artifact(output/'result.json',io=io),
        'authority':semantic,**final}
    # 数値gateのadmissionと、CI/release正式受入を混同しない。
    save_json(output/'checked-execution.json',receipt,io=io);return receipt,status
