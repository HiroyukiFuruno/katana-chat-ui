"""Real target ownership and lease refusals; no Cargo build is needed."""
from pathlib import Path
import json
import subprocess
import sys
from unittest.mock import patch

from .records import copy_artifact, digest, preserve
from .resources import cleanup, exclusive, target_resource
from .test_support import CheckoutCase


class ResourceTests(CheckoutCase):
    def test_batches_preserve_walk_order_and_hashes(self):
        target = Path(target_resource(self.root, 'batch', None)['path'])
        for index in range(129):
            (target / f'{index}.profraw').write_bytes(bytes([index]))
        expected = [path for path in target.iterdir() if path.suffix == '.profraw']
        rows = preserve(target, self.output())
        self.assertEqual([Path(row['original']) for row in rows], expected)
        for path, row in zip(expected, rows):
            self.assertEqual(digest(path), row['sha256'])
            self.assertEqual(digest(Path(row['saved'])), row['sha256'])

    def test_copy_worker_failure_prevents_manifest(self):
        target = Path(target_resource(self.root, 'worker', None)['path'])
        profile = target / 'one.profraw'
        profile.write_bytes(b'original')
        output = self.output()
        with patch('scripts.verification.records.copy_artifact', side_effect=OSError('write failed')):
            with self.assertRaisesRegex(OSError, 'write failed'):
                preserve(target, output)
        self.assertFalse((output / 'target-evidence.json').exists())
        self.assertEqual(profile.read_bytes(), b'original')

    def test_saved_profile_is_independent_and_never_overwritten(self):
        original = self.root / 'original.profraw'
        saved = self.root / 'saved.profraw'
        original.write_bytes(b'initial')
        copy_artifact(original, saved)
        self.assertFalse(saved.samefile(original))
        original.write_bytes(b'new run')
        with self.assertRaises(FileExistsError):
            copy_artifact(original, saved)
        self.assertEqual(saved.read_bytes(), b'initial')
        saved.write_bytes(b'changed')
        self.assertEqual(original.read_bytes(), b'new run')

    def test_explicit_prior_receipt_reuses_verified_save_without_copying(self):
        target = Path(target_resource(self.root, 'reuse-save', None)['path'])
        profile = target / 'coverage-required' / 'old.profraw'
        profile.parent.mkdir(parents=True)
        profile.write_bytes(b'old profile')
        output = self.root / 'tmp/verification/managed-runs/current'
        output.mkdir(parents=True)
        prior = self.root / 'tmp/verification/managed-runs/prior' / 'target-evidence'
        prior.mkdir(parents=True)
        saved = prior / 'old.profraw'
        copy_artifact(profile, saved)
        receipt = prior.parent / 'target-evidence.json'
        receipt.write_text(json.dumps([{'original': str(profile), 'saved': str(saved),
                                        'sha256': digest(saved)}]))
        with patch('scripts.verification.records.copy_artifact', side_effect=AssertionError('copy')):
            rows = preserve(target, output, (receipt,))
        self.assertTrue(rows[0]['reused'])
        self.assertEqual(Path(rows[0]['saved']), saved)
        chained = output.with_name('chained')
        chained.mkdir()
        again = preserve(target, chained, (output / 'target-evidence.json',))
        self.assertEqual(again, rows)
        profile.write_bytes(b'changed')
        changed = output.with_name('changed')
        changed.mkdir()
        newer, = preserve(target, changed, (receipt,))
        self.assertNotIn('reused', newer)
        self.assertEqual(Path(newer['saved']).read_bytes(), b'changed')
        self.assertEqual(saved.read_bytes(), b'old profile')

    def test_corrupt_or_redirected_prior_evidence_fails_without_mutating_source(self):
        target = Path(target_resource(self.root, 'corrupt-save', None)['path'])
        profile = target / 'one.profraw'
        profile.write_bytes(b'original')
        prior = self.root / 'tmp/verification/managed-runs/prior'
        prior.mkdir(parents=True)
        row, = preserve(target, prior)
        saved = Path(row['saved'])
        receipt = prior / 'target-evidence.json'
        saved.write_bytes(b'tampered')
        for case in ('tampered', 'linked-save', 'linked-receipt'):
            with self.subTest(case=case):
                if case == 'linked-save':
                    saved.unlink()
                    saved.symlink_to(profile)
                if case == 'linked-receipt':
                    real = receipt.rename(prior / 'real.json')
                    receipt.symlink_to(real)
                output = prior.with_name(case)
                output.mkdir()
                with self.assertRaises(ValueError):
                    preserve(target, output, (receipt,))
                self.assertFalse((output / 'target-evidence.json').exists())
                self.assertEqual(profile.read_bytes(), b'original')

    def test_invalid_prior_receipt_is_an_explicit_failure(self):
        target = Path(target_resource(self.root, 'reuse-fallback', None)['path'])
        profile = target / 'one.profraw'
        profile.write_bytes(b'current')
        prior = self.root / 'prior.json'
        prior.write_text(json.dumps([{'original': str(profile), 'saved': str(profile),
                                      'sha256': digest(profile)}]))
        with self.assertRaisesRegex(ValueError, 'managed verification run'):
            preserve(target, self.output(), (prior,))

    def test_owned_target_is_removed_after_verified_preservation(self):
        resource = target_resource(self.root, 'one', None)
        target = Path(resource['path'])
        artifact = target / 'coverage-required/probe/debug/object'
        artifact.parent.mkdir(parents=True)
        artifact.write_bytes(b'\x7fELFunit-object')
        profile = artifact.with_suffix('.profraw')
        profile.write_bytes(b'unit-profile')
        output = self.output()
        rows = preserve(target, output)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(digest(Path(row['saved'])), row['sha256'])
            self.assertFalse(Path(row['saved']).is_relative_to(target))
        with patch('scripts.verification.resources.shutil.which', return_value=None):
            self.assertEqual(cleanup(self.root, resource, lambda: None), 'owned-target-removed')
        self.assertFalse(target.exists())
        self.assertTrue((output / 'target-evidence.json').is_file())

    def test_explicit_reuse_target_remains(self):
        resource = target_resource(self.root, 'reuse', 'tmp/reused-target')
        self.assertFalse(resource['owned'])
        self.assertEqual(cleanup(self.root, resource, lambda: None), 'borrowed-target-retained')
        self.assertTrue(Path(resource['path']).is_dir())

    def test_unknown_nonempty_target_is_refused(self):
        target = self.root / 'tmp/unknown'
        target.mkdir(parents=True)
        (target / 'sentinel').write_text('keep')
        with self.assertRaisesRegex(ValueError, 'ownership tag'):
            target_resource(self.root, 'unknown', str(target))
        self.assertEqual((target / 'sentinel').read_text(), 'keep')

    def test_changed_target_identity_is_not_removed(self):
        resource = target_resource(self.root, 'identity', None)
        target = Path(resource['path'])
        target.rename(target.with_name('original'))
        replacement = target_resource(self.root, 'identity', None)
        self.assertNotEqual(resource['identity'], replacement['identity'])
        with self.assertRaisesRegex(ValueError, 'identity changed'):
            cleanup(self.root, resource, lambda: None)
        self.assertTrue(target.is_dir())

    def test_cross_process_lease_is_nonblocking(self):
        lease = self.root / 'tmp/maintenance/verification-run.lock'
        script = ('import fcntl,sys; f=open(sys.argv[1],"r+"); '
                  'fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)')
        with exclusive(lease, self.root):
            result = subprocess.run([sys.executable, '-B', '-c', script, str(lease)],
                                    capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        with exclusive(lease, self.root):
            pass

    def test_artifact_save_failure_keeps_original(self):
        resource = target_resource(self.root, 'failure', None)
        target = Path(resource['path'])
        artifact = target / 'test.profraw'
        artifact.write_bytes(b'profile')
        output = self.output()
        (output / 'target-evidence').mkdir()
        with self.assertRaises(FileExistsError):
            preserve(target, output)
        self.assertEqual(artifact.read_bytes(), b'profile')

    def test_symlink_artifact_is_refused_without_reading_destination(self):
        resource = target_resource(self.root, 'link', None)
        target = Path(resource['path'])
        original = self.root / 'outside'
        original.write_text('private fixture')
        (target / 'link.profraw').symlink_to(original)
        output = self.output()
        with self.assertRaisesRegex(ValueError, 'nonregular'):
            preserve(target, output)
        self.assertEqual(list((output / 'target-evidence').iterdir()), [])
        self.assertEqual(original.read_text(), 'private fixture')
