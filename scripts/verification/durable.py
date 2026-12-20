"""Flush and checksum completed evidence before deleting its build resources."""
import os
from pathlib import Path
import stat

from .records import digest, save_json


def persist_tree(root, manifest, mutable=()):
    rows = []
    excluded = {manifest, *mutable}
    for folder, directories, files in os.walk(root, followlinks=False):
        parent = Path(folder)
        if any((parent / name).is_symlink() for name in directories):
            raise ValueError('symlink directory in native verification evidence')
        for name in files:
            path = parent / name
            if path in excluded:
                continue
            if not stat.S_ISREG(path.lstat().st_mode):
                raise ValueError('native verification evidence is not regular')
            before = digest(path)
            with path.open('rb') as stream:
                os.fsync(stream.fileno())
            if digest(path) != before:
                raise OSError('native verification evidence changed while saving')
            rows.append({'path': str(path.relative_to(root)), 'sha256': before})
    save_json(manifest, rows)
    return rows
