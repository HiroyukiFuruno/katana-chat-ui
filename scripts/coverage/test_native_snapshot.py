"""UNIT filesystem only: executed RO binary has no writable artifact alias."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from artifacts import InvalidEvidence
from native.focus_stage import create_snapshot,verify_snapshot
from native_stages import execution_paths,stage_argv
from unit_native_roles import IMAGE


class IndependentSnapshotTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.workspace=Path(temporary.name).resolve();self.out=self.workspace/'artifacts';self.out.mkdir()
        self.source=self.out/'native_focus_contract';self.source.write_bytes(b'UNIT instrumented binary')
        self.digest=hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.target=self.workspace/'tmp/coverage-required/native-snapshots/123-1'

    def snapshot(self):return create_snapshot(self.source,self.target,self.workspace,self.out,self.digest)

    def test_snapshot_is_an_independent_inode_outside_every_runtime_rw_mount(self):
        saved,receipt=self.snapshot();self.assertFalse(saved.samefile(self.source));verify_snapshot(receipt,self.out)
        paths=execution_paths(str(self.workspace),str(self.out),'123-1')
        argv=stage_argv('focus',paths,IMAGE,str(self.workspace),'/UNIT/cargo',seal='a'*64,source_sha='b'*64)
        mounts=[argv[i+1] for i,v in enumerate(argv) if v=='--mount']
        writable=[v for v in mounts if not v.endswith(',readonly')]
        self.assertEqual(writable,[f'type=bind,src={self.out},dst=/artifacts',
                                  f'type=bind,src={self.out}/native-profiles,dst=/published-profiles'])
        self.assertTrue(any('src='+str(saved.parent)+',' in value and value.endswith(',readonly') for value in mounts))
        self.assertFalse(saved.is_relative_to(self.out));self.assertEqual(saved.read_bytes(),self.source.read_bytes())

    def test_writable_ancestor_child_and_symlink_targets_are_rejected(self):
        for writable in (self.target.parent,self.target/'child'):
            writable.mkdir(parents=True,exist_ok=True)
            with self.subTest(writable=writable),self.assertRaises(InvalidEvidence):
                create_snapshot(self.source,self.target,self.workspace,writable,self.digest)
        alias=self.workspace/'alias';alias.symlink_to(self.out,target_is_directory=True)
        with self.assertRaises(InvalidEvidence):create_snapshot(self.source,alias/'snapshot',self.workspace,self.out,self.digest)

    def test_hardlinked_replacement_is_rejected_even_with_identical_bytes(self):
        saved,receipt=self.snapshot();saved.rename(saved.with_suffix('.original'));os.link(self.source,saved)
        with self.assertRaises(InvalidEvidence):verify_snapshot(receipt,self.out)

    def test_snapshot_content_or_inode_substitution_is_rejected(self):
        saved,receipt=self.snapshot();saved.chmod(0o755);saved.write_bytes(b'UNIT replaced')
        with self.assertRaises(InvalidEvidence):verify_snapshot(receipt,self.out)

    def test_original_rw_copy_can_change_without_changing_executed_snapshot(self):
        saved,receipt=self.snapshot();self.source.write_bytes(b'UNIT RW alias changed')
        self.assertEqual(hashlib.sha256(saved.read_bytes()).hexdigest(),self.digest)
        verify_snapshot(receipt,self.out)
