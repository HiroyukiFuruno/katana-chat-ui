"""照合済みの証跡だけを別の実行先から再利用する。"""
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

from .records import digest, preserve
from .resources import target_resource
from .run import execute
from .test_support import CheckoutCase


class ReceiptTests(CheckoutCase):
    def setUp(self):
        super().setUp()
        self.runs = self.root / 'tmp/verification/managed-runs'
        self.previous = self.runs / 'old'
        self.previous.mkdir(parents=True)
        target = Path(target_resource(self.root, 'old', None)['path'])
        profile = target / 'profile.profraw'
        profile.write_bytes(b'profile')
        profile.chmod(0o600)
        row, = preserve(target, self.previous)
        self.original = profile
        self.saved = Path(row['saved'])
        self.receipt = self.previous / 'target-evidence.json'

    def verify(self, **env):
        environment = {k: v for k, v in os.environ.items()
                       if k not in ('CARGO_TARGET_DIR', 'CI', 'GITHUB_ACTIONS', 'GITHUB_EVENT_NAME',
                                    'KCU_COVERAGE_REQUIRE_CLEAN_HEAD')}
        environment.update(env, KCU_VERIFY_FREE_FLOOR_GIB='0', KCU_VERIFY_PRIOR_RECEIPTS=str(self.receipt))
        command = [sys.executable, '-B', '-c',
                   'import pathlib,os; p=pathlib.Path(os.environ["CARGO_TARGET_DIR"])/"profile.profraw"; '
                   'p.write_bytes(b"profile"); p.chmod(0o600)']
        with patch('scripts.verification.resources.shutil.which', return_value=None):
            code = execute(self.root, [command], environment)
        state, = self.runs.glob('*/run.json')
        return code, state

    def test_local_new_target_preserves_independent_file_by_digest(self):
        code, state = self.verify()
        self.assertEqual(code, 0)
        row, = json.loads((state.parent / self.receipt.name).read_bytes())
        self.assertEqual(row['saved'], str(self.saved))
        self.assertTrue(row['reused'])
        self.assertNotEqual(Path(row['original']), self.original)
        self.assertFalse(Path(row['original']).parent.exists())
        self.original.write_bytes(b'changed')
        self.assertEqual(digest(self.saved), row['sha256'])

    def test_no_prior_receipt_in_ci(self):
        code, state = self.verify(CI='true')
        self.assertEqual(code, 0)
        row, = json.loads((state.parent / self.receipt.name).read_bytes())
        self.assertNotIn('reused', row)
        self.assertTrue(Path(row['saved']).is_relative_to(state.parent))

    def test_foreign_checkout_receipt_retains_owned_target(self):
        foreign = self.root / 'other/tmp/verification/managed-runs/old/target-evidence.json'
        foreign.parent.mkdir(parents=True)
        foreign.write_bytes(self.receipt.read_bytes())
        self.receipt = foreign
        code, state = self.verify()
        self.assertEqual(code, 3)
        run = json.loads(state.read_bytes())
        self.assertEqual(run['cleanup_error'], 'prior receipt belongs to another checkout')
        self.assertEqual(run['state'], 'retained')
        self.assertEqual((Path(run['target']['path']) / self.original.name).read_bytes(), b'profile')
        self.assertFalse((state.parent / foreign.name).exists())

    def test_mode_mismatch_creates_new_copy(self):
        self.saved.chmod(0o400)
        code, state = self.verify()
        self.assertEqual(code, 0)
        row, = json.loads((state.parent / self.receipt.name).read_bytes())
        self.assertNotIn('reused', row)
        self.assertEqual(self.saved.stat().st_mode & 0o777, 0o400)

    def test_tampered_receipt_keeps_fresh_target(self):
        self.saved.write_bytes(b'tampered')
        code, state = self.verify()
        self.assertEqual(code, 3)
        run = json.loads(state.read_bytes())
        self.assertEqual(run['state'], 'retained')
        self.assertEqual(run['command_exit'], 0)
        self.assertEqual((Path(run['target']['path']) / self.original.name).read_bytes(), b'profile')
        self.assertFalse((state.parent / self.receipt.name).exists())
