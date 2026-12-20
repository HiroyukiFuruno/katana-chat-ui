"""Cache binding, output ownership, and CI handoff helpers."""
import hashlib
import json
import os
from pathlib import Path
import re
from common import require
from io_paths import canonical_path, safe_components
REPOSITORY = 'HiroyukiFuruno/katana-chat-ui'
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

def default_cache(source, image, canonical_cargo):
    binding = {
        'repository': str(safe_components(canonical_path(source))),
        'image_id': image,
        'canonical_cargo': canonical_cargo,
    }
    digest_value = hashlib.sha256(json.dumps(binding, sort_keys=True, separators=(',', ':')).encode()).digest()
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
