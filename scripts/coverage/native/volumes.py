"""Own only newly created cohort volumes; retain unknown or referenced resources."""
from contextlib import contextmanager
import json
from pathlib import Path
import re
import subprocess
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from scripts.verification.durable import persist_tree
from scripts.verification.records import save_json
from scripts.verification.processes import interruptible

OWNER = 'org.katana.verification.owner'


def docker(arguments):
    result = subprocess.run(['docker', *arguments], capture_output=True, text=True,
                            check=True, timeout=30)
    return result.stdout.strip()


def inspected(name, owner):
    rows = json.loads(docker(['volume', 'inspect', name]))
    if len(rows) != 1 or rows[0].get('Name') != name or (rows[0].get('Labels') or {}).get(OWNER) != owner:
        raise RuntimeError('native volume ownership differs; refusing removal')


def remove(name, owner):
    inspected(name, owner)
    if docker(['ps', '-aq', '--filter', 'volume=' + name]):
        raise RuntimeError('native volume has a container reference')
    docker(['volume', 'rm', name])
    if name in docker(['volume', 'ls', '--format', '{{.Name}}']).splitlines():
        raise RuntimeError('native volume remains after non-force removal')


def available(names, owner):
    for name in names:
        inspected(name, owner)
        if docker(['ps', '-aq', '--filter', 'volume=' + name]):
            raise RuntimeError('native volume has a container reference; retaining evidence')


@contextmanager
def owned_volumes(paths, output, recover):
    cohort = paths['cohort']
    if not re.fullmatch(r'[1-9][0-9]*-[1-9][0-9]*', cohort):
        raise ValueError('native volume cohort differs')
    names = ['kcu-native4-' + cohort + suffix for suffix in ('-target', '-cargo')]
    if names != [paths['target_volume'], paths['cargo_volume']]:
        raise ValueError('native volume names differ from exact cohort')
    owner = uuid.uuid4().hex
    receipt = output / 'native-volume-result.json'
    state = {'schema': 'kcu-native-volumes-v1', 'cohort': cohort, 'owner': owner,
             'planned': names, 'created': [], 'removed': [], 'state': 'creating'}
    save_json(receipt, state)
    primary = None
    entered = False
    try:
        existing = docker(['volume', 'ls', '--format', '{{.Name}}']).splitlines()
        if any(name in existing for name in names):
            raise RuntimeError('native cohort volume already exists; refusing reuse')
        for name in names:
            docker(['volume', 'create', '--label', OWNER + '=' + owner, name])
            inspected(name, owner)
            state['created'].append(name)
            save_json(receipt, state)
        entered = True
        state['state'] = 'running'
        save_json(receipt, state)
        yield
    except BaseException as error:
        primary = error
        state['primary_error'] = {'type': type(error).__name__, 'message': str(error)}
        raise
    finally:
        try:
            available(state['created'], owner)
            if primary is not None and entered:
                recover()
                state['recovered_after_failure'] = True
            if state['created']:
                persist_tree(output, output / 'native-artifacts-saved.json', mutable=(receipt,))
                state['state'] = 'artifacts-saved'
                save_json(receipt, state)
                for name in state['created']:
                    remove(name, owner)
                    state['removed'].append(name)
                    save_json(receipt, state)
            state['state'] = 'finished' if primary is None else 'failed-finalized'
            save_json(receipt, state)
        except BaseException as error:
            state['state'] = 'retained'
            state['finalization_error'] = {'type': type(error).__name__, 'message': str(error)}
            try:
                save_json(receipt, state)
            except BaseException as receipt_error:
                if hasattr(error, 'add_note'):
                    error.add_note('native finalization receipt failed: ' + str(receipt_error))
            if primary is None:
                raise error
            if hasattr(primary, 'add_note'):
                primary.add_note('native volume finalization failed: ' + str(error))
