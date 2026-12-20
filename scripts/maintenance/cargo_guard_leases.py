"""Cross-process leases and open-file checks."""

from __future__ import annotations

import errno
import os
import subprocess
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None
    import msvcrt


def lock_path(root: Path) -> Path:
    return root / "tmp" / "maintenance" / "build-cache.lock"


def _acquire_target_init_lock(lock) -> None:
    if fcntl is not None:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        return
    lock.seek(0, os.SEEK_END)
    if lock.tell() == 0:
        lock.write("0")
        lock.flush()
    lock.seek(0)
    msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)


def acquire(lock, blocking: bool) -> bool:
    try:
        if fcntl is not None:
            flags = fcntl.LOCK_EX if not blocking else fcntl.LOCK_SH
            if not blocking:
                flags |= fcntl.LOCK_NB
            fcntl.flock(lock.fileno(), flags)
        else:
            lock.seek(0, os.SEEK_END)
            if lock.tell() == 0:
                lock.write("0")
                lock.flush()
            lock.seek(0)
            mode = msvcrt.LK_LOCK if blocking else msvcrt.LK_NBLCK
            msvcrt.locking(lock.fileno(), mode, 1)
        return True
    except OSError as error:
        if not blocking and error.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
            return False
        raise


def active_open_files(targets: list[Path], runner=subprocess.run) -> bool:
    if os.name == "nt":
        try:
            result = runner(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, check=False)
        except OSError:
            return True
        return result.returncode != 0 or any(name in result.stdout.lower() for name in ('"cargo.exe"', '"rustc.exe"'))
    for target in targets:
        if not target.exists():
            continue
        try:
            result = runner(["lsof", "+D", str(target)], capture_output=True, text=True, check=False)
        except OSError:
            return True
        if result.stdout.strip() or result.returncode not in {0, 1} or result.stderr.strip():
            return True
    return False
