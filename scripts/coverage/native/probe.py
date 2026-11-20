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
from native_roles import ROLE_NAMES,PROBE_KINDS,validate_build_roles

OUT = Path('/artifacts')

def run(argv, timeout=30, **kwargs):
    return subprocess.run(argv, check=True, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=timeout, **kwargs).stdout.strip()

def wait_for(query, process, label, seconds=30):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError('native process exited before ' + label)
        result = query()
        if result:
            return result
        time.sleep(0.1)
    raise RuntimeError('timed out waiting for ' + label)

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


class PresentedPixels:
    def __init__(self):
        self.previous = None

    def observe(self, width, height, colors, signature):
        if (width, height) != (1280, 900) or colors <= 1:
            self.previous = None
            return False
        ready = self.previous == signature
        self.previous = signature
        return ready


def wait_for_presented_pixels(window, process):
    deadline = time.monotonic() + 30
    candidates = OUT / 'first-frame-candidates'
    candidates.mkdir()
    state = PresentedPixels()
    observations = []
    try:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError('native process exited before presented pixels')
            path = candidates / (str(len(observations)).zfill(4) + '.png')
            observation = {'started_at': time.time(), 'trace_revision_before': frame_revision(),
                           'path': str(path)}
            run(['import', '-window', window, str(path)], timeout=max(0.001, deadline - time.monotonic()))
            width, height, colors, signature = run(
                ['identify', '-format', '%w %h %k %#', str(path)],
                timeout=max(0.001, deadline - time.monotonic())).split()
            width, height, colors = int(width), int(height), int(colors)
            ready = state.observe(width, height, colors, signature)
            observation.update(finished_at=time.time(), trace_revision_after=frame_revision(),
                width=width, height=height, colors=colors, signature=signature,
                sha256=sha(path), ready=ready)
            observations.append(observation)
            if ready:
                saved = OUT / 'floem-before.png'
                shutil.copy2(path, saved)
                if sha(saved) != observation['sha256']:
                    raise RuntimeError('first image differs from the captured original')
                return
            time.sleep(min(0.1, max(0, deadline - time.monotonic())))
        raise RuntimeError('timed out waiting for nonuniform stable presented pixels')
    finally:
        (OUT / 'first-frame-readiness.json').write_text(json.dumps(
            {'deadline_seconds': 30, 'observations': observations}, indent=2))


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

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def require_normal_exit(code):
    if code != 0:
        raise RuntimeError('native process did not exit normally: ' + str(code))

def profile_evidence(kind, started):
    profiles = sorted((OUT / 'native-profiles').glob(kind + '-*.profraw'))
    if not profiles or any(p.stat().st_size == 0 or p.stat().st_mtime < started for p in profiles):
        raise RuntimeError('fresh nonempty native profile is missing')
    return [{'path': str(p), 'sha256': sha(p), 'size': p.stat().st_size, 'mtime_ns':p.stat().st_mtime_ns} for p in profiles]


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
        objects = OUT / 'objects'
        objects.mkdir(exist_ok=True)
        copied = objects / binary.name
        shutil.copy2(binary, copied)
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

def export(records):
    sysroot = run(['rustc', '--print', 'sysroot'])
    tools = Path(sysroot) / 'lib/rustlib/aarch64-unknown-linux-gnu/bin'
    profiles = [p['path'] for record in records for p in record['profiles']]
    merged = str(OUT / 'native-profiles/native.profdata')
    commands = [[str(tools / 'llvm-profdata'), 'merge', '-sparse', '--failure-mode=any', *profiles, '-o', merged]]
    run(commands[0])
    objects = [argument for record in records for argument in ['-object', record['object']]]
    commands.append([str(tools / 'llvm-cov'), 'export', '-instr-profile=' + merged, *objects])
    with (OUT / 'native-coverage.json').open('x') as output, (OUT / 'native-export.stderr').open('x') as stderr:
        subprocess.run(commands[-1], check=True, stdout=output, stderr=stderr)
    diagnostics = (OUT / 'native-export.stderr').read_text()
    if diagnostics.strip():
        raise RuntimeError('LLVM emitted diagnostics; retain them rather than skipping functions')
    (OUT / 'llvm-commands.json').write_text(json.dumps(commands, indent=2))
    data = json.loads((OUT / 'native-coverage.json').read_text())['data'][0]
    paints = [f for f in data.get('functions', []) if 'RasterChatView' in f['name']
              and 'paint' in f['name'] and f['count'] > 0]
    if not paints:
        raise RuntimeError('profile does not prove native RasterChatView paint executed')
    (OUT / 'native-paint-functions.json').write_text(json.dumps(paints, indent=2))
    (OUT / 'native-profile-result.json').write_text(json.dumps({'normal_exit_profiles': True,
        'floem_paint_executed': True, 'native_binary_count': len(records),
        'mac_100_gate_satisfied': False, 'totals': data['totals']}, indent=2))

def main():
    if os.environ.get('KCU_X11_HEADLESS') != '1' or os.environ.get('WAYLAND_DISPLAY'):
        raise RuntimeError('the private Xvfb driver is required')
    fixture = Path('/workspace/scripts/coverage/native/floem-surface.json')
    shutil.copy2(fixture, OUT / 'floem-surface.json')
    if sha(fixture) != sha(OUT / 'floem-surface.json'):
        raise RuntimeError('versioned fixture changed while copying')
    builds=json.loads((OUT/'build-results.json').read_text());validate_build_roles(builds)
    records=[]
    modern=os.environ.get('KCU_COVERAGE_CODE_ROOT')=='/tools'
    for record in builds:
        if record['kind']=='focus':continue
        if record['kind']=='storybook' and modern:
            cases=[execute(record,case) for case in ('smoke','interactive')]
            combined=dict(cases[0],cases=cases,argv=[record['binary']],profiles=[p for case in cases for p in case['profiles']],
                finished_at=cases[-1]['finished_at'])
            (OUT/'storybook-probe-result.json').write_text(json.dumps(combined,indent=2));records.append(combined)
        else:records.append(execute(record))
    (OUT/'core-probes.json').write_text(json.dumps(records,indent=2))

if __name__ == '__main__':
    main()
