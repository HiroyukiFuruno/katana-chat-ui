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


class CanonicalIOTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.home = Path(self.directory.name)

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
        spec = importlib.util.spec_from_file_location('canonical_native_run', Path(__file__).parent/'native/run.py')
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

    def test_native_source_identity_uses_same_canonical_snapshot_on_physical_checkout(self):
        f = self.fixture()
        spec = importlib.util.spec_from_file_location('canonical_native_source', Path(__file__).parent/'native/run.py')
        native = importlib.util.module_from_spec(spec); spec.loader.exec_module(native)
        options = native.parse_args(['out', '--source-snapshot', f.plan['source_snapshot']['path'],
            '--source-snapshot-sha256', f.plan['source_snapshot']['sha256'], '--reviewed-anchor',f.anchor_record['path'],
            '--reviewed-anchor-sha256',f.anchor_record['sha256']])
        actual_workspace = f.io.physical(f.workspace)
        with patch.object(native,'ROOT',actual_workspace), patch.object(native,'__file__',str(actual_workspace/'scripts/coverage/native/run.py')), \
             patch.object(native.subprocess,'check_output',return_value=b'UNIT head'):
            identity = native.source_identity(options, io=f.io)
        self.assertEqual(identity['source_snapshot'], f.plan['source_snapshot'])
        self.assertEqual(identity['files'], f.snapshot)
        self.assertEqual(set(identity['locks']), LOCKS)
        self.assertEqual(identity['native_test_infra'][FIXTURE], f.snapshot[FIXTURE])

    def test_external_mapping_replacement_during_unit_collection_rejected(self):
        f = self.fixture()
        mapping = self.home / 'mapping.json'
        mapping.write_text(json.dumps({'schema':'coverage-canonical-io-v1',
            'canonical_roots':list(map(str,f.io.bindings)),
            'bindings':{str(k):str(v) for k,v in f.io.bindings.items()}}))
        bound = load_io(mapping, hashlib.sha256(mapping.read_bytes()).hexdigest())
        def changed(argv, **kwargs):
            result = f.unit_llvm(argv, **kwargs)
            mapping.write_text(mapping.read_text()+' ')
            return result
        with patch('llvm_tools.subprocess.run',side_effect=changed), self.assertRaisesRegex(InvalidEvidence,'binding changed'):
            collect(f.plan, f.origin/'changed-output', f.plan_record, f.anchor_record['sha256'], io=bound)
        self.assertFalse((f.physical/'changed-output/result.json').exists())

    def test_mapped_collector_cannot_omit_resolver_at_a_nested_read(self):
        f = self.fixture()
        with patch('collector.checked_json',side_effect=lambda record, **kwargs: checked_json(record)), \
             patch('llvm_tools.subprocess.run') as invoked, self.assertRaisesRegex(InvalidEvidence,'omitted explicit'):
            collect(f.plan, f.origin/'omitted-output', f.plan_record, f.anchor_record['sha256'], io=f.io)
        invoked.assert_not_called()
        self.assertFalse((f.physical/'omitted-output').exists())

    def test_mapped_cli_external_pins_prepare_without_rewriting_reviewed_inputs(self):
        from contextlib import redirect_stdout, redirect_stderr
        import io as streams
        from matrix import main
        f = self.fixture()
        mapping = self.home / 'mapping.json'
        mapping.write_text(json.dumps({'schema':'coverage-canonical-io-v1',
            'canonical_roots':list(map(str,f.io.bindings)),
            'bindings':{str(k):str(v) for k,v in f.io.bindings.items()}}))
        args = ['prepare-reviewed','--anchor',f.anchor_record['path'],'--anchor-sha256',f.anchor_record['sha256'],
            '--output',str(f.origin/'prepared.json'),'--io-bindings',str(mapping),
            '--io-bindings-sha256',hashlib.sha256(mapping.read_bytes()).hexdigest()]
        with redirect_stdout(streams.StringIO()): self.assertEqual(main(args),0)
        f.assert_original_bytes(self)
        with redirect_stderr(streams.StringIO()), patch('llvm_tools.subprocess.run') as invoked:
            self.assertEqual(main(args[:-1]+['0'*64]),2)
        invoked.assert_not_called()

    def test_relocated_zero_covered_unit_json_remains_failed_fixed_gate(self):
        f = UnitFixture(self.home, counter=0)
        with patch('llvm_tools.subprocess.run',side_effect=f.unit_llvm):
            result=collect(f.plan,f.origin/'failed-output',f.plan_record,f.anchor_record['sha256'],io=f.io)
        self.assertEqual((result['count'],result['covered'],result['uncovered'],result['exit']),(1,0,1,1))
        self.assertFalse(result['admission'])
        f.assert_original_bytes(self)

    def test_matching_rust_directory_is_not_silently_omitted(self):
        f = self.fixture()
        directory = f.io.physical(f.workspace / sorted(MEMBERS)[0] / 'src/extra.rs')
        directory.mkdir()
        with self.assertRaisesRegex(InvalidEvidence,'omitted/added'):
            validate(f.plan,f.anchor_record['sha256'],io=f.io)

    def test_relocated_collector_refuses_source_and_profile_output_overlap(self):
        f = self.fixture()
        for output in (f.workspace / sorted(MEMBERS)[0] / 'new-output',
                       f.origin / 'native/native-profiles/new-output'):
            with self.subTest(output=output), patch('llvm_tools.subprocess.run') as invoked, \
                 self.assertRaisesRegex(InvalidEvidence,'overlaps'):
                collect(f.plan,output,f.plan_record,f.anchor_record['sha256'],io=f.io)
            invoked.assert_not_called()
            self.assertFalse(f.io.physical(output).exists())

    def test_mapped_common_command_and_source_snapshot_use_physical_bytes(self):
        import subprocess
        from common import command, snapshot, source_modes, successful, evidence_text
        f = self.fixture()
        logical_out=f.origin/'common-unit-output';f.io.physical(logical_out).mkdir()
        def unit_command(argv,stdout,stderr,**kwargs):
            self.assertEqual(kwargs['cwd'],f.io.physical(f.workspace))
            stdout.write(b'UNIT output')
            return subprocess.CompletedProcess(argv,0)
        with patch('common.subprocess.run',side_effect=unit_command):
            record=command(f.workspace,logical_out,'unit',['UNIT','not real tool'],io=f.io)
        self.assertTrue(record['stdout']['path'].startswith(str(f.origin)))
        successful(record,diagnostics=True,io=f.io)
        self.assertIn('UNIT output',evidence_text(record,io=f.io))
        names='\0'.join(sorted(f.snapshot))+'\0'
        with patch('common.subprocess.check_output',return_value=names.encode()) as git:
            self.assertEqual(snapshot(f.workspace,io=f.io),f.snapshot)
        self.assertEqual(git.call_args.kwargs['cwd'],f.io.physical(f.workspace))
        self.assertEqual(set(source_modes(f.workspace,f.snapshot,io=f.io)),set(f.snapshot))

    def test_mapped_root_receipt_and_linked_review_rechecked_without_new_identity(self):
        from common import PRODUCERS
        from review_pins import PinnedReview,collect_pinned
        f=self.fixture()
        logical_review=f.origin/'plan-review.md'
        f.io.physical(logical_review).write_text('UNIT plan review')
        review={'schema':'root-coverage-review-v1','scope':'workspace/all-features',
            'candidate_head':None,'base_head':'b'*40,'draft_pr':None,'required_producers':list(PRODUCERS),
            'anchor':f.anchor_record,'source_snapshot':f.anchor['source_snapshot'],'plan':f.plan_record,
            'reviews':{'anchor':f.anchor['review_evidence'],'plan':artifact(logical_review,io=f.io)}}
        path=f.origin/'receipt.json';save_json(path,review,io=f.io);record=artifact(path,io=f.io)
        pins={k:review[k]['sha256'] for k in ('anchor','source_snapshot','plan')}
        frozen=PinnedReview(path,record['sha256'],pins,io=f.io)
        self.assertEqual(frozen.receipt,record)
        self.assertTrue(all(not name.startswith('/artifacts/') for name in frozen.records))
        self.assertTrue(all(item['path'] in frozen.records for producer in f.plan['producers'] for item in producer['profiles']))
        def changed():f.io.physical(logical_review).write_text('UNIT changed')
        with self.assertRaises(InvalidEvidence):collect_pinned(frozen,changed)
        self.assertEqual(frozen.receipt,record)

    def test_mapped_committed_candidate_checks_all_source_blobs_and_modes(self):
        import subprocess
        from common import source_modes
        from commit_binding import bind_reviewed_candidate
        f=self.fixture()
        executable='scripts/coverage/native/run.py'
        f.io.physical(f.workspace/executable).chmod(0o755)
        modes=source_modes(f.workspace,f.snapshot,io=f.io)
        self.assertEqual(modes[executable],'100755')
        head='a'*40
        names=sorted(f.snapshot)
        data={name:f.io.physical(f.workspace/name).read_bytes() for name in names}
        oids={name:hashlib.sha1(('UNIT '+name).encode()).hexdigest() for name in names}
        tree_modes=dict(modes)
        def git_output(argv,**kwargs):
            self.assertEqual(kwargs['cwd'],f.io.physical(f.workspace))
            if argv[1]=='ls-files':return ('\0'.join(names)+'\0').encode()
            if argv[1]=='status':return ''
            if argv[1]=='ls-tree':return b''.join((tree_modes[name]+' blob '+oids[name]+'\t'+name+'\0').encode() for name in names)
            if argv==['git','rev-parse','HEAD']:return head
            self.assertEqual(argv,['git','rev-parse',head+'^{tree}'])
            return 'd'*40
        def git_batch(argv,**kwargs):
            self.assertEqual(kwargs['cwd'],f.io.physical(f.workspace))
            inverse={oid:name for name,oid in oids.items()}
            payload=b''.join((oid+' blob '+str(len(data[inverse[oid]]))+'\n').encode()+data[inverse[oid]]+b'\n' for oid in kwargs['input'].decode().splitlines())
            return subprocess.CompletedProcess(argv,0,stdout=payload,stderr=b'')
        review={'candidate_head':head,'base_head':'b'*40}
        with patch('subprocess.check_output',side_effect=git_output),patch('subprocess.run',side_effect=git_batch):
            result=bind_reviewed_candidate(f.workspace,review,f.snapshot,modes,io=f.io)
            self.assertEqual(result['paths'],len(f.snapshot))
            self.assertTrue(result['all_candidate_blobs_sha256_match'])
            self.assertTrue(result['all_modes_match'])
            tree_modes[executable]='100644'
            with self.assertRaisesRegex(InvalidEvidence,'mode differs'):
                bind_reviewed_candidate(f.workspace,review,f.snapshot,modes,io=f.io)
            tree_modes[executable]='100755'
            data['Cargo.lock']+=b'UNIT wrong committed blob'
            with self.assertRaisesRegex(InvalidEvidence,'blob differs'):
                bind_reviewed_candidate(f.workspace,review,f.snapshot,modes,io=f.io)

    def test_mapped_llvm_lexical_source_alias_preserves_json_and_rejects_symlink(self):
        from coverage_data import source_identity
        f=self.fixture()
        original=f.source_name
        logical_source=Path(original)
        alias_dir=f.io.physical(logical_source.parent/'alias')
        alias_dir.mkdir()
        raw=str(logical_source.parent/'alias'/'..'/logical_source.name)
        value=f.export(1)
        value['data'][0]['files'][0]['filename']=raw
        value['data'][0]['functions'][0]['filenames']=[raw]
        before=json.dumps(value)
        source_identity(value,str(f.workspace),f.snapshot,io=f.io)
        self.assertEqual(json.dumps(value),before)
        alias_dir.rename(alias_dir.with_name('alias-finished'))
        alias_dir.symlink_to(self.home,target_is_directory=True)
        with self.assertRaisesRegex(InvalidEvidence,'alias symlink/escape'):
            source_identity(value,str(f.workspace),f.snapshot,io=f.io)
