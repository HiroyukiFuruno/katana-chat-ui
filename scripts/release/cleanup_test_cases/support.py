from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import release_cleanup as module


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def cleanup_action_path(workflow_text: str) -> Path:
    lines = workflow_text.splitlines()
    use = next(
        index for index, line in enumerate(lines)
        if line.strip() == "- uses: ./.github/actions/release-cleanup"
    )
    use_indent = len(lines[use]) - len(lines[use].lstrip())
    with_index = next(
        index for index in range(use + 1, len(lines))
        if lines[index].strip() == "with:" and len(lines[index]) - len(lines[index].lstrip()) > use_indent
    )
    expected = {
        "version": "${{ needs.release-admission.outputs.version }}",
        "event-name": "${{ github.event_name }}",
        "source-branch": "${{ github.event_name == 'pull_request' && github.event.pull_request.head.ref || github.ref_name }}",
        "github-token": "${{ github.token }}",
    }
    observed = {}
    with_indent = len(lines[with_index]) - len(lines[with_index].lstrip())
    for line in lines[with_index + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= with_indent:
            break
        if ":" not in line:
            continue
        key, value = line.strip().split(":", 1)
        observed[key] = value.strip()
    if {key: observed.get(key) for key in expected} != expected:
        raise AssertionError(f"release-cleanup action inputs changed: {observed}")
    return REPOSITORY_ROOT / ".github/actions/release-cleanup/action.yml"


def cleanup_step_script(workflow_text: str) -> str:
    action_text = cleanup_action_path(workflow_text).read_text(encoding="utf-8")
    lines = action_text.splitlines()
    step = next(
        index for index, line in enumerate(lines)
        if line.strip() == "- name: Verify publication and clean selected local release branch"
    )
    step_indent = len(lines[step]) - len(lines[step].lstrip())
    step_end = next(
        (
            index for index in range(step + 1, len(lines))
            if lines[index].lstrip().startswith("-")
            and len(lines[index]) - len(lines[index].lstrip()) <= step_indent
        ),
        len(lines),
    )
    run = next(index for index in range(step + 1, step_end) if lines[index].strip() == "run: |")
    run_indent = len(lines[run]) - len(lines[run].lstrip())
    body: list[str] = []
    for line in lines[run + 1:]:
        indentation = len(line) - len(line.lstrip())
        if line.strip() and indentation <= run_indent:
            break
        body.append(line)
    script = textwrap.dedent("\n".join(body)).strip("\n")
    invocation = 'python3 scripts/release/release_cleanup.py "${args[@]}"'
    if script.splitlines().count(invocation) != 1 or script.splitlines()[-1] != invocation:
        raise AssertionError("workflow cleanup invocation must occur once as the final run-body command")
    return script


def run_cleanup_dispatch(
    workflow_text: str,
    *,
    event_name: str,
    source_branch: str,
    version: str = "v0.2.2",
) -> tuple[subprocess.CompletedProcess[str], list[str] | None]:
    script = cleanup_step_script(workflow_text)
    prefix = script.rsplit('\npython3 scripts/release/release_cleanup.py "${args[@]}"', 1)[0]
    probe = prefix + '\nprintf "__CLEANUP_ARGS__\\n"\nprintf "<%s>\\n" "${args[@]}"\n'
    environment = dict(os.environ)
    environment.update({
        "RELEASE_EVENT_NAME": event_name,
        "SOURCE_BRANCH": source_branch,
        "RELEASE_VERSION": version,
    })
    result = subprocess.run(
        ["bash", "-eu", "-c", probe],
        cwd=REPOSITORY_ROOT,
        env=environment,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        return result, None
    lines = result.stdout.splitlines()
    try:
        marker = lines.index("__CLEANUP_ARGS__")
    except ValueError as error:
        raise AssertionError("workflow run body did not reach the cleanup-argument probe") from error
    args = [line[1:-1] for line in lines[marker + 1:] if line.startswith("<") and line.endswith(">")]
    return result, args


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(["git", "-C", str(repo), *args], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {result.stderr}")
    return result


class ReleaseCleanupFixture(unittest.TestCase):
        def setUp(self) -> None:
            self.temp = tempfile.TemporaryDirectory()
            self.root = Path(self.temp.name)
            self.repo = self.root / "repo"
            self.remote = self.root / "remote.git"
            git(self.root, "init", "--bare", "--initial-branch=main", str(self.remote))
            git(self.root, "init", "--initial-branch=main", str(self.repo))
            git(self.repo, "config", "user.name", "Cleanup test")
            git(self.repo, "config", "user.email", "cleanup-test@example.invalid")
            self.write("README.md", b"initial\n")
            self.commit("chore: initial fixture")
            git(self.repo, "remote", "add", "origin", "https://github.com/example/repo.git")
            git(self.repo, "config", "url." + self.remote.as_uri() + ".insteadOf", "https://github.com/example/repo.git")
            git(self.repo, "push", "-u", "origin", "main")
            git(self.repo, "fetch", "origin")
            git(self.repo, "remote", "set-head", "origin", "main")
        def tearDown(self) -> None:
            self.temp.cleanup()
        def write(self, relative: str, content: bytes) -> None:
            path = self.repo / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        def commit(self, message: str) -> str:
            git(self.repo, "add", "-A")
            git(self.repo, "commit", "-m", message)
            return git(self.repo, "rev-parse", "HEAD").stdout.strip()
        def make_branch(self, branch: str, *, merge: bool) -> str:
            git(self.repo, "switch", "-c", branch)
            self.write(f"{branch.replace('/', '-')}.txt", f"{branch}\n".encode())
            tip = self.commit(f"chore: create {branch}")
            git(self.repo, "push", "-u", "origin", branch)
            if merge:
                git(self.repo, "switch", "main")
                git(self.repo, "merge", "--no-ff", branch, "-m", f"merge {branch}")
                git(self.repo, "push", "origin", "main")
                git(self.repo, "fetch", "origin")
            else:
                git(self.repo, "switch", "main")
            return tip
        def run_cleanup(self, *args: str) -> subprocess.CompletedProcess[str]:
            branches = []
            delete_remote = False
            sync_only = "--sync-only" in args
            for index, arg in enumerate(args):
                if arg == "--branch" and index + 1 < len(args):
                    branches.append(args[index + 1])
                if arg == "--delete-remote":
                    delete_remote = True
            stdout = StringIO()
            stderr = StringIO()
            try:
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    result = module.cleanup_repository(self.repo, branches, delete_remote, sync_only=sync_only)
                return subprocess.CompletedProcess(args, result, stdout.getvalue(), stderr.getvalue())
            except module.CleanupError as error:
                return subprocess.CompletedProcess(args, 1, stdout.getvalue(), stderr.getvalue() + str(error))
        def assert_local_branch(self, branch: str, exists: bool) -> None:
            result = git(self.repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}", check=False)
            self.assertEqual(result.returncode == 0, exists)
        def assert_remote_branch(self, branch: str, exists: bool) -> None:
            result = git(self.repo, "ls-remote", "--heads", "origin", f"refs/heads/{branch}")
            self.assertEqual(bool(result.stdout.strip()), exists)
