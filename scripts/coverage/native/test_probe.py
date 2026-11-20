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

if __name__ == '__main__':
    unittest.main()
