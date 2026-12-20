"""Pure collector guard tests; these tests never create an OS window."""
import importlib.util
import os
from pathlib import Path
import tempfile
import time
import unittest

SPEC = importlib.util.spec_from_file_location('native_probe', Path(__file__).with_name('probe.py'))
PROBE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROBE)

class CollectorGuards(unittest.TestCase):
    def test_profiles_survive_private_mount_without_overwrite_or_time_shift(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'private'
            output = Path(directory) / 'shared'
            source.mkdir()
            output.mkdir()
            raw = source / 'floem-1-123.profraw'
            raw.write_bytes(b'native')
            row = dict(path=str(raw), sha256=PROBE.sha(raw), size=6, mtime_ns=raw.stat().st_mtime_ns)
            def save(*items):
                PROBE.persist_profiles([dict(profiles=items)], source, output)
            for invalid in [dict(row, mtime_ns=0), dict(row, sha256='broken'), dict(row, size=9)]:
                with self.assertRaises(RuntimeError):
                    save(invalid)
            with self.assertRaises(RuntimeError):
                save(row, row)
            self.assertFalse(any(output.iterdir()))
            save(row)
            saved = output / raw.name
            self.assertEqual(raw.stat().st_mtime_ns, saved.stat().st_mtime_ns)
            self.assertEqual(PROBE.sha(raw), PROBE.sha(saved))
            with self.assertRaises(FileExistsError):
                save(row)

    def test_trace_does_not_make_blank_pixels_ready(self):
        pixels = PROBE.PresentedPixels()
        self.assertFalse(pixels.observe(1280, 900, 1, 'blank'))
        self.assertFalse(pixels.observe(1280, 900, 642, 'painted'))
        self.assertTrue(pixels.observe(1280, 900, 642, 'painted'))

    def test_blank_wrong_size_and_changing_frame_restart_stability(self):
        pixels = PROBE.PresentedPixels()
        for sample in [(1280, 900, 30, 'a'), (1280, 900, 1, 'blank'),
                       (1280, 900, 30, 'a'), (800, 600, 30, 'a'),
                       (1280, 900, 30, 'a'), (100, 100, 30, 'a'),
                       (1280, 900, 30, 'a'), (1280, 900, 30, 'b')]:
            self.assertFalse(pixels.observe(*sample))
        self.assertTrue(pixels.observe(1280, 900, 30, 'b'))

    def test_signals_and_failure_codes_are_not_normal_exit(self):
        PROBE.require_normal_exit(0)
        for status in (-15, -9, 1, 77):
            with self.assertRaises(RuntimeError):
                PROBE.require_normal_exit(status)

    def test_only_fresh_nonempty_profiles_are_accepted(self):
        base = Path('tmp/verification/release-resume-20261119/native-coverage/unit-fixtures')
        base.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as directory:
            previous = PROBE.OUT
            PROBE.OUT = Path(directory)
            try:
                (PROBE.OUT / 'native-profiles').mkdir()
                with self.assertRaises(RuntimeError):
                    PROBE.profile_evidence('floem', 0)
                profile = PROBE.OUT / 'native-profiles/floem-1-abc.profraw'
                profile.write_bytes(b'')
                with self.assertRaises(RuntimeError):
                    PROBE.profile_evidence('floem', 0)
                profile.write_bytes(b'fresh profile fixture')
                os.utime(profile, (1, 1))
                with self.assertRaises(RuntimeError):
                    PROBE.profile_evidence('floem', 2)
                os.utime(profile, None)
                evidence = PROBE.profile_evidence('floem', time.time() - 1)
                self.assertEqual(evidence[0]['size'], len(b'fresh profile fixture'))
            finally:
                PROBE.OUT = previous

    def test_matching_preserved_object_is_reused_without_copy2(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary = root / 'native-binary'
            objects = root / 'objects'
            binary.write_bytes(b'executed binary')
            objects.mkdir()
            preserved = objects / binary.name
            preserved.write_bytes(binary.read_bytes())
            os.utime(preserved, (1, 1))
            original_copy2 = PROBE.shutil.copy2
            PROBE.shutil.copy2 = lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError('matching preserved object must not call copy2'))
            try:
                self.assertEqual(PROBE.preserve_object(binary, objects), preserved)
            finally:
                PROBE.shutil.copy2 = original_copy2

    def test_mismatched_or_symlink_preserved_object_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary = root / 'native-binary'
            objects = root / 'objects'
            binary.write_bytes(b'executed binary')
            objects.mkdir()
            preserved = objects / binary.name
            preserved.write_bytes(b'XXXXXXXXXXXXXXX')
            with self.assertRaisesRegex(RuntimeError, 'preserved object differs'):
                PROBE.preserve_object(binary, objects)
            preserved.unlink()
            preserved.symlink_to(binary)
            with self.assertRaisesRegex(RuntimeError, 'regular non-symlink'):
                PROBE.preserve_object(binary, objects)

    def test_new_preserved_object_is_hash_checked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary = root / 'native-binary'
            objects = root / 'objects'
            binary.write_bytes(b'executed binary')
            original_copy2 = PROBE.shutil.copy2
            PROBE.shutil.copy2 = lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError('new preserved object must not call copy2'))
            try:
                preserved = PROBE.preserve_object(binary, objects)
            finally:
                PROBE.shutil.copy2 = original_copy2
            self.assertEqual(PROBE.sha(preserved), PROBE.sha(binary))

    def test_corrupt_new_copy_is_rejected_and_broken_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary = root / 'native-binary'
            objects = root / 'objects'
            binary.write_bytes(b'executed binary')
            original_copyfileobj = PROBE.shutil.copyfileobj
            PROBE.shutil.copyfileobj = lambda _source, destination: destination.write(b'corrupt')
            try:
                with self.assertRaisesRegex(RuntimeError, 'preserved object differs'):
                    PROBE.preserve_object(binary, objects)
            finally:
                PROBE.shutil.copyfileobj = original_copyfileobj
            preserved = objects / binary.name
            preserved.unlink()
            preserved.symlink_to(root / 'missing-binary')
            with self.assertRaisesRegex(RuntimeError, 'regular non-symlink'):
                PROBE.preserve_object(binary, objects)

if __name__ == '__main__':
    unittest.main()
