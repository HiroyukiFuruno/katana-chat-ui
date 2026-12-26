"""使用中だった検証出力の再確認。保存済みの証跡は削除しない。"""
import argparse
import json
from pathlib import Path
import re
import shutil
import time

from .preservation_reuse import _no_symlink, _regular
from .records import preserve, save_json
from .resources import available, cleanup, exclusive, identity, lock_path


def read(path, root):
    _no_symlink(path, root)
    _regular(path, 'managed receipt')
    return json.loads(path.read_bytes())


def receipts(root):
    base = root / 'tmp/verification/managed-runs'
    _no_symlink(base, root)
    for folder in sorted(base.iterdir()):
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError('unexpected entry in managed-runs')
        yield folder


def inventory(root):
    # 使用中のファイルや不完全な記録の有無にかかわらず、過去の参照はすべて残す。
    refs, targets, unknown = {}, [], []
    for folder in receipts(root):
        run = folder / 'run.json'
        manifest = folder / 'target-evidence.json'
        if run.exists():
            state = read(run, root)
            resource = state['target']
            targets.append(dict(run=folder.name, state=state['state'], target=resource,
                                exists=Path(resource['path']).exists()))
        if not manifest.exists():
            unknown.append(folder.name)
            continue
        for row in read(manifest, root):
            saved = row['saved']
            file = Path(saved)
            if not file.is_relative_to(folder.parent) or '..' in file.parts:
                raise ValueError('evidence outside managed-runs')
            if saved not in refs:
                _regular(file, 'saved artifact')
                refs[saved] = dict(bytes=file.stat().st_size, sha256=row['sha256'], runs=[])
            if refs[saved]['sha256'] != row['sha256']:
                raise ValueError('receipt hash conflict')
            refs[saved]['runs'].append(folder.name)
    return dict(protected=refs, targets=targets, incomplete=unknown,
                protected_bytes=sum(item['bytes'] for item in refs.values()),
                referenced_bytes=sum(item['bytes'] * len(item['runs']) for item in refs.values()))


def candidate(root, name):
    if not re.fullmatch(r'[0-9]+-[0-9]+', name):
        raise ValueError('expected one verification run ID')
    base = root / 'tmp/verification/managed-runs'
    run = read(base / name / 'run.json', root)
    target = root / 'tmp/cargo-targets' / ('verify-' + name)
    resource = run['target']
    reason = run.get('cleanup_error', '')
    inspection = re.fullmatch(r"Command '\['docker', '(?:container', ')?inspect', .+\]' returned non-zero exit status 1\.", reason)
    if (run['schema'] != 'kcu-verification-run-v1' or run['root'] != str(root)
            or run['run_id'] != name or run['state'] != 'retained'
            or (not inspection and reason not in ('verification target has active users',
                                                  'verification target is referenced by a container'))
            or resource['owned'] is not True or resource['path'] != str(target)):
        raise ValueError('not an owned verification target retained for active use')
    prior = []
    for folder in receipts(root):
        if not (folder / 'run.json').exists():
            continue
        other = read(folder / 'run.json', root)
        if other['target']['path'] != str(target):
            continue
        if (other['state'] not in ('retained', 'finished')
                or any(p['descendants_active'] for p in other['phases'])
                or other['target']['identity'] != resource['identity']):
            raise ValueError('ambiguous or active use of retained target')
        if other.get('evidence_saved'):
            prior.append(folder / 'target-evidence.json')
    if target.is_symlink() or (target.exists() and identity(target) != resource['identity']):
        raise ValueError('retained target identity changed')
    return resource, prior[-1:]


def revisit(root, name, apply=False):
    resource, prior = candidate(root, name)
    target = Path(resource['path'])
    if not target.exists():
        return dict(status='absent', path=str(target))
    with exclusive(lock_path(root), root):
        available(root, resource)
        files = [p.lstat().st_size for p in target.rglob('*') if p.is_file()]
    plan = dict(status='preview', path=str(target), bytes=sum(files), count=len(files),
                prior=[str(p) for p in prior], free_before=shutil.disk_usage(root).free)
    if not apply:
        return plan
    output = root / 'tmp/verification/managed-runs' / f'reclaim-{time.time_ns()}-{name}'

    def save():
        if candidate(root, name) != (resource, prior):
            raise ValueError('retained run changed during review')
        output.mkdir()
        rows = preserve(target, output, prior)
        plan.update(saved=len(rows), reused=sum(bool(r.get('reused')) for r in rows))
        save_json(output / 'before-cleanup.json', plan)

    plan.update(status=cleanup(root, resource, save), free_after=shutil.disk_usage(root).free)
    save_json(output / 'reclaim.json', plan)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', nargs='?')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if args.apply and not args.run:
        parser.error('--apply requires a run ID')
    root = Path(__file__).resolve().parents[2]
    with exclusive(root / 'tmp/maintenance/verification-run.lock', root):
        data = revisit(root, args.run, args.apply) if args.run else inventory(root)
    print(json.dumps(data, ensure_ascii=False))


if __name__ == '__main__':
    main()
