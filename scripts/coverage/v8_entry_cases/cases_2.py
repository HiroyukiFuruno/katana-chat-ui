"""UNIT only: actual v8 entry, fixture Git/LLVM/GitHub; no live acceptance."""
from copy import deepcopy
from functools import wraps
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch
from common import InvalidEvidence,artifact
from unit_v8_fixture import V8Fixture,CODE_ROOT
from unit_transport_fixture import PREFIX
from transport_v6 import fetch_complete
from transport_v8 import prepare_ready
from v8_binding import verify_v8_complete_transport
from mac_measurement import facts
from native_bootstrap import stage_bootstrap,install_bootstrap
from execution_authority import GitAuthority


class V8PositiveSuccessTests(unittest.TestCase):
    def test_mac_zero_remains_valid_and_no_continue_on_error_is_added(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve();f=V8Fixture(root,threshold=0)
            with patch('transport_v6.download_archive',side_effect=f.download):fetch_complete(f.client,8,f.head,f.staging,root,verify_binding=verify_v8_complete_transport)
            with patch('execution_authority.subprocess.run',side_effect=f.git.run):result,io,authority=prepare_ready(f.client,8,f.head,f.staging,f.output,root,f.f.workspace,trusted_root=CODE_ROOT)
            self.assertEqual(result['complete_mac_measurement']['capture_exit'],0)
        workflow=(CODE_ROOT/'scripts/coverage/fixtures/legacy/coverage-matrix-candidate.yml').read_text()
        self.assertIn('capture_driver.py',workflow);self.assertIn('mac_measurement.py',workflow)
        self.assertIn('--input "$GITHUB_WORKSPACE/tmp/coverage-required/mac-',workflow)
        self.assertNotIn('continue-on-error',workflow)
