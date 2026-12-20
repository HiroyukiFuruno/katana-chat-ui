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


COVERAGE_DIR = Path(__file__).resolve().parents[1]

class CanonicalIOTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.home = Path(self.directory.name).resolve()

    def fixture(self, relocate=True):
        return UnitFixture(self.home, relocate)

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
