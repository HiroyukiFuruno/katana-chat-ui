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

    def test_native_bootstrap_installs_only_evidence_and_keeps_source_readonly(self):
        f=self.f;stage=f.f.workspace/'tmp/coverage-required/native-bootstrap/unit';runner=self.root/'runner-temp';runner.mkdir()
        with patch('native_bootstrap.download_archive',side_effect=f.download):binding,restored=stage_bootstrap(f.client,18,f.head,stage,f.f.workspace)
        before={name:artifact(f.f.workspace/name)['sha256'] for name in f.f.snapshot}
        with patch('execution_authority.subprocess.run',side_effect=f.git.run):
            authority=GitAuthority(f.f.workspace,f.head)
            ready=install_bootstrap(f.client,binding,restored,stage,f.f.workspace,runner/'fresh',runner,authority,trusted_root=CODE_ROOT)
        self.assertEqual(ready['source_snapshot']['sha256'],f.pins['source_snapshot'])
        self.assertEqual({name:artifact(f.f.workspace/name)['sha256'] for name in f.f.snapshot},before)
        self.assertTrue(Path(ready['io_bindings']).is_file())
