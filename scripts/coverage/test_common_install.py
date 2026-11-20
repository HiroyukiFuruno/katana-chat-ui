"""UNIT physical relocation uses immutable records; no Git/build/tool is executed."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from common import LOCKS,FIXTURE,artifact
from chain_native import install_mac
from artifacts import InvalidEvidence


class CommonInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.source=self.root/'native-S';self.source.mkdir();self.logical=self.root/'canonical-Mac-S';self.tools=self.root/'canonical-Mac-tools'
        self.hashes={};self.modes={};self.files={};self.flat=self.source/'tmp/coverage-required/received/mac';self.flat.mkdir(parents=True)
        for name in sorted(LOCKS|{FIXTURE,'src/code.rs'}):
            target=self.source/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text('UNIT source '+name)
            self.hashes[name]=hashlib.sha256(target.read_bytes()).hexdigest();self.modes[name]='100644'
            self.add(str(self.logical/name),target.read_bytes())
        prefix=self.logical/'tmp/coverage-required/mac/123-1'
        self.source_record=self.add(str(prefix/'source-before.json'),(json.dumps(self.hashes,ensure_ascii=False,indent=2)+'\n').encode())
        self.mode_record=self.add(str(prefix/'source-modes.json'),json.dumps(self.modes).encode())
        self.original_json=b'{"original_paths": "/canonical/Mac", "UNIT": true}\n';self.add(str(prefix/'unchanged.json'),self.original_json)
        for name in ('llvm-cov','llvm-profdata'):self.add(str(self.tools/name),b'UNIT Mac tool, NEVER EXECUTED',mode='100755')
        self.packet={'workspace':str(self.logical),'canonical_roots':sorted(map(str,(self.logical,self.tools))),
            'source_snapshot':self.source_record,'source_modes':self.mode_record,'context':{'run_id':123,'run_attempt':1}}
        self.restored={'mac':{'files':self.files}};self.stage=self.root/'installed/123-1'

    def add(self,canonical,raw,mode='100644'):
        path=self.flat/str(len(self.files));path.write_bytes(raw);path.chmod(0o755 if mode=='100755' else 0o644)
        row={'physical':str(path),'sha256':artifact(path)['sha256'],'size':len(raw),'mode':mode};self.files[canonical]=row
        return {'path':canonical,'sha256':row['sha256']}

    def install(self):
        listing=('\0'.join(self.hashes)+'\0').encode()
        with patch('common.subprocess.check_output',return_value=listing):return install_mac(self.restored,self.packet,self.source,self.stage)

    def test_actual_install_maps_source_and_external_tools_without_nested_roots_or_JSON_rewrite(self):
        before={name:dict(row) for name,row in self.files.items()};io,_,hashes,modes=self.install()
        self.assertEqual(hashes,self.hashes);self.assertEqual(modes,self.modes)
        self.assertEqual(io.physical(self.logical/'src/code.rs'),self.source/'src/code.rs')
        actual=io.physical(self.tools/'llvm-cov');self.assertFalse(actual.is_relative_to(self.source))
        self.assertEqual(actual.read_bytes(),b'UNIT Mac tool, NEVER EXECUTED')
        self.assertEqual(io.physical(self.logical/'tmp/coverage-required/mac/123-1/unchanged.json').read_bytes(),self.original_json)
        self.assertEqual(self.files,before)
        for name,row in before.items():self.assertEqual(hashlib.sha256(Path(row['physical']).read_bytes()).hexdigest(),row['sha256'])

    def test_changed_actual_source_or_mode_is_rejected_before_copy(self):
        path=self.source/'src/code.rs';path.write_text('UNIT changed source')
        with self.assertRaises(InvalidEvidence):self.install()
        self.assertFalse(self.stage.exists())
        path.write_text('UNIT source src/code.rs');path.chmod(0o755)
        with self.assertRaises(InvalidEvidence):self.install()

    def test_external_tool_root_nested_in_source_is_rejected_before_write(self):
        self.stage=self.source/'tmp/coverage-required/unsafe-external/123-1'
        with self.assertRaisesRegex(InvalidEvidence,'overlaps'):self.install()
        self.assertFalse(self.stage.exists())

    def test_omitted_extra_alias_or_old_attempt_roots_fail_closed(self):
        self.packet['canonical_roots'].remove(str(self.tools))
        with self.assertRaises(InvalidEvidence):self.install()
        self.packet['canonical_roots']=sorted([str(self.logical),str(self.tools),str(self.root/'unused')])
        with self.assertRaises(InvalidEvidence):self.install()
        self.packet['canonical_roots']=sorted([str(self.logical),str(self.tools)]);self.packet['context']['run_attempt']=2
        with self.assertRaises(InvalidEvidence):self.install()

    def test_transferred_symlink_or_rehashed_writable_source_path_is_not_installed(self):
        row=self.files[str(self.logical/'src/code.rs')];physical=Path(row['physical']);link=physical.with_name('UNIT-symlink');link.symlink_to(physical);row['physical']=str(link)
        with self.assertRaises(InvalidEvidence):self.install()
        row['physical']=str(physical)
        self.add(str(self.logical/'scripts/coverage/injected.py'),b'UNIT untrusted injected code')
        with self.assertRaises(InvalidEvidence):self.install()
        self.assertFalse((self.source/'scripts/coverage/injected.py').exists())
