"""Own a complete verification run until its last phase and saved evidence."""
import argparse
import os
import re
from pathlib import Path
import subprocess
import sys
import time

from .plans import KINDS, capacity, commands
from .processes import run_phase
from .records import preserve, save_json, source_identity
from .resources import cleanup, exclusive, target_resource

ROOT = Path(__file__).resolve().parents[2]


def report_failure(output, state):
    for key in ('execution_error', 'cleanup_error'):
        if key in state:
            print(f'{key}: {state[key]}', file=sys.stderr)
    if not state['phases']:
        return
    log = output / f"phase-{len(state['phases']) - 1}.log"
    if not log.is_file() or log.is_symlink():
        return
    with log.open('rb') as stream:
        stream.seek(max(0, os.fstat(stream.fileno()).st_size - 8192))
        tail = stream.read(8192).decode(errors='replace')
    for line in tail.splitlines()[-30:]:
        print('verification | ' + line.replace('::', ': :').replace('##[', '# #['), file=sys.stderr)


def execute(root, plan, environment):
    source = source_identity(root)
    run_id = str(time.time_ns()) + '-' + str(os.getpid())
    output = root / 'tmp/verification/managed-runs' / run_id
    output.mkdir(parents=True, exist_ok=False)
    resource = target_resource(root, run_id, environment.get('CARGO_TARGET_DIR'))
    target = Path(resource['path'])
    temporary = target / '.verification-tmp'
    temporary.mkdir(exist_ok=True)
    env = dict(environment, CARGO_TARGET_DIR=str(target), TMPDIR=str(temporary))
    prior_receipts = ()
    if not resource['owned'] and not any(key in environment for key in ('CI', 'GITHUB_ACTIONS', 'GITHUB_EVENT_NAME')):
        prior_receipts = tuple(filter(None, environment.get('KCU_VERIFY_PRIOR_RECEIPTS', '').split(os.pathsep)))
    state = {'schema': 'kcu-verification-run-v1', 'run_id': run_id, 'root': str(root),
             'source_before': source, 'target': resource, 'plan': plan,
             'phases': [], 'state': 'running'}
    save_json(output / 'run.json', state)
    code = 0
    live = False
    try:
        for index, command in enumerate(plan):
            space = capacity(root, environment.get('KCU_VERIFY_FREE_FLOOR_GIB', '25'))
            live = True
            record = run_phase(command, root, env, output / ('phase-' + str(index) + '.log'))
            record['capacity_before'] = space
            state['phases'].append(record)
            save_json(output / 'run.json', state)
            code = record['exit']
            live = record['descendants_active']
            if code or live or record['signals']:
                code = code or 3
                break
        state['source_after'] = source_identity(root)
        if state['source_after'] != source:
            raise RuntimeError('verification source HEAD/manifest/locks changed')
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        state['execution_error'] = str(error)
        code = 2
    state['command_exit'] = code
    state['state'] = 'finalizing'

    def save_evidence():
        preserve(target, output, prior_receipts)
        state['evidence_saved'] = True
        save_json(output / 'run.json', state)

    try:
        save_json(output / 'run.json', state)
        if live:
            raise RuntimeError('verification descendants remain active; retaining target')
        state['cleanup'] = cleanup(root, resource, save_evidence)
        state['state'] = 'finished'
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        state['cleanup_error'] = str(error)
        state['state'] = 'retained'
        code = code or 3
    state['exit'] = code
    try:
        save_json(output / 'run.json', state)
    except OSError as error:
        print('verification final receipt failed; command exit=' + str(code) + ': ' + str(error),
              file=sys.stderr)
        return code or 3
    print(str(output / 'run.json'), flush=True)
    if (not code and sys.platform == 'darwin' and environment.get('KCU_COVERAGE_REQUIRE_CLEAN_HEAD') == '1'
            and plan[0][-1] == '_release-verify'):
        from scripts.hooks.mac_receipt import record
        try:
            record(output, root)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            print(f'Mac UI receipt creation failed: {error}', file=sys.stderr)
            return 3
    if code and environment.get('GITHUB_ACTIONS') == 'true':
        try:
            report_failure(output, state)
        except OSError as error:
            print(f'verification log unavailable: {error}', file=sys.stderr)
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kind', choices=KINDS, required=True)
    parser.add_argument('--version', required=True)
    args = parser.parse_args(argv)
    if not re.fullmatch(r'v?\d+\.\d+\.\d+', args.version):
        parser.error('one stable release version is required')
    with exclusive(ROOT / 'tmp/maintenance/verification-run.lock', ROOT):
        return execute(ROOT, commands(args.kind, args.version), dict(os.environ))


if __name__ == '__main__':
    result = main()
    raise SystemExit(128 - result if result < 0 else result)
