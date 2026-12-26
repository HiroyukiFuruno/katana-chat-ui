"""Cache binding, output ownership, and CI handoff helpers."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from common import require
from io_paths import canonical_path, safe_components
REPOSITORY = 'yukiyukiyukihiro/katana-chat-ui'
CI_CONTEXTS = {
    ('Release', 'release-verify-macos'): ('.github/workflows/release.yml', {'pull_request', 'workflow_dispatch'}, True),
    ('Release', 'release-verify-native-linux-aarch64'): ('.github/workflows/release.yml', {'pull_request', 'workflow_dispatch'}, False),
    ('release-preflight', 'release-preflight-macos'): ('.github/workflows/release-preflight.yml', {'pull_request', 'workflow_dispatch'}, True),
    ('release-preflight', 'release-preflight-native-linux-aarch64'): ('.github/workflows/release-preflight.yml', {'pull_request', 'workflow_dispatch'}, False),
}

def cache_settings(cache_cohort, canonical_cargo):
    if cache_cohort is None:
        return None
    require(re.fullmatch(r'[1-9][0-9]*-[1-9][0-9]*', cache_cohort) is not None,
            'recheck cache cohort differs')
    require(isinstance(canonical_cargo, str) and canonical_cargo.startswith('/') and '\n' not in canonical_cargo,
            'recheck cache requires explicit canonical cargo path')
    return 'kcu-native4-' + cache_cohort + '-cargo'

def canonical_cargo_path(value):
    require(isinstance(value, str) and value.startswith('/') and '\n' not in value,
            'recheck cache requires explicit canonical cargo path')
    return str(safe_components(canonical_path(value)))

def default_canonical_cargo():
    return canonical_cargo_path(str(Path(os.environ.get('CARGO_HOME') or (Path.home() / '.cargo')).expanduser().resolve()))

def inspect_image(image):
    require(re.fullmatch('sha256:[0-9a-f]{64}', image), 'cache image ID invalid')
    row, = json.loads(subprocess.check_output(['docker', 'image', 'inspect', image]))
    return row


def cargo_runtime_key(image):
    # 証明だけが変わる場合も実行した image ID は証跡に残す。取得用の鍵は実体から求める。
    row = inspect_image(image)
    require(row['Id'] == image and row['Os'] == 'linux' and row['Architecture'] == 'arm64',
            'cache inspection platform or image differs')
    layers = row['RootFS']['Layers']
    require(row['RootFS']['Type'] == 'layers' and isinstance(layers, list) and layers
            and all(re.fullmatch('sha256:[0-9a-f]{64}', layer) for layer in layers),
            'cache image layers absent or invalid')
    require(isinstance(row['Config'], dict) and row['Config'], 'cache image configuration absent')
    runtime = {name: row[name] for name in ('Os', 'Architecture', 'RootFS', 'Config')}
    runtime['variant'] = row.get('Variant')
    return hashlib.sha256(json.dumps(runtime, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def default_cache(source, image, canonical_cargo):
    binding = {
        'repository': str(safe_components(canonical_path(source))),
        'image_id': image,
        'canonical_cargo': canonical_cargo,
    }
    key = binding
    if os.environ.get('KCU_TRUSTED_LOCAL_CACHE') == '1' and not any(
            name in os.environ for name in ('CI', 'GITHUB_ACTIONS', 'GITHUB_EVENT_NAME')):
        binding['runtime_sha256'] = cargo_runtime_key(image)
        key = {name: value for name, value in binding.items() if name != 'image_id'}
    digest_value = hashlib.sha256(json.dumps(key, sort_keys=True, separators=(',', ':')).encode()).digest()
    cohort = str(int.from_bytes(digest_value, 'big', signed=False) or 1) + '-1'
    cargo = cache_settings(cohort, canonical_cargo)
    return cargo, {
        **binding,
        'cargo_volume': cargo,
    }

def admission_output(source, requested, tag):
    source = safe_components(canonical_path(source))
    parent = source / 'tmp/verification/recheck-admission'
    parent.mkdir(parents=True, exist_ok=True)
    parent = safe_components(canonical_path(parent))
    output = parent / tag if requested is None else safe_components(canonical_path(requested))
    require(output.parent == parent and output.name == tag and not output.exists(),
            'recheck output must be a new direct artifact under tmp/verification/recheck-admission')
    return output

def ci_handoff(source):
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        return None
    workspace = os.environ.get('GITHUB_WORKSPACE')
    require(isinstance(workspace, str) and workspace and safe_components(canonical_path(workspace)) == source,
            'CI recheck source/workspace differs')
    workflow, job = os.environ.get('GITHUB_WORKFLOW'), os.environ.get('GITHUB_JOB')
    context = CI_CONTEXTS.get((workflow, job))
    require(context is not None, 'CI recheck handoff job/workflow is unknown')
    workflow_path, events, mac_consumer = context
    require(os.environ.get('GITHUB_REPOSITORY') == REPOSITORY, 'CI recheck repository differs')
    require(os.environ.get('GITHUB_EVENT_NAME') in events, 'CI recheck event differs')
    workflow_ref = os.environ.get('GITHUB_WORKFLOW_REF')
    require(isinstance(workflow_ref, str) and workflow_ref.startswith(REPOSITORY + '/' + workflow_path + '@'),
            'CI recheck workflow ref differs')
    require(re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', os.environ.get('GITHUB_SHA', '')) is not None,
            'CI recheck SHA context is absent')
    require(re.fullmatch(r'[1-9][0-9]*', os.environ.get('GITHUB_RUN_ID', '')) is not None
            and re.fullmatch(r'[1-9][0-9]*', os.environ.get('GITHUB_RUN_ATTEMPT', '')) is not None,
            'CI recheck run context is absent')
    if not mac_consumer:
        return None
    return {'schema': 'recheck-admission-v1', 'local_preflight': False,
            'reason': 'known macOS coverage consumer has its existing producer/consumer verification',
            'workflow': workflow, 'job': job}
