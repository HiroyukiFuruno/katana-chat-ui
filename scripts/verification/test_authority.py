"""Keep lifecycle helpers inside the existing executing-code authority."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts/coverage'), str(ROOT / 'scripts/coverage/matrix')]
from common import InvalidEvidence, snapshot, source_modes
from execution_authority import CodeAuthority
from scripts.verification import durable


class LifecycleAuthorityTests(unittest.TestCase):
    def authority(self):
        hashes = snapshot(ROOT)
        return CodeAuthority(ROOT, hashes, source_modes(ROOT, hashes))

    def test_lifecycle_helper_source_is_pinned_with_collector_source(self):
        authority = self.authority()
        self.assertIn('scripts/verification/records.py', authority.expected)
        self.assertIn('scripts/verification/durable.py', authority.expected)
        self.assertIn('scripts/coverage/native/volumes.py', authority.expected)

    def test_relative_import_binding_replacement_is_refused(self):
        authority = self.authority()
        with patch.object(durable, 'digest', lambda _path: 'tampered'):
            with self.assertRaisesRegex(InvalidEvidence, 'import binding changed: digest'):
                authority.verify()
