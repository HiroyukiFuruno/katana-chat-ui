#!/usr/bin/env python3
"""Exact-candidate native workflow bootstrap -> isolated native CLI -> bundle."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts/coverage'),str(ROOT/'scripts/coverage/matrix')]
from common import require,InvalidEvidence,artifact,checked_json
from github_binding import GitHubReadClient,REPOSITORY
from native_bootstrap import stage_bootstrap,install_bootstrap,verify_bootstrap
from execution_authority import GitAuthority
from directory_io import existing_directory
from io_paths import load_io,canonical_path
from package_bundle import producer_catalog,stage_catalog
from safe_bundle import validate_context


def execute(argv,workspace):
    environment={key:value for key,value in os.environ.items() if not key.startswith('GIT_')}
    environment.update(GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='/dev/null',GIT_CONFIG_SYSTEM='/dev/null',GIT_NO_REPLACE_OBJECTS='1')
    result=subprocess.run(argv,cwd=workspace,env=environment,check=False)
    require(result.returncode==0,'native workflow command failed')


def run_job(client,head,comment_id,workspace,runner_temp):
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch'
        and os.environ.get('GITHUB_REPOSITORY')==REPOSITORY and os.environ.get('GITHUB_JOB')=='native'
        and os.environ.get('GITHUB_SHA')==head,'native job requires exact GitHub dispatch candidate context')
    workspace=canonical_path(workspace);runner_temp=canonical_path(runner_temp)
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch'
        and os.environ.get('GITHUB_REPOSITORY')==REPOSITORY and os.environ.get('GITHUB_SHA')==head
        and os.environ.get('GITHUB_JOB')=='native','native bootstrap requires exact Actions dispatch context')
    run_id=int(os.environ['GITHUB_RUN_ID']);attempt=int(os.environ['GITHUB_RUN_ATTEMPT'])
    require(run_id>0 and attempt>0,'native run/attempt absent')
    tag=str(run_id)+'-'+str(attempt)
    staging=workspace/'tmp/coverage-required/native-bootstrap'/tag
    binding,restored=stage_bootstrap(client,comment_id,head,staging,workspace)
    authority=GitAuthority(workspace,head)
    ready=install_bootstrap(client,binding,restored,staging,workspace,runner_temp/'kcu-native-bootstrap'/tag,runner_temp,authority,trusted_root=ROOT)
    io=load_io(ready['io_bindings'],ready['io_bindings_sha256'])
    logical=Path(binding['canonical_workspace']);out=logical/'tmp/coverage-required/native'/tag
    from native_image import build_image
    image,receipt=build_image(workspace,staging,ready['source_snapshot'])
    image_record=artifact(io.canonical(receipt),io=io)
    authority.verify();require(verify_bootstrap(client,comment_id,head)==binding,'bootstrap pins changed before native execution')
    execute([sys.executable,'-B',str(workspace/'scripts/coverage/native/run.py'),str(out),
        '--source-snapshot',ready['source_snapshot']['path'],'--source-snapshot-sha256',ready['source_snapshot']['sha256'],
        '--reviewed-anchor',ready['reviewed_anchor']['path'],'--reviewed-anchor-sha256',ready['reviewed_anchor']['sha256'],
        '--canonical-cargo',binding['canonical_cargo'],'--io-bindings',ready['io_bindings'],
        '--io-bindings-sha256',ready['io_bindings_sha256'],'--image-id',image,
        '--image-receipt',image_record['path'],'--image-receipt-sha256',image_record['sha256'],
        '--cohort-id',tag],workspace)
    authority.verify();require(verify_bootstrap(client,comment_id,head)==binding,'bootstrap pins changed during native execution')
    physical=io.physical(out)
    with existing_directory(physical) as directory:directory.write_json('bootstrap-receipt.json',ready)
    # bootstrap receiptを既存run manifestへSHAで結び、producer側参照も更新する。
    from artifacts import save_json
    manifest_path=out/'run-manifest.json';manifest=checked_json(artifact(manifest_path,io=io),io=io)
    manifest['evidence'].append(artifact(out/'bootstrap-receipt.json',io=io));save_json(out/'bound-run-manifest.json',manifest,io=io)
    producer=checked_json(artifact(out/'producer.json',io=io),io=io)
    producer['evidence']=[artifact(out/'bound-run-manifest.json',io=io)];save_json(out/'bound-producer.json',producer,io=io)
    catalog,source_sha,base_head=producer_catalog('native',out,logical,io=io)
    require(base_head==head and source_sha==binding['pins']['source_snapshot'],'native measured source/head differs from bootstrap')
    context={'producer':'native','repository':REPOSITORY,'candidate_head':head,'run_id':run_id,
        'run_attempt':attempt,'job_key':'native','source_snapshot_sha256':source_sha};validate_context(context)
    result=stage_catalog(catalog,context,workspace/'tmp/coverage-required/bundles'/('native-'+tag),
        workspace/'tmp/coverage-required/bundles',[physical],io=io,trusted_root=workspace)
    authority.verify();require(verify_bootstrap(client,comment_id,head)==binding,'bootstrap pins changed during native packaging')
    result.update(native_producer=artifact(out/'bound-producer.json',io=io),bootstrap_receipt=artifact(out/'bootstrap-receipt.json',io=io))
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--head',required=True);parser.add_argument('--bootstrap-comment-id',type=int,required=True)
    parser.add_argument('--runner-temp',required=True);args=parser.parse_args(argv)
    print(json.dumps(run_job(GitHubReadClient(os.environ.get('GH_TOKEN')),args.head,args.bootstrap_comment_id,ROOT,args.runner_temp),sort_keys=True));return 0

if __name__=='__main__':
    try:sys.exit(main())
    except (InvalidEvidence,OSError,ValueError,KeyError,TypeError) as error:
        print(str(error),file=sys.stderr);sys.exit(2)
