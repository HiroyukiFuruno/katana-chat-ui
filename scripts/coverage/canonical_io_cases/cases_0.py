"""Canonical I/O UNIT tests; fake LLVM JSON/objects/profiles are explicitly UNIT only."""
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from common import FIXTURE, LOCKS, MEMBERS, InvalidEvidence
from artifacts import artifact, checked_json, check_sources, read_json, save_json, check_profile_closure
from io_paths import CanonicalIO, IdentityIO, operation, load_io
from plan import validate, prepare_reviewed
from reviewed_anchor import load_anchor
from source_scope import workspace_sources
from native_evidence import validate_native
from required_policy import required_scope, fresh_native
from collector import collect
from unit_canonical_fixture import UnitFixture


COVERAGE_DIR = Path(__file__).resolve().parents[1]

class CanonicalIOTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.home = Path(self.directory.name).resolve()

    def fixture(self, relocate=True):
        return UnitFixture(self.home, relocate)

    def test_identity_default_and_explicit_identity_keep_original_contract(self):
        f = self.fixture(False)
        self.assertEqual(validate(f.plan, f.anchor_record['sha256']), f.baseline)
        self.assertEqual(validate(f.plan, f.anchor_record['sha256'], io=IdentityIO()), f.baseline)
        self.assertEqual(validate(f.plan, f.anchor_record['sha256'], io=f.io), f.baseline)
        f.assert_original_bytes(self)

    def test_relocated_v3_anchor_plan_source_and_native_preserve_all_identities(self):
        f = self.fixture()
        self.assertFalse(f.origin.exists())
        self.assertEqual(load_anchor(f.anchor_record, f.anchor_record['sha256'], io=f.io), f.anchor)
        self.assertEqual(validate(f.plan, f.anchor_record['sha256'], io=f.io), f.baseline)
        snapshot = check_sources(f.plan, len(f.snapshot), io=f.io)
        scope = workspace_sources(f.plan, snapshot, f.anchor['workspace_manifests'], io=f.io)
        required_scope(f.plan, snapshot, scope)
        self.assertEqual(len(scope['members']), 7)
        self.assertEqual({n for n in snapshot if n.endswith('Cargo.lock')}, LOCKS)
        fresh_native(f.plan, snapshot, {'base_head': 'b'*40, 'candidate_head': None}, io=f.io)
        self.assertEqual(prepare_reviewed(f.anchor_record['path'], f.anchor_record['sha256'], io=f.io)['workspace'], str(f.workspace))
        f.assert_original_bytes(self)

    def test_actual_collector_control_flow_uses_physical_argv_canonical_records_and_unit_json(self):
        f = self.fixture()
        output = f.origin / 'collector-output'
        with patch('llvm_tools.subprocess.run', side_effect=f.unit_llvm):
            result = collect(f.plan, output, f.plan_record, f.anchor_record['sha256'], io=f.io)
        self.assertTrue(result['admission'])
        self.assertFalse(result['required_gate_integrated'])
        self.assertEqual((result['count'], result['covered'], result['uncovered']), (1, 1, 0))
        self.assertEqual(result['reviewed_manifest'], f.plan_record)
        self.assertTrue(result['official_json']['path'].startswith(str(f.origin)))
        final = checked_json(result['official_json'], io=f.io)
        self.assertEqual(final['type'], 'llvm.coverage.json.export')
        self.assertEqual(final['data'][0]['files'][0]['filename'], f.source_name)
        for argv in f.invocations:
            self.assertTrue(argv[0].startswith(str(f.physical)))
            if '--sources' in argv:
                self.assertTrue(all(source.startswith(str(f.workspace)) for source in argv[argv.index('--sources')+1:]))
            for item in argv:
                if item.startswith('--instr-profile='):
                    self.assertTrue(item.split('=', 1)[1].startswith(str(f.physical)))
        f.assert_original_bytes(self)

    def test_bound_mode_omission_fails_even_when_canonical_decoy_exists(self):
        f = self.fixture()
        f.origin.mkdir()
        (f.origin / 'decoy.json').write_text('{"UNIT":"decoy"}')
        with operation(f.io):
            for call in (lambda: read_json(f.origin / 'decoy.json'),
                         lambda: artifact(f.origin / 'decoy.json'),
                         lambda: validate(f.plan, f.anchor_record['sha256'])):
                with self.assertRaisesRegex(InvalidEvidence, 'omitted explicit'):
                    call()
        self.assertFalse((f.physical / 'decoy.json').exists())

    def test_each_seven_lock_and_fixture_or_tool_byte_change_is_rejected(self):
        f = self.fixture()
        logicals = [f.workspace / name for name in LOCKS | {FIXTURE}]
        logicals += [Path(record['path']) for record in f.plan['tools'].values()]
        for logical in logicals:
            actual = f.io.physical(logical); original = actual.read_bytes()
            actual.write_bytes(original + b' changed')
            with self.subTest(logical=logical), self.assertRaises(InvalidEvidence):
                validate(f.plan, f.anchor_record['sha256'], io=f.io)
            actual.write_bytes(original)
        f.assert_original_bytes(self)

    def test_every_member_extra_or_omitted_rust_source_is_rejected(self):
        f = self.fixture()
        for member in MEMBERS:
            source = f.io.physical(f.workspace / member / 'src/code.rs')
            original = source.read_bytes()
            extra = source.with_name('extra.rs'); extra.write_text('UNIT extra')
            with self.subTest(member=member, mode='extra'), self.assertRaises(InvalidEvidence):
                validate(f.plan, f.anchor_record['sha256'], io=f.io)
            extra.rename(extra.with_suffix('.finished'))
            source.rename(source.with_suffix('.missing'))
            with self.subTest(member=member, mode='omitted'), self.assertRaises(InvalidEvidence):
                validate(f.plan, f.anchor_record['sha256'], io=f.io)
            source.with_suffix('.missing').rename(source)

    def test_profile_extra_missing_and_symlink_are_rejected_in_relocated_tree(self):
        f = self.fixture(); producer = f.plan['producers'][1]
        root = f.io.physical(producer['profile_roots'][0])
        extra = root / 'extra.profraw'; extra.write_text('UNIT extra')
        with self.assertRaises(InvalidEvidence): check_profile_closure(producer, io=f.io)
        extra.rename(extra.with_suffix('.finished'))
        raw = f.io.physical(producer['profiles'][0]['path'])
        raw.rename(raw.with_suffix('.gone'))
        with self.assertRaises(InvalidEvidence): check_profile_closure(producer, io=f.io)
        raw.symlink_to(raw.with_suffix('.gone'))
        with self.assertRaises(InvalidEvidence): check_profile_closure(producer, io=f.io)

    def test_missing_extra_overlapping_alias_root_bindings_refused(self):
        a, b = self.home / 'a', self.home / 'b'; a.mkdir(); b.mkdir()
        for roots, bindings in [(['/c'], {'/x': str(a)}), (['/c'], {'/c': str(a), '/x': str(b)}),
            (['/c','/c/nested'], {'/c':str(a), '/c/nested':str(b)}),
            (['/c','/d'], {'/c':str(a), '/d':str(a)}),
            (['/c','/d'], {'/c':str(a), '/d':str(a/'nested')})]:
            (a/'nested').mkdir(exist_ok=True)
            with self.subTest(bindings=bindings), self.assertRaises(InvalidEvidence): CanonicalIO(roots, bindings)

    def test_parent_symlink_parent_traversal_and_unbound_output_never_write(self):
        f = self.fixture(); link = f.physical / 'link'; link.symlink_to(self.home, target_is_directory=True)
        for logical in (f.origin / 'link/out.json', f.origin / '../outside.json', Path('/unbound/out.json')):
            with self.subTest(logical=logical), self.assertRaises(InvalidEvidence): save_json(logical, {'UNIT':True}, io=f.io)
        self.assertFalse((self.home / 'out.json').exists())

    def test_external_mapping_sha_required_and_unchanged(self):
        physical = self.home / 'physical'; physical.mkdir()
        mapping = self.home / 'mapping.json'
        mapping.write_text(json.dumps({'schema':'coverage-canonical-io-v1','canonical_roots':['/UNIT'], 'bindings':{'/UNIT':str(physical)}}))
        digest = hashlib.sha256(mapping.read_bytes()).hexdigest()
        self.assertEqual(load_io(mapping, digest).physical('/UNIT'), physical)
        for pin in (None, '', '0'*64):
            with self.subTest(pin=pin), self.assertRaises(InvalidEvidence): load_io(mapping, pin)

    def test_native_manifest_record_creation_is_canonical_and_byte_sha_checked(self):
        f = self.fixture()
        spec = importlib.util.spec_from_file_location('canonical_native_run', COVERAGE_DIR/'native/run.py')
        native = importlib.util.module_from_spec(spec); spec.loader.exec_module(native)
        out = f.physical / 'native-created'
        shutil.copytree(f.physical/'native', out)
        from unit_native_roles import rebind_unit_execution
        rebind_unit_execution(out,f.workspace,f.origin/'native-created')
        (out/'run-manifest.json').rename(out/'UNIT-origin-manifest.json')
        before = checked_json({'path':str(f.origin/'native/source-before.json'), 'sha256': artifact(f.physical/'native/source-before.json')['sha256']}, io=f.io)
        generated = native.producer(out, before, f.plan['compiler'], io=f.io)
        self.assertTrue(all(record['path'].startswith(str(f.origin)) for record in generated['objects']+generated['profiles']))
        validate_native(generated, f.plan, io=f.io)
        for record in generated['objects']+generated['profiles']:
            self.assertEqual(hashlib.sha256(f.io.physical(record['path']).read_bytes()).hexdigest(), record['sha256'])
