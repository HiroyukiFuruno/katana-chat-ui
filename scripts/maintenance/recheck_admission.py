#!/usr/bin/env python3
"""Run the fresh limited native probes required before `just check`."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts/coverage'), str(ROOT / 'scripts/coverage/matrix'),
               str(ROOT / 'scripts/coverage/native'), str(ROOT / 'scripts/maintenance')]
from artifacts import InvalidEvidence
from common import LOCKS, require, snapshot, source_modes
from cohort_origin import create_origin
from io_paths import IdentityIO, canonical_path, safe_components
from native.focus_stage import prepare_focus, verify_snapshot
from native_image import build_image
from native_roles import RECHECK_ROLES
from native_stages import execution_paths, focus_argv
from execution_authority import CodeAuthority
from recheck_receipts import digest, save, run, require_storybook, artifact_file
from recheck_cache import (admission_output, ci_handoff, default_cache,
                          default_canonical_cargo, canonical_cargo_path, cache_settings)
from recheck_stage import admission_argv, require_current_builds, probe_after_current_builds

def source_record(out, hashes):
    path = out / 'source-before.json'
    save(path, hashes)
    return {'path': str(path), 'sha256': digest(path)}

def bind_code_origin(source, out, source_seal):
    context = None
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        context = {'workflow_sha': os.environ['GITHUB_WORKFLOW_SHA']}
    origin = create_origin(ROOT, source, source_seal, context, io=IdentityIO())
    save(Path(out) / 'code-origin.json', origin)
    return origin

def error_record(error):
    return {'type': type(error).__name__, 'message': str(error)}

def finalize_source_and_resources(source, out, before, authority, paths):
    errors = []
    after = None
    after_saved = False
    try:
        after = snapshot(source)
        save(out / 'source-after.json', after)
        after_saved = True
        require(before == after, 'recheck source/locks changed during execution')
    except BaseException as error:
        if not after_saved:
            try:
                save(out / 'source-after-error.json', error_record(error))
            except BaseException as receipt_error:
                errors.append(('source-after-error-receipt', receipt_error))
        errors.append(('source-after', error))
    if authority is not None:
        try:
            authority.verify()
        except BaseException as error:
            errors.append(('authority-verify', error))
    if paths is not None:
        try:
            remove_target_volume(out, paths)
        except BaseException as error:
            errors.append(('target-cleanup', error))
    try:
        save(out / 'finalization.json', {
            'source_after_saved': after_saved,
            'authority_verified': authority is not None and not any(step == 'authority-verify' for step, _ in errors),
            'target_cleanup_attempted': paths is not None,
            'errors': [{'step': step, **error_record(error)} for step, error in errors],
        })
    except BaseException as error:
        errors.append(('finalization-receipt', error))
    return after, errors

def remove_target_volume(out, paths):
    volume = paths['target_volume']
    result = subprocess.run(['docker', 'volume', 'rm', volume], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, check=False)
    record = {'volume': volume, 'exit': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr}
    save(out / 'target-volume-cleanup.json', record)
    if result.returncode != 0:
        raise RuntimeError('recheck temporary volume cleanup failed')

def execute(source, out, cache_cohort=None, canonical_cargo=None):
    source, out = Path(source).resolve(), Path(out).resolve()
    before = snapshot(source)
    tag = str(time.time_ns()) + '-' + str(os.getpid())
    out.mkdir(parents=True, exist_ok=False)
    out.chmod(0o777)
    seal = source_record(out, before)
    before_record = {'files': before, 'locks': {name: before[name] for name in LOCKS}, 'source_snapshot': seal}
    authority = None
    paths = None
    cargo_volume = None
    receipt = None
    primary = None
    try:
        authority = CodeAuthority(ROOT, before, source_modes(source, before))
        bind_code_origin(source, out, seal)
        staging = out / 'image-staging'
        staging.mkdir()
        image, image_receipt = build_image(source, staging, seal)
        paths = execution_paths(str(source), str(out), tag, str(ROOT))
        if cache_cohort is None:
            canonical_cargo = canonical_cargo or default_canonical_cargo()
            canonical_cargo = canonical_cargo_path(canonical_cargo)
            cargo_volume, cache_binding = default_cache(source, image, canonical_cargo)
        else:
            canonical_cargo = canonical_cargo_path(canonical_cargo)
            cargo_volume = cache_settings(cache_cohort, canonical_cargo)
            cache_binding = {
                'repository': str(safe_components(canonical_path(source))),
                'image_id': image,
                'canonical_cargo': canonical_cargo,
                'cargo_volume': cargo_volume,
            }
        stages = {}
        for stage in ('init', 'fetch', 'build'):
            stages[stage] = run(out, 'container-' + stage,
                admission_argv(stage, paths, image, source, canonical_cargo, cargo_volume), cwd=source)
        builds = json.loads((out / 'build-results.json').read_text())
        require_current_builds(builds, before)
        require(snapshot(source) == before, 'recheck source/locks changed before probe')
        probe = probe_after_current_builds(builds, before,
            lambda: run(out, 'container-probe', admission_argv('probe', paths, image, source, canonical_cargo, cargo_volume), cwd=source))
        storybook = require_storybook(out, builds)
        focus_seal, snapshot_dir = prepare_focus(out, before_record, image, source, code_root=ROOT,
            snapshot_directory=source / 'tmp/coverage-required/native-snapshots' / tag)
        focus_run = run(out, 'container-focus', focus_argv(image, str(out), str(source), str(snapshot_dir), focus_seal, seal['sha256'], str(ROOT)), cwd=source)
        verify_snapshot(json.loads((out / 'snapshot-receipt.json').read_text()), out)
        focus = json.loads((out / 'focus-probe-result.json').read_text())
        require(focus.get('normal_close') is True and focus.get('exit') == 0, 'recheck focus did not naturally exit')
        receipt = {'schema': 'recheck-admission-v1', 'formal_admission': False, 'coverage_artifact': False,
            'roles': list(RECHECK_ROLES), 'source_before_sha256': seal['sha256'],
            'locks': before_record['locks'],
            'image_id': image, 'image_receipt_sha256': digest(image_receipt),
            'storybook_binary_sha256': next(row['binary_sha256'] for row in builds if row['role'] == 'kcu-storybook'),
            'focus_binary_sha256': next(row['binary_sha256'] for row in builds if row['role'] == 'native_focus_contract'),
            'storybook_object_sha256': storybook['cases'][0]['object_sha256'],
            'focus_object_sha256': focus['object_sha256'], 'focus_seal': focus_seal,
            'cache_binding': cache_binding, 'fresh_target_volume': paths['target_volume'],
            'timing_seconds': {
                'build': sum(stage['finished_at'] - stage['started_at'] for stage in stages.values()),
                'probe': (probe['finished_at'] - probe['started_at']) + (focus_run['finished_at'] - focus_run['started_at']),
            },
            'stage_counts': {stage: 1 for stage in stages},
            'role_execution_counts': {'kcu-storybook': len(storybook['cases']), 'native_focus_contract': 1}}
        require(receipt['focus_binary_sha256'] == receipt['focus_object_sha256'], 'recheck focus object differs')
    except BaseException as error:
        primary = error
        raise
    finally:
        after, secondary = finalize_source_and_resources(source, out, before, authority, paths)
        if primary is not None:
            if secondary and hasattr(primary, 'add_note'):
                primary.add_note('secondary finalization failures: ' + ', '.join(step for step, _ in secondary))
        elif secondary:
            raise secondary[0][1]
        else:
            require(after is not None and receipt is not None, 'recheck finalization receipt is absent')
            receipt['source_after_sha256'] = digest(out / 'source-after.json')
            save(out / 'admission.json', receipt)
    return receipt

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    parser.add_argument('--output')
    parser.add_argument('--cache-cohort')
    parser.add_argument('--canonical-cargo')
    args = parser.parse_args(argv)
    source = Path(args.source).resolve()
    handoff = ci_handoff(source)
    if handoff is not None:
        print(json.dumps(handoff, ensure_ascii=False, sort_keys=True))
        return 0
    tag = str(time.time_ns()) + '-' + str(os.getpid())
    output = admission_output(source, args.output, tag)
    print(json.dumps(execute(source, output, args.cache_cohort, args.canonical_cargo), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (InvalidEvidence, OSError, RuntimeError, ValueError, KeyError, StopIteration) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2)
