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


class V8EntryTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name).resolve();self.f=V8Fixture(self.root)

    def fetch(self):
        f=self.f
        with patch('transport_v6.download_archive',side_effect=f.download):
            return fetch_complete(f.client,8,f.head,f.staging,f.root,verify_binding=verify_v8_complete_transport)

    def prepare(self):
        f=self.f
        with patch('execution_authority.subprocess.run',side_effect=f.git.run):
            return prepare_ready(f.client,8,f.head,f.staging,f.output,f.root,f.f.workspace,trusted_root=CODE_ROOT)

    def test_source_declared_class_method_forged_wraps_is_rejected(self):
        self.fetch()
        from io_paths import CanonicalIO
        original=CanonicalIO.physical
        @wraps(original)
        def forged(*args,**kwargs):return original(*args,**kwargs)
        with patch.object(CanonicalIO,'physical',forged),self.assertRaises(InvalidEvidence):self.prepare()
        self.assertFalse((self.f.output/'transport-ready.json').exists())

    def test_collector_and_executing_import_alias_forged_wrapper_is_rejected(self):
        self.fetch()
        import collector,admission_execution
        original=collector.collect
        @wraps(original)
        def forged(*args,**kwargs):return original(*args,**kwargs)
        with patch.object(collector,'collect',forged),patch.object(admission_execution,'collect',forged),self.assertRaises(InvalidEvidence):self.prepare()
        self.assertFalse((self.f.output/'transport-ready.json').exists())

    def test_normal_io_operation_io_method_and_contextmanager_chains_are_observed(self):
        self.fetch();result,_,_=self.prepare()
        chains=result['semantic_authority']['code_authority']['wrapper_chains'].values()
        names={name for chain in chains for _,name in chain}
        for name in ('io_operation.<locals>.wrapped','io_method.<locals>.wrapped','contextmanager.<locals>.helper'):
            self.assertIn(name,names)
