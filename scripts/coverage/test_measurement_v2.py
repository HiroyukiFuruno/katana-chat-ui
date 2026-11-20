"""UNIT V2 completeness is distinct from the unchanged official integer gate."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess
from artifacts import InvalidEvidence,artifact
from measurement_v2 import complete_mac,TRACE0
from coverage_data import strict_gate
from unit_measurement_v2 import complete_fixture
from tool_authority import ToolAuthority


class MeasurementV2Tests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.f,self.run,self.capture=complete_fixture(self.root)

    def validate(self):return complete_mac(self.f.anchor)
    def write(self):
        self.capture['run']=self.f.file('measurement-run-v2.json',self.run)
        self.f.anchor['baseline']['capture']=self.f.file('measurement-capture-v2.json',self.capture)

    def test_below_threshold_is_complete_but_never_claimed_as_quality_success(self):
        result=self.validate();self.assertTrue(result['measurement_complete']);self.assertFalse(result['quality_admission'])
        self.assertFalse(strict_gate(json.loads(Path(self.f.anchor['baseline']['json']['path']).read_text()))['admission'])
        self.assertIn('--no-report',TRACE0);self.assertNotIn('mac-gate',self.run['commands'])

    def test_failed_test_wrong_feature_flags_and_unexpected_LLVM_diagnostic_are_rejected(self):
        original=deepcopy(self.run)
        changes=[lambda v:v['commands']['trace0'].update(exit=1),lambda v:v['commands']['trace0']['argv'].remove('--all-features'),
            lambda v:v['commands']['llvm_cov'].update(stderr=self.f.file('UNIT-error.stderr','UNIT error'))]
        for change in changes:
            self.run=deepcopy(original);change(self.run);self.write()
            with self.subTest(change=change),self.assertRaises(InvalidEvidence):self.validate()

    def test_normal_Cargo_status_logs_are_preserved_and_do_not_reject_complete_measurement(self):
        status='   Compiling unit v0.2.3 (/UNIT)\n    Finished test profile [unoptimized] target(s)\n     Running unittests src/lib.rs\n'
        for name in ('trace0','trace1'):self.run['commands'][name]['stderr']=self.f.file('UNIT-'+name+'-cargo.stderr',status)
        self.write();self.assertTrue(self.validate()['measurement_complete'])
        for name in ('trace0','trace1'):self.assertEqual(Path(self.run['commands'][name]['stderr']['path']).read_text(),status)

    def test_all_existing_instrumentation_override_fields_remain_rejected(self):
        original=deepcopy(self.run)
        for key in ('CARGO_ENCODED_RUSTFLAGS','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER'):
            self.run=deepcopy(original);self.run['commands']['trace0']['environment'][key]='UNIT override';self.write()
            with self.subTest(key=key),self.assertRaises(InvalidEvidence):self.validate()

    def test_missing_or_stale_raw_and_false_quality_flag_are_rejected(self):
        original=deepcopy(self.run)
        for mode in ('missing','stale','quality'):
            self.run=deepcopy(original)
            if mode=='missing':self.run['raw_freshness'].clear()
            elif mode=='stale':next(iter(self.run['raw_freshness'].values()))['original_mtime_ns']=1
            else:self.run['quality_admission']=True
            self.write()
            with self.subTest(mode=mode),self.assertRaises(InvalidEvidence):self.validate()

    def test_compiler_tools_or_subject_modes_cannot_be_relabelled(self):
        self.run['commands']['rustc']['stdout']=self.f.file('UNIT-wrong-compiler.txt','release: 1.99.1')
        self.write()
        with self.assertRaises(InvalidEvidence):self.validate()


class InstalledToolAuthorityTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.paths={name:self.root/binary for name,binary in [('llvm_cov','llvm-cov'),('llvm_profdata','llvm-profdata')]}
        for path in self.paths.values():path.write_bytes(b'UNIT Linux executable, never run');path.chmod(0o755)
        self.versions={name:'LLVM 22.1.6-rust-1.97.1-stable\nDefault target: UNIT-linux' for name in self.paths}

    def test_cross_os_tool_bytes_are_independent_and_fixed_per_job(self):
        cap=ToolAuthority(self.paths,self.versions,'UNIT-linux');cap.verify()
        mac=self.root/'UNIT-Mac-original';mac.write_bytes(b'UNIT MachO original, never run')
        self.assertNotEqual(artifact(mac)['sha256'],cap.records['llvm_cov']['sha256'])
        self.assertEqual(cap.executable('llvm_cov'),self.paths['llvm_cov'])

    def test_changed_or_wrong_version_executor_is_rejected(self):
        cap=ToolAuthority(self.paths,self.versions,'UNIT-linux');self.paths['llvm_cov'].write_bytes(b'UNIT substituted')
        with self.assertRaises(InvalidEvidence):cap.verify()
        versions=dict(self.versions,llvm_cov='LLVM wrong')
        with self.assertRaises(InvalidEvidence):ToolAuthority(self.paths,versions,'UNIT-linux')
