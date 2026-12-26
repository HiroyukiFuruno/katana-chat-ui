"""専有が解消した対象だけを選び、保管失敗や実行中には回収しない。"""
import json
from pathlib import Path
from unittest.mock import patch

from .records import digest, save_json
from .resources import exclusive, lock_path, target_resource
from .retained import inventory, revisit
from .test_support import CheckoutCase


class RetainedTests(CheckoutCase):
    def setUp(self):
        super().setUp()
        self.name = '123-456'
        self.resource = target_resource(self.root, self.name, None)
        self.profile = Path(self.resource['path']) / 'retained.profraw'
        self.profile.write_bytes(b'profile')
        self.folder = self.root / 'tmp/verification/managed-runs' / self.name
        self.folder.mkdir(parents=True)
        self.state = dict(run_id=self.name, state='retained', root=str(self.root),
                          target=self.resource, phases=[dict(descendants_active=False)],
                          schema='kcu-verification-run-v1',
                          cleanup_error='verification target is referenced by a container')
        self.receipt = self.folder / 'run.json'
        save_json(self.receipt, self.state)
        mounts = patch('scripts.verification.resources.docker_mounts', return_value=False)
        self.mounts = mounts.start()
        self.addCleanup(mounts.stop)

    def test_preview_preserves_source_and_retry_is_idempotent(self):
        state = self.receipt.read_bytes()
        plan = revisit(self.root, self.name)
        self.assertGreaterEqual(plan['bytes'], self.profile.stat().st_size)
        self.assertTrue(self.profile.exists())
        self.assertEqual(plan['status'], 'preview')
        before = digest(self.profile)
        report = revisit(self.root, self.name, True)
        self.assertEqual(report['status'], 'owned-target-removed')
        self.assertFalse(self.profile.parent.exists())
        self.assertEqual(revisit(self.root, self.name, True)['status'], 'absent')
        self.assertEqual(self.receipt.read_bytes(), state)
        protected = inventory(self.root)['protected']
        saved, = protected
        self.assertEqual(digest(Path(saved)), before)
        self.assertEqual(protected[saved]['sha256'], before)

    def test_busy_or_changed_after_saving_denies_removal(self):
        self.mounts.side_effect = [False, False, True]
        with patch('scripts.verification.resources.shutil.which', return_value='/docker'):
            with self.assertRaisesRegex(RuntimeError, 'referenced'):
                revisit(self.root, self.name, True)
        self.assertTrue(self.profile.exists())
        self.assertEqual(len(inventory(self.root)['protected']), 1)

    def test_unknown_or_still_running_target_is_not_eligible(self):
        for key, value in (('state', 'running'), ('cleanup_error', 'unknown'),
                           ('phases', [dict(descendants_active=True)]),
                           ('target', dict(self.resource, owned=False)),
                           ('target', dict(self.resource, identity=dict(inode=1, device=1)))):
            with self.subTest(key=key):
                save_json(self.receipt, dict(self.state, **{key: value}))
                with self.assertRaises(ValueError):
                    revisit(self.root, self.name, True)
                self.assertTrue(self.profile.exists())

    def test_parallel_and_failed_save_do_not_delete(self):
        with exclusive(lock_path(self.root), self.root), self.assertRaises(BlockingIOError):
            revisit(self.root, self.name, True)
        with patch('scripts.verification.retained.preserve', side_effect=OSError('save failed')):
            with self.assertRaisesRegex(OSError, 'save failed'):
                revisit(self.root, self.name, True)
        self.assertTrue(self.profile.exists())
        self.assertEqual(len(inventory(self.root)['incomplete']), 2)

    def test_references_to_reused_evidence_are_listed(self):
        revisit(self.root, self.name, True)
        manifest, = self.folder.parent.glob('*/target-evidence.json')
        row, = json.loads(manifest.read_bytes())
        save_json(self.folder / manifest.name, [dict(row, reused=True)])
        report = inventory(self.root)
        self.assertEqual(len(report['protected'][row['saved']]['runs']), 2)
        self.assertEqual(report['referenced_bytes'], report['protected_bytes'] * 2)
