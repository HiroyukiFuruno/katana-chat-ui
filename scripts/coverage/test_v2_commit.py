"""UNIT Git streams only: no git subprocess is executed by these tests."""
from contextlib import ExitStack
import hashlib
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from common import InvalidEvidence, LOCKS
from commit_binding import bind_reviewed_candidate


class DirtyCleanUnitTests(unittest.TestCase):
    def setUp(self):
        self.data = {name: ("UNIT " + name).encode() for name in sorted(LOCKS | {"ui.rs", "build.sh"})}
        self.snapshot = {name: hashlib.sha256(value).hexdigest() for name, value in self.data.items()}
        self.modes = {name: "100755" if name == "build.sh" else "100644" for name in self.data}
        self.oids = {name: format(i + 1, "040x") for i, name in enumerate(self.data)}
        self.base, self.candidate = "b" * 40, "a" * 40
        self.status, self.actual = " M ui.rs\n", self.base
        self.tree_modes = dict(self.modes)
        self.blobs = dict(self.data)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict("os.environ", {"GITHUB_ACTIONS": "false"}))
        self.stack.enter_context(patch("commit_binding.current_snapshot", return_value=self.snapshot))
        self.stack.enter_context(patch("commit_binding.source_modes", return_value=self.modes))
        self.stack.enter_context(patch("commit_binding.head", side_effect=lambda root, **kwargs: self.actual))
        self.stack.enter_context(patch("commit_binding.subprocess.check_output", side_effect=self.git_output))
        self.stack.enter_context(patch("commit_binding.subprocess.run", side_effect=self.git_batch))

    def git_output(self, argv, **kwargs):
        if argv[1] == "status":
            return self.status
        if argv[1] == "ls-tree":
            self.assertEqual(argv[-1], self.candidate)
            return b"".join((self.tree_modes[n] + " blob " + self.oids[n] + "\t" + n + "\0").encode()
                            for n in sorted(self.tree_modes))
        self.assertEqual(argv, ["git", "rev-parse", self.candidate + "^{tree}"])
        return "c" * 40 + "\n"

    def git_batch(self, argv, **kwargs):
        self.assertEqual(argv, ["git", "cat-file", "--batch"])
        requested = kwargs["input"].decode().splitlines()
        names = {oid: name for name, oid in self.oids.items()}
        payload = b"".join((oid + " blob " + str(len(self.blobs[names[oid]])) + "\n").encode()
                           + self.blobs[names[oid]] + b"\n" for oid in requested)
        return SimpleNamespace(returncode=0, stderr=b"", stdout=payload)

    def bind(self, candidate=None):
        return bind_reviewed_candidate(Path("/UNIT/not-real-repository"),
            {"base_head": self.base, "candidate_head": candidate}, self.snapshot, self.modes)

    def clean(self):
        self.status, self.actual = "", self.candidate

    def test_dirty_to_clean_requires_new_head_binding_and_checks_every_blob_mode(self):
        dirty = self.bind()
        self.assertEqual(dirty["context"], "worktree-quality")
        self.assertIsNone(dirty["candidate_head"])
        self.clean()
        with self.assertRaises(InvalidEvidence):
            self.bind()
        result = self.bind(self.candidate)
        self.assertTrue(result["all_candidate_blobs_sha256_match"])
        self.assertTrue(result["all_modes_match"])
        self.assertEqual(result["paths"], len(self.data))

    def test_any_of_seven_locks_or_ui_blob_change_fails_clean_binding(self):
        self.clean()
        for name in self.data:
            original = self.blobs[name]
            self.blobs[name] += b"changed"
            with self.subTest(name=name), self.assertRaises(InvalidEvidence):
                self.bind(self.candidate)
            self.blobs[name] = original

    def test_execute_mode_symlink_path_set_and_wrong_head_fail_closed(self):
        self.clean()
        for mode in ("100644", "120000"):
            self.tree_modes["build.sh"] = mode
            with self.subTest(mode=mode), self.assertRaises(InvalidEvidence):
                self.bind(self.candidate)
        self.tree_modes = dict(self.modes)
        self.tree_modes.pop("ui.rs")
        with self.assertRaises(InvalidEvidence):
            self.bind(self.candidate)
        self.tree_modes = dict(self.modes)
        self.actual = "d" * 40
        with self.assertRaises(InvalidEvidence):
            self.bind(self.candidate)

    def test_dirty_candidate_never_admitted_as_ci_commit(self):
        with patch.dict("os.environ", {"GITHUB_ACTIONS": "true"}), self.assertRaises(InvalidEvidence):
            self.bind()
