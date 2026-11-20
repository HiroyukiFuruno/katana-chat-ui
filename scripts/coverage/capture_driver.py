#!/usr/bin/env python3
"""Preserve capture.py's actual process exit; never turn threshold1 into success."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts/coverage'),str(ROOT/'scripts/coverage/matrix')]
from common import require,artifact,save_json,head
from directory_io import fresh_directory
from safe_output import fresh_output


def context(root,source_sha=None):
    from github_binding import REPOSITORY
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='pull_request'
        and os.environ.get('GITHUB_REPOSITORY')==REPOSITORY and os.environ.get('GITHUB_JOB')=='mac-workspace-all-features','Mac capture requires actual PR producer context')
    return {'producer':'mac-workspace-all-features','repository':REPOSITORY,'candidate_head':head(root),
        'run_id':int(os.environ['GITHUB_RUN_ID']),'run_attempt':int(os.environ['GITHUB_RUN_ATTEMPT']),
        'job_key':'mac-workspace-all-features'}


def run_capture(output,root=ROOT):
    output=fresh_output(output,[root/'tmp/coverage-required'],[root/name for name in ('scripts','crates','tools','.git')])
    identity=context(root)
    with fresh_directory(root,output) as directory:
        argv=[sys.executable,'-B',str(root/'scripts/coverage/capture.py'),'--output',str(output/'measurement')]
        with directory.create_file('capture.stdout') as stdout,directory.create_file('capture.stderr') as stderr:
            result=subprocess.run(argv,cwd=root,stdout=stdout,stderr=stderr,check=False)
        require(type(result.returncode) is int,'capture process exit absent')
        record={'schema':'fresh-mac-capture-invocation-v1','argv':argv,'exit':result.returncode,
            'stdout':artifact(output/'capture.stdout'),'stderr':artifact(output/'capture.stderr'),
            'measurement_output':str(output/'measurement'),'context':identity}
        directory.write_json('capture-invocation.json',record)
        return result.returncode


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True)
    return run_capture(Path(parser.parse_args(argv).output))
if __name__=='__main__':sys.exit(main())
