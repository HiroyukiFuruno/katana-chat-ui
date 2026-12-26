"""UNIT guards for the pre-heavy native admission; never starts Docker or a window."""
import os
import sys

os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
sys.dont_write_bytecode = True

import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys_path = sys.path
sys_path[:0] = [str(ROOT / 'scripts/coverage'), str(ROOT / 'scripts/coverage/matrix'), str(ROOT / 'scripts/coverage/native')]
from native import build
from native import run as native_run
from native_roles import RECHECK_ROLES, ROLE_NAMES, build_argv, role_sources, spec
from native_stages import execution_paths
from capture import prepare_targets

SPEC = importlib.util.spec_from_file_location('recheck_admission', ROOT / 'scripts/maintenance/recheck_admission.py')
ADMISSION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ADMISSION)


def record(role, source_hash='a' * 64):
    row = spec(role)
    return {'role': role, 'kind': row['probe'], 'argv': build_argv(role), 'exit': 0,
            'source_files': {name: source_hash for name in role_sources(role)}}


def unit_environment(directory):
    root = Path(directory)
    commands = root / 'commands'
    commands.mkdir()
    marker = root / 'docker-refused'
    cargo_marker = root / 'cargo-refused'
    rtk_marker = root / 'rtk-refused'
    docker = commands / 'docker'
    docker.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$KCU_UNIT_DOCKER_MARKER"\nexit 97\n')
    docker.chmod(0o755)
    cargo = commands / 'cargo'
    cargo.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$*" >> "$KCU_UNIT_CARGO_MARKER"\n'
        'if [ "$1" = metadata ]; then\n'
        '  printf \'{"target_directory":"%s"}\\n\' "$KCU_UNIT_CARGO_TARGET"\n'
        '  exit 0\n'
        'fi\n'
        'case "${KCU_UNIT_CARGO_FAIL_STAGE:-all}:$*" in\n'
        '  all:*) exit 96 ;;\n'
        '  lint:*"clippy "*) exit 96 ;;\n'
        '  unit:*"test --workspace --all-targets --all-features"*) exit 96 ;;\n'
        '  ast:*"-p kcu-linter --test ast_linter"*) exit 96 ;;\n'
        '  *) exit 0 ;;\n'
        'esac\n'
    )
    cargo.chmod(0o755)
    rtk = commands / 'rtk'
    rtk.write_text(
        '#!/bin/sh\nprintf "CARGO_TARGET_DIR=%s argv=%s\\n" "${CARGO_TARGET_DIR-__UNSET__}" "$*" >> "$KCU_UNIT_RTK_MARKER"\n'
        'case "${KCU_UNIT_RTK_FAIL_STAGE:-all}:$*" in\n'
        '  all:*) exit 95 ;;\n'
        '  init:*"init-cargo-target.py"*) exit 95 ;;\n'
        '  build-cache:*"test-cargo-guard.py"*) exit 95 ;;\n'
        '  repository:*"scripts.hooks.test_issue_gate"*) exit 95 ;;\n'
        '  *) exit 0 ;;\n'
        'esac\n'
    )
    rtk.chmod(0o755)
    environment = dict(os.environ)
    environment.update({
        'PATH': str(commands) + os.pathsep + environment.get('PATH', ''),
        'PYTHONDONTWRITEBYTECODE': '1',
        'KCU_UNIT_DOCKER_MARKER': str(marker),
        'KCU_UNIT_CARGO_MARKER': str(cargo_marker),
        'KCU_UNIT_RTK_MARKER': str(rtk_marker),
    })
    return environment, marker


def lint_failure_environment(directory):
    environment, docker_marker = unit_environment(directory)
    return environment, docker_marker, Path(environment['KCU_UNIT_CARGO_MARKER'])


def cargo_stage_failure_environment(directory, stage):
    environment, docker_marker = unit_environment(directory)
    environment['KCU_UNIT_CARGO_FAIL_STAGE'] = stage
    environment['KCU_UNIT_RTK_FAIL_STAGE'] = 'none'
    environment['KCU_UNIT_CARGO_TARGET'] = str(Path(directory) / 'target')
    return environment, docker_marker, Path(environment['KCU_UNIT_CARGO_MARKER'])


def rtk_stage_failure_environment(directory, stage):
    environment, docker_marker = unit_environment(directory)
    environment['KCU_UNIT_CARGO_FAIL_STAGE'] = 'none'
    environment['KCU_UNIT_RTK_FAIL_STAGE'] = stage
    environment['KCU_UNIT_CARGO_TARGET'] = str(Path(directory) / 'target')
    return environment, docker_marker, Path(environment['KCU_UNIT_RTK_MARKER'])


def initializer_success_environment(directory):
    environment, docker_marker = unit_environment(directory)
    environment['KCU_UNIT_CARGO_FAIL_STAGE'] = 'all'
    environment['KCU_UNIT_RTK_FAIL_STAGE'] = 'none'
    return environment, docker_marker


def known_ci_environment(**overrides):
    environment = {
        'GITHUB_ACTIONS': 'true',
        'GITHUB_WORKSPACE': str(ROOT),
        'GITHUB_REPOSITORY': 'yukiyukiyukihiro/katana-chat-ui',
        'GITHUB_WORKFLOW': 'Release',
        'GITHUB_WORKFLOW_REF': 'yukiyukiyukihiro/katana-chat-ui/.github/workflows/release.yml@refs/heads/main',
        'GITHUB_JOB': 'release-verify-macos',
        'GITHUB_EVENT_NAME': 'workflow_dispatch',
        'GITHUB_SHA': 'a' * 40,
        'GITHUB_RUN_ID': '1',
        'GITHUB_RUN_ATTEMPT': '1',
    }
    environment.update(overrides)
    return environment


class AdmissionTestSupport(unittest.TestCase):
    def target_fixture(self, directory, name):
        source = (Path(directory) / name).resolve()
        source.mkdir()
        subprocess.run(['git', 'init', '--quiet', str(source)], check=True)
        output = source / 'tmp/coverage-required' / ('mac-' + name)
        output.mkdir(parents=True)
        environment = {'PATH': os.environ['PATH'], 'PYTHONDONTWRITEBYTECODE': '1'}
        return source, output, environment
