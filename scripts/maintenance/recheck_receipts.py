"""Receipt and artifact helpers for recheck admission."""
import hashlib
import json
import subprocess
import time
from pathlib import Path
from pathlib import PurePosixPath
from artifacts import InvalidEvidence
from common import require

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

def run(out, name, argv, *, cwd):
    started = time.time()
    stdout, stderr = out / (name + '.stdout'), out / (name + '.stderr')
    with stdout.open('x') as so, stderr.open('x') as se:
        result = subprocess.run(argv, cwd=cwd, stdout=so, stderr=se, check=False)
    receipt = {'argv': list(map(str, argv)), 'exit': result.returncode,
               'started_at': started, 'finished_at': time.time()}
    save(out / (name + '.json'), receipt)
    if result.returncode:
        raise RuntimeError(name + ' failed')
    return receipt

def require_storybook(out, builds):
    proof = json.loads((out / 'recheck-storybook-result.json').read_text())
    cases = proof.get('cases')
    require(isinstance(cases, list) and [case.get('case') for case in cases] == ['smoke', 'interactive'],
            'recheck Storybook cases differ')
    build = next(row for row in builds if row['role'] == 'kcu-storybook')
    objects = set()
    for case in cases:
        require(case['normal_close'] is True and case['exit'] == 0
                and case['binary_sha256'] == build['binary_sha256']
                and case['object_sha256'] == build['binary_sha256'], 'recheck Storybook binary/exit differs')
        objects.add(case['object'])
    require(len(objects) == 1, 'recheck Storybook object path differs between cases')
    saved = artifact_file(out, next(iter(objects)))
    require(saved.is_file() and not saved.is_symlink() and digest(saved) == build['binary_sha256'],
            'recheck Storybook preserved object differs')
    return proof

def artifact_file(out, value):
    logical = PurePosixPath(value)
    root = PurePosixPath('/artifacts')
    require(logical.is_absolute() and logical.is_relative_to(root) and '..' not in logical.parts,
            'recheck artifact path escapes artifacts')
    physical = Path(out).joinpath(*logical.relative_to(root).parts)
    require(not physical.is_symlink() and not any(parent.is_symlink() for parent in physical.parents),
            'recheck artifact path is symlinked')
    return physical
