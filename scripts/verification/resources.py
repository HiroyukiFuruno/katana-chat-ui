"""Repository-owned target identity and nonblocking maintenance boundaries."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'maintenance'))
from cargo_guard_git import _path_has_symlink
from cargo_guard_leases import active_open_files, lock_path
from cargo_guard_targets import initialize_target, validate_targets


@contextmanager
def exclusive(path, root):
    if _path_has_symlink(path, root):
        raise ValueError('verification lease path contains symlink')
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
            raise ValueError('verification lease identity differs')
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(descriptor)


def identity(target):
    info = target.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError('verification target is not a real directory')
    return {'device': info.st_dev, 'inode': info.st_ino}


def target_resource(root, run_id, configured):
    owned = configured is None
    target = Path(configured) if configured else root / 'tmp/cargo-targets' / ('verify-' + run_id)
    if not target.is_absolute():
        target = root / target
    target = initialize_target(target, root)
    return {'path': str(target), 'owned': owned, 'identity': identity(target)}


def _container_ids():
    listing = subprocess.run(['docker', 'ps', '-aq'], capture_output=True, text=True,
                             check=True, timeout=30)
    return listing.stdout.split()


def _mount_list(identifiers):
    if not identifiers:
        return []
    details = subprocess.run(['docker', 'container', 'inspect', '--format',
                              '{{json .Mounts}}', *identifiers], capture_output=True,
                             text=True, check=True, timeout=30)
    rows = [json.loads(line) for line in details.stdout.splitlines()]
    if len(rows) != len(identifiers) or not all(isinstance(row, list) for row in rows):
        raise RuntimeError('incomplete Docker mount list')
    return [Path(mount['Source']) for row in rows for mount in row]


def docker_mounts(target):
    identifiers = _container_ids()
    try:
        sources = _mount_list(identifiers)
    except subprocess.CalledProcessError as error:
        # --rm の終了と一覧取得が重なった場合のみ、残存・新規の全件を再取得する。
        if not any(m in (error.stderr or '') for m in ('No such object:', 'No such container:')):
            raise
        current = _container_ids()
        if not set(identifiers).difference(current):
            raise
        sources = _mount_list(current)
    return any(p == target or p in target.parents or target in p.parents for p in sources)


def available(root, resource):
    target = Path(resource['path'])
    validate_targets(root, [target])
    if identity(target) != resource['identity']:
        raise ValueError('verification target identity changed')
    if active_open_files([target]):
        raise RuntimeError('verification target has active users')
    if shutil.which('docker') and docker_mounts(target):
        raise RuntimeError('verification target is referenced by a container')


def cleanup(root, resource, save_evidence):
    if not resource['owned']:
        save_evidence()
        return 'borrowed-target-retained'
    target = Path(resource['path'])
    with exclusive(lock_path(root), root):
        available(root, resource)
        save_evidence()
        available(root, resource)
        if not shutil.rmtree.avoids_symlink_attacks:
            raise RuntimeError('safe directory removal is unavailable')
        shutil.rmtree(target)
        if target.exists() or target.is_symlink():
            raise OSError('verification target still exists after cleanup')
    return 'owned-target-removed'
