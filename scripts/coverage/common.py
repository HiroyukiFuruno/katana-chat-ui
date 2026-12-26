"""Coverage infrastructure only; no admission or review authority."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
MATRIX = Path(__file__).resolve().parent / 'matrix'
sys.path.insert(0, str(MATRIX))
from io_paths import io_operation
from artifacts import InvalidEvidence, artifact, checked_json, require, save_json, sha256
LOCKS = frozenset(('Cargo.lock', 'scripts/screenshot/Cargo.lock', 'tools/e2e-host-app/Cargo.lock', 'tools/host-support/Cargo.lock', 'tools/manual-host-egui/Cargo.lock', 'tools/manual-host-floem/Cargo.lock', 'tools/manual-host-gpui/Cargo.lock'))
MEMBERS = frozenset(('crates/katana-acp-client', 'crates/katana-chat-ui', 'crates/katana-chat-ui-egui', 'crates/katana-chat-ui-floem', 'crates/katana-chat-ui-gpui', 'crates/kcu-linter', 'tools/kcu-storybook'))
PRODUCERS = ('mac-workspace-all-features', 'native')
FIXTURE = 'scripts/coverage/native/floem-surface.json'

def threshold():
    require(os.environ.get("COVERAGE_MIN_LINES", "100") == "100", "coverage requires 100%")

@io_operation
def head(root, *, io=None):
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=io.physical(root), text=True).strip()

@io_operation
def snapshot(root, *, io=None):
    names = subprocess.check_output(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], cwd=io.physical(root)).decode().split('\x00')
    deleted = set(subprocess.check_output(['git', 'ls-files', '--deleted', '-z'], cwd=io.physical(root)).decode().split('\x00'))
    result = {}
    for name in sorted(set(names)):
        if not name or name.startswith(('tmp/', '.codex-attachments/')):
            continue
        path = io.physical(root / name)
        # 未stageの削除もsource集合の変化として扱い、前後の集合比較で検出する。
        if name in deleted and not path.exists() and not path.is_symlink():
            continue
        require(path.is_file() and (not path.is_symlink()), 'nonregular source: ' + name)
        result[name] = sha256(path)
    require({n for n in result if n.endswith('Cargo.lock')} == LOCKS, 'all seven locks required')
    require(FIXTURE in result, 'versioned native fixture is outside source seal')
    return result

@io_operation
def command(root, out, name, argv, env=None, *, io=None):
    started = time.time()
    stdout, stderr = (out / (name + '.stdout'), out / (name + '.stderr'))
    with io.physical(stdout).open('xb') as so, io.physical(stderr).open('xb') as se:
        process = subprocess.run(argv, cwd=io.physical(root), stdout=so, stderr=se, env=env, check=False)
    record = {'argv': list(map(str, argv)), 'exit': process.returncode, 'started_at': started, 'finished_at': time.time(), 'stdout': artifact(stdout, io=io), 'stderr': artifact(stderr, io=io), 'environment': {key: (os.environ if env is None else env).get(key) for key in ('KCU_IME_STATE_TRACE', 'RUSTUP_TOOLCHAIN', 'CARGO_TARGET_DIR', 'RUSTFLAGS', 'CARGO_ENCODED_RUSTFLAGS', 'RUSTC_WRAPPER', 'RUSTC_WORKSPACE_WRAPPER')}}
    save_json(out / (name + '.command.json'), record, io=io)
    return record

@io_operation
def successful(record, diagnostics=False, *, io=None):
    if type(record['exit']) is not int or record['exit'] != 0:
        from command_failure import describe
        raise InvalidEvidence(describe(record, io))
    if diagnostics:
        from artifacts import check_artifact
        require(not check_artifact(record['stderr'], io=io).read_bytes(), 'LLVM diagnostic, including warning')

@io_operation
def evidence_text(record, *, io=None):
    from artifacts import check_artifact
    return '\n'.join((check_artifact(record[k], io=io).read_text() for k in ('stdout', 'stderr')))

@io_operation
def source_modes(root, names, *, io=None):
    return {name: '100755' if io.physical(root / name).stat().st_mode & 64 else '100644' for name in names}
