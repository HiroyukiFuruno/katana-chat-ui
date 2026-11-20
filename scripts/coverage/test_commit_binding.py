"""Pure object stream fixtures; these units never launch Git/build processes."""
import hashlib
import unittest

from common import InvalidEvidence
from commit_binding import parse_tree, verify_blob_stream, verify_tree_snapshot


class CommitBindingTests(unittest.TestCase):
    def test_measured_bytes_and_committed_blob_match(self):
        data, oid = b"measured dirty UI and seven lock bytes\n", "a" * 40
        tree = parse_tree(("100644 blob " + oid + "\tcrates/core.rs\0").encode())
        snapshot = {"crates/core.rs": hashlib.sha256(data).hexdigest()}
        payload = (oid + " blob " + str(len(data)) + "\n").encode() + data + b"\n"
        verify_blob_stream(payload, [("crates/core.rs", tree["crates/core.rs"]["oid"])], snapshot)
        with self.assertRaises(InvalidEvidence):
            verify_blob_stream(payload, [("crates/core.rs", oid)], {"crates/core.rs": "0" * 64})

    def test_100644_100755_and_complete_path_sets_are_distinct(self):
        snapshot = {"code.rs": "0" * 64, "build.sh": "1" * 64}
        tree = {"code.rs": {"mode": "100644"}, "build.sh": {"mode": "100755"}}
        modes = {"code.rs": "100644", "build.sh": "100755"}
        verify_tree_snapshot(tree, snapshot, modes)
        for changed in ({"code.rs": "100755", "build.sh": "100755"}, {"code.rs": "100644"}):
            with self.subTest(changed=changed), self.assertRaises(InvalidEvidence):
                verify_tree_snapshot(tree, snapshot, changed)
        with self.assertRaises(InvalidEvidence):
            verify_tree_snapshot({"code.rs": tree["code.rs"]}, snapshot, modes)

    def test_wrong_commit_blob_truncation_symlink_and_escape_refused(self):
        oid = "a" * 40
        for raw in [("120000 blob " + oid + "\tlink\0").encode(),
                    ("100644 blob " + oid + "\t../escape\0").encode()]:
            with self.subTest(raw=raw), self.assertRaises(InvalidEvidence):
                parse_tree(raw)
        for data in [("b" * 40 + " blob 1\nx\n").encode(), b"truncated"]:
            with self.subTest(data=data), self.assertRaises(InvalidEvidence):
                verify_blob_stream(data, [("code.rs", oid)], {"code.rs": "0" * 64})
