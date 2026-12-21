"""Durable receipts and verified preservation outside disposable Cargo output."""
import hashlib
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
import errno
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

LOCKS = ('Cargo.lock', 'tools/host-support/Cargo.lock', 'tools/e2e-host-app/Cargo.lock',
         'tools/manual-host-egui/Cargo.lock', 'tools/manual-host-floem/Cargo.lock',
         'tools/manual-host-gpui/Cargo.lock', 'scripts/screenshot/Cargo.lock')


def source_identity(root):
    environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    head = subprocess.run(['git', '-C', str(root), 'rev-parse', 'HEAD'], env=environment,
                          capture_output=True, text=True, check=True).stdout.strip()
    paths = [Path(name) for name in LOCKS]
    paths += [path.with_suffix('.toml') for path in paths]
    files = {}
    for relative in paths:
        path = root / relative
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError('verification manifest/lock is not a regular file')
        files[str(relative)] = digest(path)
    return {'head': head, 'manifest_locks': files}


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def save_json(path, value):
    temporary = path.with_name(path.name + '.writing')
    data = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()
    with temporary.open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    descriptor = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    if path.read_bytes() != data:
        raise OSError('persisted verification receipt differs')


def important(path, relative):
    if any(name in relative.parts for name in ('harness-screenshots', 'native-harness-screenshots')):
        return True
    if path.suffix in {'.crate', '.profraw', '.profdata', '.gcda', '.gcno', '.lcov'}:
        return True
    if path.name.endswith('-profraw-list'):
        return True
    if any(name in relative.parts for name in ('coverage-required', 'llvm-cov-target')):
        with path.open('rb') as stream:
            magic = stream.read(8)
        return magic.startswith((b'\x7fELF', b'!<arch>\n', b'\xcf\xfa\xed\xfe',
                                 b'\xfe\xed\xfa\xcf', b'\xca\xfe\xba\xbe'))
    return False


def _mac_clonefile():
    import ctypes
    clone = ctypes.CDLL('/usr/lib/libSystem.B.dylib', use_errno=True).clonefile
    clone.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int)
    clone.restype = ctypes.c_int
    return clone


def copy_artifact(path, saved):
    if sys.platform == 'darwin':
        import ctypes
        # 同一ボリュームでは独立した inode を作り、後から元データが変化しても証跡を保つ。
        clone_nofollow = 0x0001
        if _mac_clonefile()(os.fsencode(path), os.fsencode(saved), clone_nofollow) == 0:
            if not stat.S_ISREG(saved.lstat().st_mode) or os.path.samefile(path, saved):
                raise ValueError('artifact clone is not an independent regular file')
            with saved.open('rb') as stream:
                os.fsync(stream.fileno())
            return
        error = ctypes.get_errno()
        if error not in (errno.EXDEV, errno.ENOTSUP):
            raise OSError(error, os.strerror(error), str(saved))
    with path.open('rb') as source, saved.open('xb') as stream:
        shutil.copyfileobj(source, stream)
        stream.flush()
        os.fsync(stream.fileno())


def _paths(target):
    for folder, directories, files in os.walk(target, followlinks=False):
        parent = Path(folder)
        for name in directories:
            if (parent / name).is_symlink():
                raise ValueError('symlink directory in disposable target; retaining output')
        for name in files:
            yield parent / name


def _inspect(item):
    path, target, destination = item
    relative = path.relative_to(target)
    mode = path.lstat().st_mode
    if not stat.S_ISREG(mode):
        raise ValueError('nonregular disposable output; retaining target')
    if important(path, relative):
        return path, destination / relative, mode
    return None


def _artifacts(target, destination, pool):
    # 小さなヘッダの読み取りをまとめ、ディレクトリをまたいでも探索順に判定を回収する。
    paths = _paths(target)
    while batch := list(islice(paths, 192)):
        for match in pool.map(_inspect, ((path, target, destination) for path in batch)):
            if match is not None:
                yield match


def _save_one(item):
    path, saved, mode, target, prior, reusable = item
    before = digest(path)
    reused = reusable(path, target, before, prior, digest) if prior else None
    persisted = reused or saved
    if not reused:
        saved.parent.mkdir(parents=True, exist_ok=True)
        copy_artifact(path, saved)
        saved.chmod(stat.S_IMODE(mode))
    saved_changed = not reused and before != digest(persisted)
    if saved_changed or before != digest(path):
        raise OSError('verification artifact changed while saving')
    return {'original': str(path), 'saved': str(persisted), 'sha256': before,
            **({'reused': True} if reused else {})}


def preserve(target, output, prior_receipts=()):
    destination = output / 'target-evidence'
    destination.mkdir()
    records = []
    prior = {}
    reusable = None
    if prior_receipts:
        # 既存の証跡が必要なのは借用したtargetで再利用を明示した場合だけ。
        from .preservation_reuse import load_index, reusable
        prior = load_index(prior_receipts, output)
    # 大量の証跡を一括投入せず、探索順で回収して全件成功後にだけ一覧を確定する。
    with ThreadPoolExecutor(max_workers=8) as pool:
        items = _artifacts(target, destination, pool)
        while batch := list(islice(items, 64)):
            records.extend(pool.map(_save_one, ((path, saved, mode, target, prior, reusable)
                                                for path, saved, mode in batch)))
    save_json(output / 'target-evidence.json', records)
    return records
