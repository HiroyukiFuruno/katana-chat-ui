"""UNIT actual V7 entry rejects absent or substituted source/code/Git authorities."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from common import InvalidEvidence,artifact,source_modes
from unit_v7_fixture import V7Fixture,CODE_ROOT,object_oid
from unit_transport_fixture import PREFIX
from github_binding import PIN_MARKER
from native_bootstrap import verify_bootstrap,stage_bootstrap,install_bootstrap,MARKER
from v7_binding import verify_v7_complete_transport
from transport_v6 import fetch_complete
from transport_v7 import prepare_ready
from execution_authority import GitAuthority,CodeAuthority


class V7EntryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.f=V7Fixture(self.root)

    def fetch(self):
        f=self.f
        with patch('transport_v6.download_archive',side_effect=f.download):
            fetch_complete(f.client,8,f.head,f.staging,self.root,verify_binding=verify_v7_complete_transport)

    def prepare(self):
        f=self.f
        with patch('execution_authority.subprocess.run',side_effect=f.git.run):
            return prepare_ready(f.client,8,f.head,f.staging,f.output,self.root,f.f.workspace,trusted_root=CODE_ROOT)

    def test_actual_entry_runs_full_semantics_and_real_code_plus_fixture_git_authority(self):
        self.fetch();result,io,authority=self.prepare()
        self.assertFalse(result['formal_admission'])
        self.assertEqual(result['semantic_authority']['candidate']['candidate_head'],self.f.head)
        self.assertTrue(result['semantic_authority']['candidate']['all_candidate_blobs_sha256_match'])
        self.assertTrue(result['semantic_authority']['code_authority']['files'])
        self.assertTrue((self.f.output/'transport-ready.json').is_file())
        self.assertTrue(self.f.git.calls)

    def test_bootstrap_primary_verification_does_not_require_final_native_or_final_handoff(self):
        f=self.f;native=f.client.payload()['producers'][1]
        f.client.data.pop(PREFIX+'/issues/comments/8')
        f.client.data.pop(PREFIX+'/actions/runs/'+str(native['run_id']))
        f.client.data.pop(PREFIX+'/actions/artifacts/'+str(native['artifact_id']))
        binding=verify_bootstrap(f.client,18,f.head)
        self.assertEqual(binding['pins']['source_snapshot'],f.pins['source_snapshot'])
        self.assertFalse(binding['formal_admission'])

    def test_final_native_dispatch_without_independent_bootstrap_is_refused(self):
        f=self.f;payload=f.client.payload();payload.pop('bootstrap');f.client.set_payload(payload)
        with self.assertRaises(InvalidEvidence):verify_v7_complete_transport(f.client,8,f.head,f.pins)
        self.assertFalse((f.output/'transport-ready.json').exists())

    def test_bootstrap_wrong_source_anchor_head_repo_or_parent_comment_is_refused(self):
        f=self.f;path=PREFIX+'/issues/comments/18';old=deepcopy(f.client.data[path])
        for change in [{'candidate_head':'0'*40},{'repository':'wrong/repo'},{'pins':{'anchor':'0'*64,'source_snapshot':f.pins['source_snapshot']}}]:
            payload=dict(f.bootstrap_payload,**change);f.client.data[path]=dict(old,body=MARKER+json.dumps(payload))
            with self.subTest(change=change),self.assertRaises(InvalidEvidence):verify_bootstrap(f.client,18,f.head)
        f.client.data[path]=dict(old,issue_url='https://api.github.com/repos/wrong/repo/issues/7')
        with self.assertRaises(InvalidEvidence):verify_bootstrap(f.client,18,f.head)

    def test_missing_candidate_git_directory_is_refused_before_ready(self):
        self.fetch();other=self.root/'no-git';other.mkdir()
        with self.assertRaises(InvalidEvidence):prepare_ready(self.f.client,8,self.f.head,self.f.staging,self.f.output,self.root,other,trusted_root=CODE_ROOT)
        self.assertFalse((self.f.output/'transport-ready.json').exists())

    def test_dirty_candidate_authority_worktree_is_refused_by_ready_entry(self):
        self.fetch();f=self.f;f.git.dirty=True
        with self.assertRaises(InvalidEvidence):self.prepare()
        self.assertFalse((f.output/'transport-ready.json').exists())

    def test_wrong_candidate_git_head_is_rejected_by_real_entry(self):
        self.fetch();self.f.git.head='0'*40
        with self.assertRaisesRegex(InvalidEvidence,'different candidate HEAD'):self.prepare()
        self.assertFalse((self.f.output/'transport-ready.json').exists())

    def test_trusted_module_bytes_and_mode_substitution_are_rejected(self):
        import shutil
        f=self.f
        for kind in ('bytes','mode'):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as directory:
                copy=Path(directory).resolve();shutil.copytree(CODE_ROOT/'scripts/coverage',copy/'scripts/coverage');shutil.copytree(CODE_ROOT/'scripts/verification',copy/'scripts/verification')
                target=copy/'scripts/coverage/common.py'
                if kind=='bytes':target.write_bytes(target.read_bytes()+b'\n# UNIT changed bytes\n')
                else:target.chmod(0o755 if not target.stat().st_mode&0o100 else 0o644)
                with self.assertRaisesRegex(InvalidEvidence,'module bytes/mode differ'):
                    CodeAuthority(copy,f.f.snapshot,source_modes(f.f.workspace,f.f.snapshot))

    def test_candidate_source_mode_or_bytes_are_checked_in_real_entry(self):
        self.fetch();path=self.f.f.workspace/'Cargo.lock';path.write_bytes(b'UNIT changed candidate lock')
        with self.assertRaises(InvalidEvidence):self.prepare()
        self.assertFalse((self.f.output/'transport-ready.json').exists())

    def test_substituted_restored_lock_is_rejected_by_ready_entry(self):
        self.fetch();f=self.f;data=json.loads((f.staging/'restored.json').read_text())
        canonical=str(f.f.workspace/'Cargo.lock');physical=Path(data['native']['files'][canonical]['physical']);physical.write_bytes(b'UNIT substituted restored lock')
        with self.assertRaises(InvalidEvidence):self.prepare()
        self.assertFalse((f.output/'transport-ready.json').exists())

    def test_changed_source_snapshot_is_rejected_after_materialize(self):
        # The semantic layer is the actual function called by prepare_ready, never mocked.
        self.fetch();result,io,authority=self.prepare()
        from semantic_ready import semantic_ready
        with patch('execution_authority.subprocess.run',side_effect=self.f.git.run):
            source=io.physical(self.f.f.anchor['source_snapshot']['path']);source.write_text('{}')
            with self.assertRaises(InvalidEvidence):semantic_ready(result,CODE_ROOT,authority,io=io)

    def test_trusted_code_authority_is_not_restored_data_or_an_unbound_directory(self):
        self.fetch();other=self.root/'wrong-code';other.mkdir()
        with patch('execution_authority.subprocess.run',side_effect=self.f.git.run),self.assertRaises(InvalidEvidence):
            prepare_ready(self.f.client,8,self.f.head,self.f.staging,self.f.output,self.root,self.f.f.workspace,trusted_root=other)
        self.assertFalse((self.f.output/'transport-ready.json').exists())

    def test_git_object_bytes_oid_and_modes_are_not_trusted_from_mock_metadata(self):
        f=self.f
        with patch('execution_authority.subprocess.run',side_effect=f.git.run):
            authority=GitAuthority(f.f.workspace,f.head);kind,raw=f.git.objects[f.head];f.git.objects[f.head]=(kind,raw+b'UNIT forged')
            with self.assertRaisesRegex(InvalidEvidence,'object bytes'):authority.bind(f.f.snapshot,source_modes(f.f.workspace,f.f.snapshot))

    def test_git_authority_rejects_store_symlinks_changed_metadata_and_nonreadonly_argv(self):
        f=self.f
        with patch('execution_authority.subprocess.run',side_effect=f.git.run):
            authority=GitAuthority(f.f.workspace,f.head)
            with self.assertRaises(InvalidEvidence):authority.invoke(['cat-file','--filters','HEAD:Cargo.toml'])
            (f.f.workspace/'.git/HEAD').write_text('UNIT different store')
            with self.assertRaises(InvalidEvidence):authority.verify()

    def test_root_rehashed_missing_seventh_lock_or_member_still_fails_real_semantic_entry(self):
        from unit_v7_fixture import narrow_fixture
        for label,mutation in [('lock',lambda value:narrow_fixture(value,lock='Cargo.lock')),
                               ('member',lambda value:narrow_fixture(value,member=True))]:
            with self.subTest(kind=label),tempfile.TemporaryDirectory() as directory:
                f=V7Fixture(Path(directory).resolve(),mutate=mutation)
                with patch('transport_v6.download_archive',side_effect=f.download):
                    fetch_complete(f.client,8,f.head,f.staging,Path(directory).resolve(),verify_binding=verify_v7_complete_transport)
                with patch('execution_authority.subprocess.run',side_effect=f.git.run),self.assertRaises(InvalidEvidence):
                    prepare_ready(f.client,8,f.head,f.staging,f.output,Path(directory).resolve(),f.f.workspace,trusted_root=CODE_ROOT)
                self.assertFalse((f.output/'transport-ready.json').exists())

    def test_loaded_semantic_function_import_substitution_is_refused(self):
        self.fetch()
        with patch('semantic_ready.required_scope',lambda *args,**kwargs:None),self.assertRaisesRegex(InvalidEvidence,'import binding changed'):
            self.prepare()
        self.assertFalse((self.f.output/'transport-ready.json').exists())

    def test_candidate_source_executable_mode_substitution_is_refused(self):
        self.fetch();path=self.f.f.workspace/'Cargo.lock';path.chmod(0o755)
        with self.assertRaisesRegex(InvalidEvidence,'bytes/mode differ'):self.prepare()
        self.assertFalse((self.f.output/'transport-ready.json').exists())

    def test_checked_collector_uses_bound_trusted_code_and_same_official_unit_json(self):
        self.fetch();f=self.f;result,io,authority=self.prepare()
        from admission_execution import collect_checked
        f.f.physical=io.physical(f.f.origin)
        def unit_command(argv,*args,**kwargs):
            return f.git.run(argv,*args,**kwargs) if argv[0]=='/usr/bin/git' else f.f.unit_llvm(argv,*args,**kwargs)
        output=f.f.workspace/'tmp/coverage-required/collector/UNIT'
        with patch('admission_execution.sys.platform','darwin'),patch('subprocess.run',side_effect=unit_command):
            receipt,status=collect_checked(result,CODE_ROOT,authority,output,io=io)
        self.assertEqual(status,0);self.assertFalse(receipt['formal_admission'])
        self.assertEqual(receipt['uncovered'],0)
        self.assertTrue(io.physical(output/'executing-code-authority.json').is_file())
