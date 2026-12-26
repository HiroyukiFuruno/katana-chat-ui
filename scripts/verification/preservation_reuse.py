"""Validate explicitly supplied prior evidence for safe preservation reuse."""
import json
import os
import stat
from pathlib import Path


def _regular(path, label):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or
            info.st_nlink != 1):
        raise ValueError(f'{label} is not an owned single-link regular file')


def _no_symlink(path, stop):
    if not path.is_relative_to(stop) or path.resolve(strict=True) != path:
        raise ValueError('prior evidence path is not canonical')


def load_index(receipts, output):
    """Load only same-checkout managed-run receipts explicitly named by caller."""
    managed = output.parent
    if managed.name != 'managed-runs' or managed.parent.name != 'verification':
        raise ValueError('prior evidence requires a managed verification run output')
    index = {}
    for receipt in receipts:
        path = Path(receipt)
        if not path.is_absolute() or path.name != 'target-evidence.json':
            raise ValueError('prior receipt must be target-evidence.json')
        resolved = path.resolve()
        try:
            relative = resolved.relative_to(managed)
        except ValueError as error:
            raise ValueError('prior receipt belongs to another checkout') from error
        if len(relative.parts) != 2 or relative.parts[0] == output.name:
            raise ValueError('prior receipt is not an existing other managed run')
        _no_symlink(path, managed)
        _regular(path, 'prior evidence receipt')
        value = json.loads(path.read_text())
        if not isinstance(value, list):
            raise ValueError('prior evidence receipt is not an artifact list')
        for row in value:
            if not isinstance(row, dict) or not all(key in row for key in ('original', 'saved', 'sha256')):
                raise ValueError('prior evidence receipt row is incomplete')
            saved = Path(row['saved'])
            if not saved.is_absolute():
                raise ValueError('prior evidence save path is not absolute')
            _no_symlink(saved, managed)
            parts = saved.relative_to(managed).parts
            if (len(parts) < 3 or parts[1] != 'target-evidence' or parts[0] == output.name
                    or (parts[0] != path.parent.name and row.get('reused') is not True)):
                raise ValueError('prior evidence save path leaves target-evidence')
            _regular(saved, 'prior evidence artifact')
            # 実行ごとに target は異なる。候補を絞り、実体の照合は保存直前に行う。
            key = (Path(row['original']).name, row['sha256'])
            index.setdefault(key, []).append(saved)
    return index


def reusable(source, target, expected, index, digest):
    """Return a verified old save, or fail on a corrupt matching record."""
    for saved in index.get((source.name, expected), ()):
        _no_symlink(saved, saved.parent)
        _regular(saved, 'prior evidence artifact')
        if saved.is_relative_to(target) or saved.samefile(source):
            raise ValueError('prior evidence artifact references the active target')
        if digest(saved) != expected:
            raise ValueError('prior evidence artifact SHA-256 differs')
        if stat.S_IMODE(saved.stat().st_mode) != stat.S_IMODE(source.stat().st_mode):
            continue
        return saved
    return None
