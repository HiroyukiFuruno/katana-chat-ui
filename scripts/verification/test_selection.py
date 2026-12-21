"""証跡選別の並行性と、失敗時に未完成の一覧を公開しないことを検査する。"""
from pathlib import Path
import threading
from unittest.mock import patch

from .records import digest, important, preserve
from .test_support import CheckoutCase


class SelectionTests(CheckoutCase):
    def test_headers_checked_concurrently_in_walk_order(self):
        target = self.root / 'coverage-required'
        objects = target / 'llvm-cov-target'
        objects.mkdir(parents=True)
        for name in ('first', 'second'):
            (objects / name).write_bytes(b'!<arch>\n' + name.encode())
        expected = list(objects.iterdir())
        barrier = threading.Barrier(2, timeout=5)

        def inspect(path, relative):
            barrier.wait()
            return important(path, relative)

        with patch('scripts.verification.records.important', side_effect=inspect):
            records = preserve(target, self.output())
        self.assertEqual([Path(row['original']) for row in records], expected)
        for row in records:
            self.assertEqual(digest(Path(row['saved'])), row['sha256'])

    def test_regular_non_evidence_stays_out_across_batches(self):
        target = self.root / 'target'
        folder = target / 'coverage-required'
        folder.mkdir(parents=True)
        for n in range(405):
            (folder / str(n)).write_bytes(b'\x7fELF' if n % 3 else b'other')
        expected = [p for p in folder.iterdir() if int(p.name) % 3]
        rows = preserve(target, self.output())
        self.assertEqual([Path(row['original']) for row in rows], expected)

    def test_selection_failure_leaves_target_and_no_receipt(self):
        target = self.root / 'target'
        target.mkdir()
        original = target / 'object.profraw'
        original.write_bytes(b'keep')
        output = self.output()
        with patch('scripts.verification.records.important', side_effect=OSError('header read')):
            with self.assertRaisesRegex(OSError, 'header read'):
                preserve(target, output)
        self.assertFalse((output / 'target-evidence.json').exists())
        self.assertEqual(original.read_bytes(), b'keep')
