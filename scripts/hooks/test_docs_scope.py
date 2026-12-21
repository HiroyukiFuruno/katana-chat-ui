#!/usr/bin/env python3
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("docs_scope.py").resolve()
# Fixture Git commands must never reuse the enclosing commit hook's Git directory.
ENV = os.environ.copy()
for key in subprocess.check_output(["git", "rev-parse", "--local-env-vars"], text=True).splitlines():
    ENV.pop(key, None)


class DocumentationScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.git("init", "-b", "master", "-q")
        self.git("config", "user.name", "test")
        self.git("config", "user.email", "test@example.invalid")
        self.write("README.md", "# Header\n[Local](LICENSE)\n")
        self.write("LICENSE", "License\n")
        self.write("source.rs", "source\n")
        self.git("add", ".")
        self.git("commit", "-qm", "initial")
        self.base = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/master", self.base)
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/master")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=ENV, text=True).strip()

    def write(self, relative, text):
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run_scope(self, *args, input=None):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.repo, env=ENV, input=input, text=True, capture_output=True)

    def test_mac_evidence_guard_detects_case_sensitive_recipe_changes(self):
        workflow = SCRIPT.parents[2] / ".github/workflows/validation-scope.yml"
        prefix = 'git diff --quiet "$BASE" HEAD -- '
        guard, = [line.strip() for line in workflow.read_text().splitlines()
                  if line.strip().startswith(prefix)]
        paths = guard.removeprefix(prefix).removesuffix("; then").split()
        for path in ("Justfile", "just/hosts.just", "scripts/storybook/check-entrypoint.sh"):
            self.write(path, "test\n")
            self.git("add", path)
            self.git("commit", "-qm", "change recipe")
            changed = self.git("-c", "core.ignorecase=false", "diff", "--name-only",
                               "HEAD^", "HEAD", "--", *paths)
            self.assertEqual(changed, path)

    def classify(self, *args, input=None):
        result = self.run_scope("classify", *args, input=input)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def test_staged_and_exact_content(self):
        self.write("README.md", "# changed\n[good](LICENSE)\n")
        self.git("add", "README.md")
        self.write("README.md", "# dirty\n[bad](MISSING)\n")
        self.assertEqual(self.classify("--staged"), "documentation")
        self.assertEqual(self.run_scope("validate", "--staged").returncode, 0)
        self.git("add", "README.md")
        self.assertNotEqual(self.run_scope("validate", "--staged").returncode, 0)

    def test_mixed_and_tooling(self):
        for name in ["source.rs", ".github/workflows/x.yml", "docs/release.md", "AGENTS.md", "Cargo.lock"]:
            with self.subTest(path=name):
                self.git("reset", "--hard", self.base)
                self.write("README.md", "# changed\n")
                self.write(name, "changed\n")
                self.git("add", "-A")
                self.assertEqual(self.classify("--staged"), "full")

    def test_deletion_rename_mode_and_empty(self):
        self.assertEqual(self.classify("--staged"), "full")
        self.git("rm", "README.md")
        self.assertEqual(self.classify("--staged"), "full")
        self.git("reset", "--hard", self.base)
        self.git("mv", "README.md", "README.ja.md")
        self.assertEqual(self.classify("--staged"), "full")
        self.git("reset", "--hard", self.base)
        self.git("update-index", "--chmod=+x", "README.md")
        self.assertEqual(self.classify("--staged"), "full")

    def test_actual_precommit_and_dispatch_documentation(self):
        import shutil
        hook_dir = self.repo / "scripts" / "hooks"
        hook_dir.mkdir(parents=True)
        for name in ("docs_scope.py", "docs_pre_commit.py", "dispatch.py", "push_snapshot.py", "issue_gate.py"):
            shutil.copy(SCRIPT.with_name(name), hook_dir / name)
        # The fixture's base tracks the exact hook scripts and coverage baseline.
        self.write(".gitignore", "__pycache__/\n")
        self.write("Justfile", 'COVERAGE_MIN_LINES := env_var_or_default("COVERAGE_MIN_LINES", "77")\n')
        self.git("add", ".")
        self.git("commit", "-qm", "tools")
        base = self.git("rev-parse", "HEAD")
        remote = self.repo.parent / (self.repo.name + "-remote.git")
        subprocess.run(["git", "init", "--bare", "-q", str(remote)], env=ENV, check=True)
        self.addCleanup(shutil.rmtree, remote, True)
        self.git("remote", "add", "origin", str(remote))
        self.git("push", "origin", "master")
        self.git("update-ref", "refs/remotes/origin/master", base)
        self.git("switch", "-c", "docs/readme")
        self.write("README.md", "# README\n[Site](https://example.org/)\n")
        self.git("add", "README.md")
        result = subprocess.run([sys.executable, str(hook_dir / "docs_pre_commit.py")], cwd=self.repo, env=ENV, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.git("commit", "-qm", "docs #30")
        result = subprocess.run([sys.executable, str(hook_dir / "docs_pre_commit.py"), "--pre-pr"], cwd=self.repo, env=ENV, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        head = self.git("rev-parse", "HEAD")
        result = subprocess.run([sys.executable, str(hook_dir / "dispatch.py"), "origin"],
                                cwd=self.repo, env=ENV, text=True, capture_output=True,
                                input=f"refs/heads/docs/readme {head} refs/heads/docs/readme {'0'*40}\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_complete_push_ranges(self):
        self.write("README.md", "# doc update\n")
        self.git("add", ".")
        self.git("commit", "-qm", "doc")
        head = self.git("rev-parse", "HEAD")
        line = f"refs/heads/docs {head} refs/heads/docs {'0'*40}\n"
        self.assertEqual(self.classify("--push", input=line), "documentation")
        self.assertEqual(self.run_scope("validate", "--push", input=line).returncode, 0)
        self.assertEqual(self.classify("--push", input=line+"bad\n"), "full")
        self.write("source.rs", "changed\n")
        self.git("add", ".")
        self.git("commit", "-qm", "source")
        self.git("revert", "--no-edit", "HEAD")
        head = self.git("rev-parse", "HEAD")
        self.assertEqual(self.classify("--push", input=f"HEAD {head} refs/heads/docs {'0'*40}\n"), "full")

if __name__ == "__main__":
    unittest.main()
