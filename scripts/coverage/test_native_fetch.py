"""UNIT fetch/cache model and actual primary validator; execute no Cargo or network."""
import hashlib
from pathlib import Path
import shlex
import tempfile
import unittest
from artifacts import InvalidEvidence
from common import LOCKS
from native_stages import FETCH_SCRIPT,FETCH_MANIFESTS,fetch_script,execution_paths,stage_argv
from native_contract import validate_fetch_scope
from native_roles import metadata_argv
from native_evidence import validate_native
from unit_canonical_fixture import UnitFixture


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def commands(text):
    return [shlex.split(line) for line in text.splitlines() if line.startswith('cargo ')]


def unit_cache(text):
    cache={}
    for argv in commands(text):
        manifest=argv[argv.index('--manifest-path')+1]
        cache[manifest]={'linux'} if '--target' in argv else {'linux','ios'}
    return cache


class NativeFetchTests(unittest.TestCase):
    def snapshot(self):
        return {**{name:'1'*64 for name in LOCKS},**{name:'2'*64 for name in FETCH_MANIFESTS},FETCH_SCRIPT:digest(fetch_script())}

    def test_actual_fetch_script_uses_every_locked_graph_without_target_filter(self):
        actual=(Path(__file__).parent/'native/fetch.sh').read_text()
        self.assertEqual(actual,fetch_script())
        self.assertEqual(actual.splitlines()[:3],['#!/usr/bin/env bash','set -euo pipefail','export CARGO_NET_OFFLINE=false'])
        expected=['Cargo.toml','scripts/screenshot/Cargo.toml','tools/e2e-host-app/Cargo.toml','tools/host-support/Cargo.toml',
                  'tools/manual-host-egui/Cargo.toml','tools/manual-host-floem/Cargo.toml','tools/manual-host-gpui/Cargo.toml']
        self.assertEqual(commands(actual),[['cargo','fetch','--locked','--manifest-path','/workspace/'+name] for name in expected])

    def test_unit_cache_reproduces_target_limited_metadata_miss_and_all_graph_fix(self):
        old='cargo fetch --locked --target aarch64-unknown-linux-gnu --manifest-path /workspace/Cargo.toml\n'
        self.assertNotIn('ios',unit_cache(old)['/workspace/Cargo.toml'])
        cache=unit_cache((Path(__file__).parent/'native/fetch.sh').read_text())
        self.assertEqual(set(cache),{'/workspace/'+name for name in FETCH_MANIFESTS})
        self.assertTrue(all('ios' in targets for targets in cache.values()))
        for role in ('kcu-storybook','manual-host-floem','ui_document_extent_contracts','native_focus_contract'):
            argv=metadata_argv(role)
            self.assertIn('--all-features',argv);self.assertIn('--locked',argv)
            self.assertNotIn('--filter-platform',argv);self.assertNotIn('--no-deps',argv)

    def test_actual_primary_accepts_all_seven_graph_source_and_both_script_origins(self):
        value=self.snapshot();validate_fetch_scope(value)
        validate_fetch_scope(value,{'scripts':{FETCH_SCRIPT:{'sha256':digest(fetch_script()),'mode':'100644'}}})
        with tempfile.TemporaryDirectory() as directory:
            f=UnitFixture(Path(directory),False)
            validate_native(f.plan['producers'][1],f.plan,io=f.io)

    def test_rehash_cannot_authorize_target_filter_unlocked_omission_or_extra_command(self):
        original=fetch_script();variants=[original.replace('cargo fetch --locked','cargo fetch --locked --target aarch64-unknown-linux-gnu',1),
            original.replace('--locked ','',1),original.replace('export CARGO_NET_OFFLINE=false','export CARGO_NET_OFFLINE=true'),
            original.replace('set -euo pipefail','set +e'),original.replace('cargo fetch --locked','cargo fetch --locked --offline',1),
            original.replace('cargo fetch --locked','cargo fetch --locked --no-deps',1),
            original.replace('/workspace/scripts/screenshot/Cargo.toml','/workspace/Cargo.toml'),
            '\n'.join(original.splitlines()[:-1])+'\n',original+'cargo fetch --manifest-path /evil/Cargo.toml\n']
        for changed in variants:
            self.assertNotEqual(changed,original)
            for origin_kind in ('source','code'):
                value=self.snapshot();value[FETCH_SCRIPT]=digest(changed)
                origin=None if origin_kind=='source' else {'scripts':{FETCH_SCRIPT:{'sha256':digest(changed),'mode':'100644'}}}
                with self.subTest(origin=origin_kind,changed=changed),self.assertRaisesRegex(InvalidEvidence,'fetch script'):
                    validate_fetch_scope(value,origin)

    def test_missing_any_graph_manifest_or_lock_is_rejected(self):
        for name in sorted(LOCKS|set(FETCH_MANIFESTS)|{FETCH_SCRIPT}):
            value=self.snapshot();del value[name]
            with self.subTest(path=name),self.assertRaisesRegex(InvalidEvidence,'fetch graph source'):
                validate_fetch_scope(value)
        value=self.snapshot();value[FETCH_SCRIPT]=digest('UNIT changed S script')
        with self.assertRaises(InvalidEvidence):validate_fetch_scope(value,{'scripts':{FETCH_SCRIPT:{'sha256':digest(fetch_script())}}})
        value=self.snapshot()
        with self.assertRaises(InvalidEvidence):validate_fetch_scope(value,{'scripts':{}})
        value=self.snapshot();value['tools/extra/Cargo.lock']='3'*64
        with self.assertRaises(InvalidEvidence):validate_fetch_scope(value)

    def test_online_fetch_only_and_exact_offline_stage_recipes_remain(self):
        paths=execution_paths('/UNIT/source','/UNIT/source/tmp/out','123-1')
        for stage in ('fetch','build','probe','export'):
            argv=stage_argv(stage,paths,'sha256:'+'2'*64,'/UNIT/canonical','/UNIT/cargo')
            self.assertEqual(argv[argv.index('--network')+1],'bridge' if stage=='fetch' else 'none')
            self.assertEqual(argv[argv.index('--user')+1],'10002:10002')
        build=(Path(__file__).parent/'native/build.sh').read_text()
        self.assertIn('export CARGO_NET_OFFLINE=true',build)
