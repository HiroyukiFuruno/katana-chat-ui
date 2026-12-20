import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from scripts.release.registry_status import classify


PACKAGE = "katana-chat-ui"
ENTRY = dict(name=PACKAGE, vers="0.2.2", yanked=False, cksum="a" * 64)


class RegistryStatusTests(unittest.TestCase):
    def test_only_exact_versions_are_published(self):
        data = json.dumps(ENTRY).encode()
        self.assertEqual(classify(PACKAGE, "0.2.2", data), "published")
        self.assertEqual(classify(PACKAGE, "0.3.0", data), "absent")

    def test_yanked_target_cannot_be_republished(self):
        data = json.dumps(dict(ENTRY, yanked=True))
        with self.assertRaisesRegex(ValueError, "yanked"):
            classify(PACKAGE, "0.2.2", data)

    def test_invalid_responses_do_not_prove_absence(self):
        row = json.dumps(ENTRY)
        for data in (
            "", "{}", "<html>", row + "\n{", row + "\n" + row,
            json.dumps(dict(ENTRY, name="katana-acp-client")),
            json.dumps(dict(ENTRY, cksum="")), json.dumps(dict(ENTRY, yanked=0)),
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                classify(PACKAGE, "0.3.0", data)

    def test_preflight_fails_when_registry_client_is_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            for name in ("bash", "awk", "dirname", "python3"):
                target = shutil.which(name)
                self.assertIsNotNone(target)
                (Path(directory) / name).symlink_to(target)
            result = subprocess.run(
                ["bash", "scripts/release/assert-crates-not-published.sh"],
                env={"PATH": directory, "HOME": os.environ["HOME"]},
                capture_output=True, text=True, check=False,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("crates.io lookup failed", result.stderr)
        self.assertNotIn("unpublished", result.stdout)
