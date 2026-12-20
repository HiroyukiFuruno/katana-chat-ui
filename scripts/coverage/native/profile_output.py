"""Executed object preservation and strict native LLVM export."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def persist_profiles(records, source=Path('/artifacts/native-profiles'), destination=Path('/published-profiles')):
    rows = [item for record in records for item in record['profiles']]
    expected = {Path(row['path']).name for row in rows}
    if not rows or len(expected) != len(rows) or expected != {p.name for p in source.iterdir()}:
        raise RuntimeError('native profile inventory differs')
    for row in rows:
        src = source / Path(row['path']).name
        target = destination / src.name
        if src.is_symlink() or not src.is_file() or str(src) != row['path'] or src.suffix != '.profraw':
            raise RuntimeError('native profile path differs')
        verify_profile(src, row)
        with src.open('rb') as reader, target.open('xb') as writer:
            shutil.copyfileobj(reader, writer)
        shutil.copystat(src, target, follow_symlinks=False)
        verify_profile(target, row)


def verify_profile(path, row):
    info = path.stat()
    if (info.st_size != row['size'] or info.st_size == 0 or
            info.st_mtime_ns != row['mtime_ns'] or sha(path) != row['sha256']):
        raise RuntimeError('native profile size, time or digest differs')


def preserve_object(binary, objects):
    objects.mkdir(exist_ok=True)
    preserved = objects / binary.name
    binary_sha256 = sha(binary)
    if preserved.exists() or preserved.is_symlink():
        if preserved.is_symlink() or not preserved.is_file():
            raise RuntimeError('preserved object must be a regular non-symlink file')
        if preserved.stat().st_size != binary.stat().st_size or sha(preserved) != binary_sha256:
            raise RuntimeError('preserved object differs from executed binary')
        return preserved
    with binary.open('rb') as source, preserved.open('xb') as destination:
        shutil.copyfileobj(source, destination)
    if sha(preserved) != binary_sha256:
        raise RuntimeError('preserved object differs from executed binary')
    return preserved


def require_normal_exit(code):
    if code != 0:
        raise RuntimeError('native process did not exit normally: ' + str(code))


def profile_evidence(kind, started, *, OUT):
    profiles = sorted((OUT / 'native-profiles').glob(kind + '-*.profraw'))
    if not profiles or any(p.stat().st_size == 0 or p.stat().st_mtime < started for p in profiles):
        raise RuntimeError('fresh nonempty native profile is missing')
    return [{'path': str(p), 'sha256': sha(p), 'size': p.stat().st_size, 'mtime_ns':p.stat().st_mtime_ns} for p in profiles]


def export(records, *, OUT, run):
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
