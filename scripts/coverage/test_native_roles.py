"""UNIT exact role/Cargo/native rejection; no real SDK/build/LLVM execution."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from artifacts import InvalidEvidence,artifact
from native_roles import ROLE_NAMES,build_argv,select_artifact,validate_build_roles,validate_artifact,role_sources
from native_evidence import validate_native
from unit_canonical_fixture import UnitFixture
from unit_native_roles import cargo_artifact


class NativeFourRoleTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.f=UnitFixture(self.root,False)

    def validate(self):
        return validate_native(self.f.plan['producers'][1],self.f.plan,io=self.f.io)

    def mutate(self,name,change):
        f=self.f;manifest_path=Path(f.plan['producers'][1]['evidence'][0]['path'])
        manifest=json.loads(manifest_path.read_text());row=next(r for r in manifest['evidence'] if Path(r['path']).name==name)
        body=json.loads(Path(row['path']).read_text());change(body);Path(row['path']).write_text(json.dumps(body))
        row['sha256']=artifact(Path(row['path']))['sha256'];manifest_path.write_text(json.dumps(manifest))
        f.plan['producers'][1]['evidence']=[artifact(manifest_path)]

    def test_actual_validator_accepts_exact_four_and_keeps_source_all_seven_members_locks(self):
        self.validate();f=self.f
        builds=json.loads((f.origin/'native/build-results.json').read_text())
        self.assertEqual([b['role'] for b in builds],list(ROLE_NAMES));self.assertEqual(len({b['binary_sha256'] for b in builds}),4)
        self.assertEqual(len(f.plan['producers'][1]['profiles']),5)
        self.assertEqual(len([n for n in f.snapshot if n.endswith('Cargo.lock')]),7)

    def test_old_two_roles_and_alias_role_are_rejected(self):
        for mode in ('two','alias'):
            builds=json.loads((self.f.origin/'native/build-results.json').read_text())
            if mode=='two':builds=builds[:2]
            else:builds[-1]['role']='manual-host-floem'
            with self.subTest(mode=mode),self.assertRaises(InvalidEvidence):validate_build_roles(builds)

    def test_every_actual_cargo_kind_manifest_source_name_and_profile_is_checked(self):
        for role in ROLE_NAMES:
            original=cargo_artifact(role);self.assertEqual(select_artifact([original],role),original)
            changes=[lambda v:v['target'].update(kind=['bin' if v['target']['kind']!=['bin'] else 'example']),
                lambda v:v.update(manifest_path='/workspace/wrong/Cargo.toml'),
                lambda v:v['target'].update(src_path='/workspace/tmp/ignored/consumer.rs'),
                lambda v:v['target'].update(name='wrong'),lambda v:v['profile'].update(test=not v['profile']['test'])]
            for change in changes:
                value=deepcopy(original);change(value)
                with self.subTest(role=role,change=change),self.assertRaises(InvalidEvidence):validate_artifact(value,role)
            with self.assertRaises(InvalidEvidence):select_artifact([original,deepcopy(original)],role)

    def test_test_executable_requires_the_matching_cargo_build_directory(self):
        role='ui_document_extent_contracts'
        original=cargo_artifact(role)
        for before,after in [
            ('/debug/', '/release/'), ('/katana-chat-ui/', '/other/'),
            ('/0123456789abcdef/', '/0123456789abcdee/'), ('/out/', '/out/../out/'),
            ('/out/', '//out/'), ('/out/', '/deps/'), ('-0123456789abcdef','-1234'),
            ('/build/katana-chat-ui/0123456789abcdef/out/', '/deps/'),
        ]:
            value=deepcopy(original)
            value['executable']=value['executable'].replace(before,after)
            with self.subTest(after=after),self.assertRaises(InvalidEvidence):
                validate_artifact(value,role)

    def test_build_argv_cannot_drop_locked_instrumentation_or_required_test(self):
        builds=json.loads((self.f.origin/'native/build-results.json').read_text())
        for role in ROLE_NAMES:
            value=deepcopy(builds);build=next(b for b in value if b['role']==role);build['argv'].remove('--locked')
            with self.subTest(role=role),self.assertRaises(InvalidEvidence):validate_build_roles(value)
        self.assertIn('--no-run',build_argv('ui_document_extent_contracts'))
        self.assertEqual(build_argv('native_focus_contract')[-3:],['--','-C','instrument-coverage'])

    def test_focus_helper_source_is_required_in_build_source_map(self):
        self.mutate('build-results.json',lambda rows:rows[-1]['source_files'].pop(role_sources('native_focus_contract')[-1]))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_failed_or_forced_focus_case_cannot_be_hidden_by_other_success(self):
        self.mutate('focus-probe-result.json',lambda p:p['cases'][1]['app_cleanup'].update(natural_exit=False,forced_cleanup={'signal':'SIGTERM'}))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_missing_case_or_wrong_profile_env_is_rejected(self):
        self.mutate('focus-probe-result.json',lambda p:p['cases'][1].update(LLVM_PROFILE_FILE='/tmp/old-%p.profraw'))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_wrong_artifact_payload_despite_rehashed_outer_receipts_is_rejected(self):
        self.mutate('build-results.json',lambda p:p[-1]['cargo_artifact']['target'].update(kind=['bin']))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_compiler_override_extra_flags_or_wrong_image_is_rejected(self):
        self.mutate('build-environment.json',lambda p:p.update(CARGO_ENCODED_RUSTFLAGS='--cfg mock'))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_ci_image_primary_identity_does_not_accept_private_tag_or_wrong_id(self):
        self.mutate('image-build-receipt.json',lambda p:p['commands'][3].update(argv=['docker','image','inspect','private:local']))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_document_extent_five_real_test_summary_is_required(self):
        path=self.f.origin/'native/document-extent-app.log';path.write_text('test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 5 filtered out;')
        # 外側SHAだけを追認しても、本文の全件実行条件を満たさない。
        manifest_path=Path(self.f.plan['producers'][1]['evidence'][0]['path']);manifest=json.loads(manifest_path.read_text())
        row=next(r for r in manifest['evidence'] if Path(r['path']).name==path.name);row.update(artifact(path))
        manifest_path.write_text(json.dumps(manifest));self.f.plan['producers'][1]['evidence']=[artifact(manifest_path)]
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_stale_raw_timestamp_is_rejected(self):
        self.mutate('focus-probe-result.json',lambda p:p['cases'][0]['profiles'][0].update(mtime_ns=1))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_wrong_case_pid_is_rejected(self):
        self.mutate('focus-probe-result.json',lambda p:p['cases'][0].update(pid=99999))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_env_i_cannot_drop_source_seal_or_add_override(self):
        self.mutate('container-focus.log.result.json',lambda p:p['argv'].insert(p['argv'].index('bash'),'RUSTFLAGS=--cfg=fake'))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_missing_after_seal_is_rejected(self):
        self.mutate('seal-exits.json',lambda p:p.pop('after_exit'))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_rehashed_focus_manifest_cannot_rebind_lock(self):
        self.mutate('focus-execution-manifest.json',lambda p:p['files']['consumer-lock'].update(sha256='0'*64))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_rehashed_build_cannot_rebind_source(self):
        self.mutate('build-results.json',lambda p:p[2].update(source_sha256='0'*64))
        with self.assertRaises(InvalidEvidence):self.validate()

    def test_rehashed_metadata_cannot_select_wrong_example(self):
        self.mutate('native_focus_contract-metadata.json',lambda p:p['packages'][0]['targets'][0].update(kind=['bin']))
        with self.assertRaises(InvalidEvidence):self.validate()
