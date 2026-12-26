"""計測に失敗したときも、子プロセスの出力そのものは外部ログに流さない。"""
from pathlib import Path
import re

from artifacts import InvalidEvidence, check_artifact

STAGES = frozenset((
    'target-parent-init', 'target-leaf-init', 'rustc', 'cargo-llvm-cov',
    'metadata', 'trace0', 'trace1', 'json', 'llvm_cov', 'llvm_profdata',
    'official-reexport', 'mac-gate',
))
ERRORS = {
    b'no space left on device': 'disk-full',
    b'disk quota exceeded': 'quota',
    b'permission denied': 'permission',
    b'could not compile': 'compile',
    b'failed to download': 'download',
    b'failed to get ': 'dependency',
    b'linking with ': 'link',
    b'operation timed out': 'timeout',
    b'test failed': 'test',
    b'signal: 9': 'sigkill',
    b'failed to merge': 'profile-merge',
    b'failed to load coverage': 'profile-load',
}
TEST = re.compile(rb'^test ([A-Za-z_][A-Za-z_0-9]*(?:::[A-Za-z_][A-Za-z_0-9]*)*) \.\.\. FAILED$', re.M)


def tail(stream, io):
    path = check_artifact(stream, io=io)
    with path.open('rb') as f:
        f.seek(max(0, path.stat().st_size - 256 * 1024))
        return f.read(256 * 1024)


def describe(record, io):
    # 検査用の記録を変更せず、終了判定後にだけ検証済みの出力を参照する。
    code = record.get('exit')
    prefix = 'command failed'
    if type(code) is not int:
        return prefix
    try:
        name = Path(record['stdout']['path']).stem
        if name not in STAGES:
            return f'{prefix}: stage=unknown exit={code}'
        prefix += f': stage={name} exit={code}'
        stdout = tail(record['stdout'], io)
        stderr = tail(record['stderr'], io).lower()
    except (InvalidEvidence, KeyError, TypeError, ValueError, OSError):
        return prefix + ' diagnostics=unavailable'
    errors = [label for marker, label in ERRORS.items() if marker in stderr]
    tests = [match[1].decode('ascii') for match in TEST.finditer(stdout) if len(match[1]) <= 160]
    if errors:
        prefix += ' errors=' + ','.join(errors)
    if tests:
        prefix += ' tests=' + ','.join(tests[:5])
    return prefix
