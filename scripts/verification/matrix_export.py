"""隔離targetの必要binaryとprofileを、削除前に検証領域へ保存する。"""
import argparse
import os
from pathlib import Path
import shutil
import stat
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.verification.records import digest, preserve, save_json
from scripts.verification.durable import persist_tree

HOSTS = ('manual-host-egui', 'manual-host-floem', 'manual-host-gpui')
REQUIRED = {'matrix': (*HOSTS, 'kcu-storybook'),
            'storybook-smoke': ('kcu-storybook',), 'ime': HOSTS}


def safe(path):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('export path must be absolute and canonical')
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('symlink in target export path')
    return path


def copy_binary(source, output):
    if not stat.S_ISREG(source.lstat().st_mode):
        raise ValueError('native binary is not regular')
    with source.open('rb') as stream:
        if stream.read(4) != b'\x7fELF':
            raise ValueError('native binary is not ELF')
    before = digest(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    with source.open('rb') as stream, output.open('xb') as saved:
        shutil.copyfileobj(stream, saved)
        saved.flush()
        os.fsync(saved.fileno())
    output.chmod(0o755)
    if digest(output) != before or digest(source) != before:
        raise OSError('saved native binary differs')
    return {'source': str(source), 'saved': str(output), 'sha256': before,
            'size': output.stat().st_size}


def export(target, output, mode, partial=False):
    target, output = safe(target), safe(output)
    if not target.is_dir() or output.is_relative_to(target) or target.is_relative_to(output):
        raise ValueError('native export target/output overlap or target absent')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.mkdir(exist_ok=False)
    binaries = []
    found = set()
    for profile in ('release', 'debug'):
        for name in (*HOSTS, 'kcu-storybook', 'kcu-screenshot'):
            source = target/profile/name
            if not source.exists():
                continue
            safe(source)
            binaries.append(copy_binary(source, output/'binaries'/profile/name))
            if profile == 'release':
                found.add(name)
    units = (*target.glob('debug/deps/katana_chat_ui-*'),
             *target.glob('debug/build/katana-chat-ui/*/out/katana_chat_ui-*'))
    for source in sorted(units):
        if not source.suffix:
            binaries.append(copy_binary(safe(source), output/'unit-binaries'/source.name))
    if not partial and not set(REQUIRED[mode]).issubset(found):
        missing = sorted(set(REQUIRED[mode]) - found)
        raise ValueError(f'successful native run is missing required release binaries: {missing}')
    preserve(target, output)
    record = {'schema': 'kcu-native-target-export-v1', 'mode': mode,
              'partial': partial, 'target': str(target), 'binaries': binaries}
    save_json(output/'export.json', record)
    persist_tree(output, output/'saved.json')
    verify_saved(output)
    return record


def verify_saved(output):
    import json
    output = safe(output)
    rows = json.loads((output/'saved.json').read_text())
    declared = set()
    for row in rows:
        relative = Path(row['path'])
        if relative.is_absolute() or '..' in relative.parts or str(relative) in declared:
            raise ValueError('native saved artifact path differs')
        declared.add(str(relative))
        path = safe(output/relative)
        if not path.is_file() or digest(path) != row['sha256']:
            raise OSError('persisted native target artifact differs')
    paths = list(output.rglob('*'))
    for path in paths:
        safe(path)
    actual = {str(path.relative_to(output)) for path in paths if path.is_file()}
    if actual != declared | {'saved.json'}:
        raise ValueError('native saved artifact closure differs')
    return json.loads((output/'export.json').read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', default='/target')
    parser.add_argument('--output', required=True)
    parser.add_argument('--mode', choices=REQUIRED, required=True)
    parser.add_argument('--partial', action='store_true')
    args = parser.parse_args()
    export(args.target, args.output, args.mode, args.partial)


if __name__ == '__main__':
    main()
