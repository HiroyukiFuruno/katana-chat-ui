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


class V8CaptureDriverTests(unittest.TestCase):
    def test_driver_returns_actual_one_and_keeps_separate_streams_and_argv(self):
        from capture_driver import run_capture
        import subprocess
        environment={'GITHUB_ACTIONS':'true','GITHUB_EVENT_NAME':'pull_request',
            'GITHUB_REPOSITORY':'yukiyukiyukihiro/katana-chat-ui','GITHUB_JOB':'mac-workspace-all-features',
            'GITHUB_RUN_ID':'40','GITHUB_RUN_ATTEMPT':'2'}
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve();output=root/'tmp/coverage-required/mac-40-2'
            def child(argv,*,stdout,stderr,**kwargs):
                stdout.write(b'UNIT preserved output');return subprocess.CompletedProcess(argv,1)
            with patch.dict('os.environ',environment),patch('capture_driver.head',return_value='a'*40),patch('capture_driver.subprocess.run',side_effect=child):
                self.assertEqual(run_capture(output,root),1)
            record=json.loads((output/'capture-invocation.json').read_text())
            self.assertEqual((record['exit'],record['context']['run_attempt']),(1,2))
            self.assertEqual(Path(record['stdout']['path']).read_bytes(),b'UNIT preserved output')
            self.assertEqual(Path(record['stderr']['path']).read_bytes(),b'')
            self.assertEqual(record['argv'][-1],str(output/'measurement'))
