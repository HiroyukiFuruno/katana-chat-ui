"""Exercise only the container's private X server and preserve real raw profiles."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import sys
CODE_ROOT=Path(__file__).resolve().parents[3]
ROOT=Path(os.environ.get('KCU_COVERAGE_SUBJECT_ROOT',str(CODE_ROOT)))
sys.path[:0]=[str(CODE_ROOT/'scripts/coverage'),str(CODE_ROOT/'scripts/coverage/matrix')]
from native_roles import ROLE_NAMES,PROBE_KINDS,RECHECK_ROLES,validate_build_roles

from native.process_support import run, wait_for
from native.profile_output import sha, preserve_object, require_normal_exit, persist_profiles
from native.profile_output import profile_evidence as _profile_evidence, export as _export
from native.presentation import PresentedPixels, wait_for_presented_pixels as _presented_pixels

OUT = Path('/artifacts')



def profile_evidence(kind, started):
    return _profile_evidence(kind, started, OUT=OUT)

def export(records):
    return _export(records, OUT=OUT, run=run)

def wait_for_presented_pixels(window, process):
    return _presented_pixels(window, process, OUT=OUT, frame_revision=frame_revision, run=run, sha=sha)

def find_window():
    result = subprocess.run(['xdotool', 'search', '--onlyvisible', '--name', '^katana-chat-ui harness floem$'],
                            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    windows = result.stdout.split()
    return windows[0] if result.returncode == 0 and len(windows) == 1 else None

def clipboard_matches(expected):
    result = subprocess.run(['xclip', '-selection', 'clipboard', '-out'], text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=3)
    return result.returncode == 0 and result.stdout == expected

def frame_revision():
    records = []
    text = (OUT / 'floem-app.log').read_text()
    lines = text.splitlines() if text.endswith('\n') else text.splitlines()[:-1]
    for line in lines:
        if line.startswith('KCU_IME_STATE '):
            records.append(json.loads(line[len('KCU_IME_STATE '):]))
    return max((record['seq'] for record in records), default=0)






def floem_inputs(window, process):
    wait_for_presented_pixels(window, process)
    run(['xdotool', 'windowactivate', '--sync', window])
    baseline = frame_revision()
    run(['xdotool', 'mousemove', '--window', window, '640', '780', 'click', '1'])
    wait_for(lambda: frame_revision() > baseline, process, 'paint after composer focus')
    baseline = frame_revision()
    run(['xdotool', 'key', '--clearmodifiers', 'ctrl+a'])
    wait_for(lambda: frame_revision() > baseline, process, 'paint after native selection')
    run(['xdotool', 'key', '--clearmodifiers', 'ctrl+c'])
    wait_for(lambda: clipboard_matches('native coverage'), process, 'private clipboard copy')
    run(['xdotool', 'key', '--clearmodifiers', 'ctrl+x', 'ctrl+v', 'ctrl+a', 'ctrl+c'])
    wait_for(lambda: clipboard_matches('native coverage'), process, 'clipboard after issued cut/paste')
    run(['xdotool', 'key', '--clearmodifiers', 'Home', 'Right', 'Left', 'End'])
    run(['xdotool', 'mousemove', '--window', window, '640', '400', 'click', '5'])
    run(['xdotool', 'mousemove', '--window', window, '620', '780', 'mousedown', '1',
         'mousemove', '--window', window, '660', '780', 'mouseup', '1'])
    run(['import', '-window', window, str(OUT / 'floem-native.png')])
    run(['xdotool', 'windowminimize', window])
    run(['xdotool', 'windowmap', window])
    run(['xdotool', 'windowactivate', '--sync', window])
    protocols = run(['xprop', '-id', window, 'WM_PROTOCOLS'])
    if 'WM_DELETE_WINDOW' not in protocols:
        raise RuntimeError('native window does not advertise a normal close protocol')
    (OUT / 'floem-wm-protocols.txt').write_text(protocols)
    run(['xdotool', 'key', '--clearmodifiers', 'alt+F4'])






def execute(record,case=None):
    kind = record['kind']
    binary = Path(record['binary'])
    if sha(binary) != record['binary_sha256']:
        raise RuntimeError('built native binary changed before execution')
    prefix=kind+('-'+case if case else '')
    state = OUT / (prefix + '-state')
    state.mkdir()
    command = [str(binary)]
    if kind == 'storybook':
        if case!='interactive':command.append('--smoke')
    elif kind == 'document-extent':
        command += ['--nocapture','--test-threads=1']
    else:
        command += ['--kcu-surface', str(OUT / 'floem-surface.json'), '--kcu-viewport', '1280', '900']
    env = dict(os.environ, LLVM_PROFILE_FILE=str(OUT / 'native-profiles' / (prefix + '-%p-%m.profraw')),
               KCU_IME_STATE_TRACE='1')
    started = time.time();started_mono=time.monotonic()
    proof = {'role':record['role'],'runtime_image_id':os.environ['KCU_NATIVE_IMAGE_ID'],'LLVM_PROFILE_FILE':env['LLVM_PROFILE_FILE'],'kind': kind, 'argv': command, 'started_at': started, 'normal_close': False,
             'binary_sha256': sha(binary), 'display': env.get('DISPLAY')}
    process = None
    try:
        if case is not None:proof['case']=case
        with (OUT / (prefix + '-app.log')).open('x') as output:
            process = subprocess.Popen(command, env=env, cwd=state, stdout=output, stderr=subprocess.STDOUT)
            proof['pid'] = process.pid
            if kind == 'floem':
                floem_inputs(wait_for(find_window, process, 'Floem native window'), process)
            if kind=='storybook' and case=='interactive':
                from window_lifecycle import interactive,bounded_delete
                proof['lifecycle']=interactive(process,OUT/'storybook-interactive-frames',run,delete=bounded_delete,started=started_mono)
                code=proof['lifecycle']['exit']
            else:code = process.wait(timeout=60)
            proof.update(exit=code, finished_at=time.time(), normal_close=(code == 0))
            require_normal_exit(code)
        if kind=='document-extent':
            import re
            if re.search(r'^test result: ok\. 5 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out;',
                (OUT/(kind+'-app.log')).read_text(),re.MULTILINE) is None:
                raise RuntimeError('document extent tests incomplete')
        profiles = profile_evidence(prefix, started)
        proof['profiles'] = profiles
        copied = preserve_object(binary, OUT / 'objects')
        proof['object'] = str(copied)
        proof['object_sha256'] = sha(copied)
        if proof['object_sha256'] != proof['binary_sha256']:
            raise RuntimeError('preserved object differs from executed binary')
        return proof
    except BaseException as error:
        if kind == 'floem' and process is not None and process.poll() is None:
            window = find_window()
            if window:
                try:
                    run(['import', '-window', window, str(OUT / 'floem-failure.png')])
                    diagnostic = subprocess.run(['xclip', '-selection', 'clipboard', '-out'], text=True,
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=3)
                    proof['clipboard_diagnostic'] = {'exit': diagnostic.returncode,
                        'stdout': diagnostic.stdout, 'stderr': diagnostic.stderr}
                except (subprocess.SubprocessError, OSError) as capture_error:
                    proof['capture_error'] = str(capture_error)
        proof['error'] = str(error)
        raise
    finally:
        if process is not None and process.poll() is None:
            proof['cleanup_signal'] = 'SIGTERM (failed probe only)'
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proof['cleanup_signal'] = 'SIGKILL (failed probe only)'
                process.kill()
                process.wait()
        (OUT / (prefix + '-probe-result.json')).write_text(json.dumps(proof, indent=2))



def recheck_builds(builds):
    if [row.get('role') for row in builds] != list(RECHECK_ROLES):
        raise RuntimeError('recheck roles differ')
    if any(row.get('exit') != 0 for row in builds):
        raise RuntimeError('recheck role build failed')
    return builds

def main():
    if os.environ.get('KCU_X11_HEADLESS') != '1' or os.environ.get('WAYLAND_DISPLAY'):
        raise RuntimeError('the private Xvfb driver is required')
    fixture = Path('/workspace/scripts/coverage/native/floem-surface.json')
    shutil.copy2(fixture, OUT / 'floem-surface.json')
    if sha(fixture) != sha(OUT / 'floem-surface.json'):
        raise RuntimeError('versioned fixture changed while copying')
    builds=json.loads((OUT/'build-results.json').read_text())
    admission=os.environ.get('KCU_RECHECK_ADMISSION') == '1'
    if admission:
        recheck_builds(builds)
    else:
        validate_build_roles(builds)
    records=[]
    modern=os.environ.get('KCU_COVERAGE_CODE_ROOT')=='/tools'
    for record in builds:
        if record['kind']=='focus':continue
        if record['kind']=='storybook' and (modern or admission):
            cases=[execute(record,case) for case in ('smoke','interactive')]
            combined=dict(cases[0],cases=cases,argv=[record['binary']],profiles=[p for case in cases for p in case['profiles']],
                finished_at=cases[-1]['finished_at'])
            (OUT/('recheck-storybook-result.json' if admission else 'storybook-probe-result.json')).write_text(json.dumps(combined,indent=2));records.append(combined)
        else:records.append(execute(record))
    persist_profiles(records)
    (OUT/'core-probes.json').write_text(json.dumps(records,indent=2))

if __name__ == '__main__':
    main()
