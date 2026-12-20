#!/usr/bin/env python3
"""V8 real entry: transport + semantics + trusted code + readonly Git authority."""
import argparse
import json
import os
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts/coverage'),str(ROOT/'scripts/coverage/matrix')]
from common import require,InvalidEvidence,checked_json
from transport_v6 import fetch_complete,materialize_complete,verified_inputs
from v8_binding import verify_v8_complete_transport
from v7_binding import verify_native_bootstrap_link
from semantic_ready import semantic_ready
from execution_authority import GitAuthority,CodeAuthority
from io_paths import load_io,canonical_path
from directory_io import existing_directory


def prepare_ready(client,comment_id,head,staging,output,workspace,candidate_checkout,*,git_authority=None,trusted_root=None):
    require(candidate_checkout is not None,'explicit candidate checkout authority required')
    authority=GitAuthority(candidate_checkout,head) if git_authority is None else git_authority
    require(isinstance(authority,GitAuthority),'candidate Git authority object differs')
    require(authority.checkout==canonical_path(candidate_checkout) and authority.candidate_head==head,'candidate authority locator differs')
    before=verified_inputs(client,comment_id,head,staging,workspace,verify_binding=verify_v8_complete_transport)
    result=materialize_complete(client,comment_id,head,staging,output,workspace,
        verify_binding=verify_v8_complete_transport,publish_ready=False)
    io=load_io(result['bindings_path'],result['bindings_sha256'])
    plan=checked_json({'path':result['review_documents']['plan'],'sha256':result['external_pins']['plan']},io=io)
    snapshot=checked_json(plan['source_snapshot'],io=io)
    capture=checked_json(plan['baseline']['capture'],io=io)
    run=checked_json(capture['run'],io=io)
    code=CodeAuthority(workspace if trusted_root is None else trusted_root,snapshot,checked_json(run['source_modes'],io=io))
    semantic=semantic_ready(result,workspace if trusted_root is None else trusted_root,authority,io=io)
    from mac_measurement import verify_complete_mac
    mac=next(record for record in before[0]['producers'] if record['producer']=='mac-workspace-all-features')
    measurement=verify_complete_mac(plan,mac,io=io)
    bootstrap_link=verify_native_bootstrap_link(plan,before[0],io=io)
    require(verified_inputs(client,comment_id,head,staging,workspace,verify_binding=verify_v8_complete_transport)==before,
            'Root metadata/pins/staged inputs changed during authority validation')
    code.verify();authority.verify();io.verify_pin()
    result.update(complete_mac_measurement=measurement,producer_binding=before[0],semantic_authority=semantic,native_bootstrap_receipt=bootstrap_link,formal_admission=False)
    with existing_directory(canonical_path(output)) as target:target.write_json('transport-ready.json',result)
    return result,io,authority


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--comment-id',type=int,required=True);parser.add_argument('--head',required=True)
    parser.add_argument('--staging',required=True);parser.add_argument('--materialized',required=True)
    parser.add_argument('--candidate-checkout',required=True);parser.add_argument('--collect-output');parser.add_argument('--collect',action='store_true')
    args=parser.parse_args(argv)
    from github_binding import GitHubReadClient
    client=GitHubReadClient(os.environ.get('GH_TOKEN'))
    fetch_complete(client,args.comment_id,args.head,args.staging,ROOT,verify_binding=verify_v8_complete_transport)
    result,io,authority=prepare_ready(client,args.comment_id,args.head,args.staging,args.materialized,ROOT,args.candidate_checkout)
    if args.collect or args.collect_output:
        from admission_execution import collect_checked
        plan=checked_json({'path':result['review_documents']['plan'],'sha256':result['external_pins']['plan']},io=io)
        tag=os.environ.get('GITHUB_RUN_ID','')+'-'+os.environ.get('GITHUB_RUN_ATTEMPT','')
        if not args.collect_output:
            import re
            require(re.fullmatch('[1-9][0-9]*-[1-9][0-9]*',tag),'default collection output requires actual workflow run/attempt')
        output=canonical_path(args.collect_output) if args.collect_output else Path(plan['workspace'])/'tmp/coverage-required/collector'/tag
        receipt,status=collect_checked(result,ROOT,authority,output,io=io)
        print(json.dumps(receipt,sort_keys=True));return status
    print(json.dumps(result,sort_keys=True));return 0

if __name__=='__main__':
    try:sys.exit(main())
    except (InvalidEvidence,OSError,ValueError,KeyError,TypeError) as error:
        print(str(error),file=sys.stderr);sys.exit(2)
