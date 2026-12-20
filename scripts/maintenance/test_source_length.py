"""実Git列挙で言語・配置・境界行数・変更対象の検査を確かめる。"""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


DIRECTORY = Path(__file__).resolve().parent
sys.path.insert(0, str(DIRECTORY))
SPEC = importlib.util.spec_from_file_location("kcu_source_length", DIRECTORY / "source_length.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SourceLengthTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.git("init", "--quiet")
        self.git("config", "user.name", "length unit")
        self.git("config", "user.email", "unit@example.invalid")
        self.write("README.md", 1)
        self.git("add", "README.md")
        self.git("commit", "--quiet", "-m", "initial")
        self.git("update-ref", "refs/remotes/origin/master", "HEAD")

    def git(self, *args):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        return subprocess.run(
            ["git", "-C", str(self.root), *args], env=env,
            capture_output=True, check=True,
        )

    def write(self, name, lines):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"line\n" * lines)
        return path

    def inspect(self, changed=False):
        return MODULE.inspect(self.root, changed=changed, base="origin/master")

    def test_physical_boundary_and_no_final_newline(self):
        for suffix in ("rs", "py", "sh", "ts", "lua", "yml"):
            self.write("example." + suffix, 200)
        self.assertTrue(self.inspect()["admission"])
        path = self.write("example.py", 200)
        path.write_bytes(path.read_bytes() + b"last line")
        self.assertEqual(self.inspect()["violations"], [{"path": "example.py", "lines": 201}])

    def test_extensionless_and_unknown_language_in_implementation_roots(self):
        script = self.write("run", 200)
        script.write_bytes(b"#!/bin/sh\n" + script.read_bytes())
        self.write("scripts/new.future-language", 201)
        self.write("outside.unknown-language", 201)
        self.write("Justfile", 201)
        self.write("Dockerfile", 201)
        self.assertEqual({row["path"] for row in self.inspect()["violations"]},
                         {"run", "scripts/new.future-language", "outside.unknown-language",
                          "Justfile", "Dockerfile"})

    def test_typescript_data_definitions_and_schema_are_not_exempt(self):
        self.write("types.ts", 201)
        self.write("message.schema.json", 201)
        self.write("settings-schema.json", 201)
        self.write("schema.json", 201)
        self.assertEqual(len(self.inspect()["violations"]), 4)

    def test_schema_identity_is_detected_without_a_schema_filename(self):
        value = {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object",
                 "properties": {f"field{i}": {"type": "string"} for i in range(70)}}
        (self.root / "api-contract.json").write_text(json.dumps(value, indent=2) + "\n")
        rows = self.inspect()["violations"]
        self.assertEqual([row["path"] for row in rows], ["api-contract.json"])
        self.assertGreater(rows[0]["lines"], 200)

    def test_fixture_data_and_lock_are_not_implementation(self):
        for name in ("Cargo.lock", "scripts/fixture.json", "README.md"):
            self.write(name, 500)
        self.assertEqual(self.inspect()["implementation_files"], 0)

    def test_changes_include_commits_worktree_and_untracked_files(self):
        self.write("legacy.rs", 201)
        self.git("add", "legacy.rs")
        self.git("commit", "--quiet", "-m", "legacy")
        self.git("update-ref", "refs/remotes/origin/master", "HEAD")
        self.write("committed.py", 201)
        self.git("add", "committed.py")
        self.git("commit", "--quiet", "-m", "new implementation")
        self.write("untracked.sh", 201)
        self.write("legacy.rs", 202)
        self.assertEqual({row["path"] for row in self.inspect(True)["violations"]},
                         {"committed.py", "untracked.sh", "legacy.rs"})

    def test_deleted_file_is_not_read_and_symlinked_source_is_refused(self):
        path = self.write("old.rs", 201)
        self.git("add", "old.rs")
        self.git("commit", "--quiet", "-m", "old")
        path.unlink()
        self.assertTrue(self.inspect()["admission"])
        (self.root / "linked.rs").symlink_to(DIRECTORY / "source_length.py")
        with self.assertRaisesRegex(ValueError, "regular file"):
            self.inspect()

    def test_dangling_source_link_is_refused(self):
        (self.root / "missing.py").symlink_to(self.root / "absent.py")
        with self.assertRaisesRegex(ValueError, "regular file"):
            self.inspect()

    def test_json_schema_candidate_symlink_is_not_read_as_fixture_data(self):
        (self.root / "contract.json").symlink_to(self.root / "absent.json")
        with self.assertRaisesRegex(ValueError, "regular file"):
            self.inspect()

    def test_cli_rejects_201_lines_and_missing_comparison_base(self):
        self.write("new_language.lua", 201)
        command = [sys.executable, '-B', str(DIRECTORY / 'source_length.py'),
                   '--root', str(self.root), '--changed']
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn('new_language.lua: 201 lines exceeds 200', result.stdout)
        self.assertIn('admission=False', result.stdout)
        self.git('update-ref', '-d', 'refs/remotes/origin/master')
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn('source length check failed:', result.stderr)


if __name__ == "__main__":
    unittest.main()
