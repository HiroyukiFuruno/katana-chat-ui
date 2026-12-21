"""画像検査の最後の利用まで一時volumeを所有し、保存後に回収する。"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts/coverage'), str(ROOT/'scripts/coverage/matrix')]
from common import snapshot
from native_stages import execution_paths
from scripts.coverage.native.volumes import owned_volumes
from scripts.screenshot.linux.matrix import HOSTS, SCENARIOS
from scripts.verification.durable import persist_tree
from scripts.verification import matrix_cache
from scripts.verification.matrix_export import verify_saved
from scripts.verification.plans import capacity
from scripts.verification.processes import interruptible, run_phase
from scripts.verification.records import save_json, source_identity

IMAGE = 'kcu-screenshot-linux-arm64:local'


class PhaseFailure(RuntimeError):
    def __init__(self, record):
        self.code = record['exit'] or 3
        super().__init__('native matrix phase failed: ' + str(record['argv']))


def export_argv(output, image, paths, mode, partial):
    destination = '/artifacts/native-target/' + paths['cohort']
    return ['docker', 'run', '--rm', '--pull', 'never', '--network', 'none',
            '--platform', 'linux/arm64', '--cpus', '2', '--memory', '2g',
            '--mount', 'type=bind,src='+str(ROOT)+',dst=/workspace,readonly',
            '--mount', 'type=bind,src='+str(output)+',dst=/artifacts',
            '--mount', 'type=volume,src='+paths['target_volume']+',dst=/target,readonly',
            *(['--user', f'{os.getuid()}:{os.getgid()}'] if sys.platform == 'linux' else []),
            image, 'python3', '-B', '/workspace/scripts/verification/matrix_export.py',
            '--target', '/target', '--output', destination, '--mode', mode,
            *(['--partial'] if partial else [])]


def check_argv(output, image, paths, mode, archive=None):
    return ['docker', 'run', '--rm', '--init', '--platform', 'linux/arm64',
            '--cpus', '3', '--memory', '4g', '--pids-limit', '512',
            '--mount', 'type=bind,src='+str(ROOT)+',dst=/workspace,readonly',
            '--mount', 'type=bind,src='+str(output)+',dst=/artifacts',
            '--mount', 'type=volume,src='+paths['target_volume']+',dst=/target',
            '--mount', 'type=volume,src='+paths['cargo_volume']+',dst=/usr/local/cargo/registry',
            '--workdir', '/workspace', '--env', 'CARGO_TARGET_DIR=/target',
            '--env', 'CARGO_INCREMENTAL=0', '--env', 'CARGO_PROFILE_DEV_DEBUG=0',
            '--env', 'CARGO_BUILD_JOBS=3', '--env', 'RUSTFLAGS=-D warnings',
            '--env', 'PYTHONDONTWRITEBYTECODE=1',
            *(matrix_cache.options(archive) if archive else []), image,
            *(['bash', 'scripts/verification/cached-matrix.sh'] if archive else []),
            'bash', 'scripts/screenshot/linux/run-checks.sh', mode]


def prepare_image_directories(output):
    # Linux の bind mount では、画像を削除するランナーが親ディレクトリを所有する必要がある。
    for name in sorted(SCENARIOS):
        scenario = output / name
        scenario.mkdir()
        for host in HOSTS:
            (scenario / host).mkdir()


def execute(mode, output):
    output = output.resolve()
    cohort = str(time.time_ns()) + '-' + str(os.getpid())
    lifecycle = output/('lifecycle-' + cohort)
    lifecycle.mkdir()
    before = {'identity': source_identity(ROOT), 'files': snapshot(ROOT)}
    state = {'schema': 'kcu-matrix-lifecycle-v1', 'mode': mode, 'source_before': before,
             'cohort': cohort, 'phases': []}
    save_json(lifecycle/'started.json', {'source': before, 'mode': mode})
    exported = False
    export_attempted = False

    def run(label, command, log=None):
        record = run_phase(command, ROOT, dict(os.environ), log or lifecycle/(label+'.log'))
        state['phases'].append(record)
        save_json(lifecycle/(label+'.json'), record)
        if record['exit'] or record['descendants_active'] or record['signals']:
            raise PhaseFailure(record)

    code = 0
    try:
        capacity(ROOT, os.environ.get('KCU_VERIFY_FREE_FLOOR_GIB', '25'))
        run('build-image', ['docker', 'build', '--platform', 'linux/arm64',
            '--file', str(ROOT/'scripts/screenshot/linux/Dockerfile'),
            '--tag', IMAGE, str(ROOT/'scripts/screenshot/linux')], output/'docker-build.log')
        run('inspect-image', ['docker', 'image', 'inspect', IMAGE], output/'docker-image.json')
        rows = json.loads((output/'docker-image.json').read_text())
        if len(rows) != 1 or rows[0]['Os'] != 'linux' or rows[0]['Architecture'] != 'arm64':
            raise ValueError('native matrix image identity differs')
        image = rows[0]['Id']
        if not re.fullmatch('sha256:[0-9a-f]{64}', image):
            raise ValueError('native matrix image ID absent')
        state['image_id'] = image
        paths = execution_paths(str(ROOT), str(output), cohort)

        def recover(partial=True):
            nonlocal exported, export_attempted
            if not exported:
                if export_attempted:
                    raise RuntimeError('native target export failed; retaining original failure evidence')
                export_attempted = True
                run('export-target', export_argv(output, image, paths, mode, partial))
                export = verify_saved(output/'native-target'/cohort)
                if export['mode'] != mode or export['partial'] is not partial:
                    raise ValueError('native export mode differs')
                exported = True
            persist_tree(output, lifecycle/'matrix-artifacts-saved.json',
                         mutable=(lifecycle/'native-volume-result.json', lifecycle/'run.json'))

        if mode == 'matrix':
            prepare_image_directories(output)
        with owned_volumes(paths, lifecycle, recover):
            archive = matrix_cache.archive()
            if archive:
                run('fetch', matrix_cache.fetch_argv(ROOT, image, paths))
            run('matrix', check_argv(output, image, paths, mode, archive))
            recover(False)
    except BaseException as error:
        if isinstance(error, PhaseFailure):
            code = error.code
        elif isinstance(error, SystemExit) and type(error.code) is int:
            code = error.code
        else:
            code = 130 if isinstance(error, KeyboardInterrupt) else 2
        state['error'] = {'type': type(error).__name__, 'message': str(error)}
        if hasattr(error, '__notes__'):
            state['error']['notes'] = error.__notes__
    try:
        after = {'identity': source_identity(ROOT), 'files': snapshot(ROOT)}
        state.update(source_after=after, source_unchanged=before == after)
        if before != after:
            code = code or 2
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        state.update(source_after_error=str(error), source_unchanged=False)
        code = code or 2
    state['exit'] = code
    save_json(lifecycle/'run.json', state)
    print(str(lifecycle/'run.json'), flush=True)
    return state['exit']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('matrix', 'storybook-smoke'), required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with interruptible():
        return execute(args.mode, args.output)


if __name__ == '__main__':
    result = main()
    raise SystemExit(128-result if result < 0 else result)
