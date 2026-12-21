"""push 前の完全検査から公開可能な UI 検査の要約だけを取り出す。"""
import argparse
import json
import platform
from pathlib import Path
import re
import subprocess
import time

from scripts.verification.records import digest, save_json, source_identity
from .mac_ui import AGE, MARKER, REPO, api, baselines, expected_payload, git

ROOT = Path(__file__).resolve().parents[2]


def verify_run(folder, root):
    run = json.loads((folder / 'run.json').read_bytes())
    phase, = run['phases']
    command, = run['plan']
    if (run['schema'] != 'kcu-verification-run-v1' or run['state'] != 'finished'
            or run['run_id'] != folder.name or run['root'] != str(root)
            or run['exit'] != 0 or run['command_exit'] != 0 or phase['exit'] != 0
            or phase['signals'] or phase['descendants_active'] or run.get('evidence_saved') is not True
            or command != phase['argv'] or command != ['just', command[1], '_release-verify']
            or not re.fullmatch(r'VERSION=v?\d+\.\d+\.\d+', command[1])
            or run['source_before'] != run['source_after'] or source_identity(root) != run['source_after']):
        raise ValueError('complete successful release-verify on this HEAD required')
    if git('status', '--porcelain', '--untracked-files=all'):
        raise ValueError('clean checkout required')
    return run['source_after']['head']


def hashes(folder, major):
    target = Path(json.loads((folder / 'run.json').read_bytes())['target']['path'])
    rows = json.loads((folder / 'target-evidence.json').read_bytes())
    images = {}
    for row in rows:
        path = Path(row['original'])
        if path.parent != target / 'harness-screenshots':
            continue
        saved = Path(row['saved'])
        if path.name in images or saved.is_symlink() or digest(saved) != row['sha256']:
            raise ValueError('screenshot evidence changed')
        images[path.name] = row['sha256']
    if images != baselines(major):
        raise ValueError('screenshot set differs from macOS references')
    return dict(log_sha256=digest(folder / 'phase-0.log'), run_sha256=digest(folder / 'run.json'),
                macos_major=major, images=images)


def record(folder, root):
    head = verify_run(folder, root)
    version = subprocess.check_output(['rustc', '--version'], text=True).split()[1]
    major = int(platform.mac_ver()[0].split('.')[0])
    tree = git('rev-parse', head + '^{tree}')
    data = dict(head=head, tree=tree, os=platform.system(), arch=platform.machine(),
                rust=version, completed=int(time.time()), **hashes(folder, major))
    save_json(folder / 'mac-ui.json', data)


def prepare(folder, number, pr):
    if (pr['number'] != number or pr['state'] != 'open'
            or any(pr[k]['repo']['full_name'] != REPO for k in ('head', 'base'))):
        raise ValueError('same-repository open PR required')
    head = verify_run(folder, ROOT)
    base = pr['base']['sha']
    git('merge-base', '--is-ancestor', base, head)
    if pr['head']['sha'] != head:
        raise ValueError('PR changed since measurement')
    data = json.loads((folder / 'mac-ui.json').read_bytes())
    completed = data['completed']
    if type(completed) is not int or not 0 <= time.time() - completed < AGE:
        raise ValueError('stale local result')
    expected = expected_payload(number, base, head, git('rev-parse', head + '^{tree}'))
    host = {k: expected[k] for k in ('head', 'tree', 'os', 'arch', 'rust')}
    if data != dict(host, completed=completed, **hashes(folder, data['macos_major'])):
        raise ValueError('incompatible host or changed receipt')
    return MARKER + json.dumps(dict(expected, **data), sort_keys=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', help='managed-runs の実行 ID')
    parser.add_argument('--pr', required=True, type=int)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    if not re.fullmatch('[0-9]+-[0-9]+', args.run) or args.pr <= 0:
        parser.error('positive PR number and run ID required')
    folder = ROOT / 'tmp/verification/managed-runs' / args.run
    body = prepare(folder, args.pr, api(f'pulls/{args.pr}'))
    if not args.publish:
        print(body)
        return
    response = subprocess.check_output([
        'gh', 'api', '--hostname', 'github.com', f'repos/{REPO}/issues/{args.pr}/comments',
        '--method', 'POST', '-f', 'body=' + body])
    reply = json.loads(response)
    if reply['body'] != body:
        raise ValueError('receipt changed in transit')
    print(reply['html_url'])


if __name__ == '__main__':
    main()
