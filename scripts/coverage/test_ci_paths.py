"""Path-only unit examples; these are not CI transport acceptance evidence."""
from pathlib import Path
import tempfile
import unittest

from common import InvalidEvidence
from ci_paths import BoundPaths
from common import sha256


class CIPathTests(unittest.TestCase):
    def test_canonical_bytes_stay_fixed_while_physical_locations_differ(self):
        with tempfile.TemporaryDirectory() as directory:
            physical = Path(directory).resolve()
            path = physical / "object"
            path.write_bytes(b"unchanged object")
            resolver = BoundPaths({"/canonical/artifacts"}, {"/canonical/artifacts": str(physical)})
            record = {"path": "/canonical/artifacts/object", "sha256": sha256(path)}
            self.assertEqual(resolver.check(record), path)
            self.assertEqual(resolver.created_artifact(path), record)
            self.assertEqual(record["path"], "/canonical/artifacts/object")
            path.write_bytes(b"changed")
            with self.assertRaises(InvalidEvidence):
                resolver.check(record)

    def test_missing_extra_escape_and_symlink_bindings_are_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            with self.assertRaises(InvalidEvidence):
                BoundPaths({"/canonical"}, {"/other": str(root)})
            resolver = BoundPaths({"/canonical"}, {"/canonical": str(root)})
            for path in ("/unknown/a", "/canonical/../escape"):
                with self.subTest(path=path), self.assertRaises(InvalidEvidence):
                    resolver.physical(path)
            (root / "link").symlink_to(root.parent, target_is_directory=True)
            with self.assertRaises(InvalidEvidence):
                resolver.physical("/canonical/link/file")


if __name__ == "__main__":
    unittest.main()
