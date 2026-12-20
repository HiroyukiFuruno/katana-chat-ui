"""Bind push checks to the exact source tree and file modes."""
import hashlib
import stat
from pathlib import Path

from issue_gate import GateError, git


def _file_digest(path: Path) -> str:
    metadata = path.lstat()
    digest = hashlib.sha256(str(stat.S_IMODE(metadata.st_mode)).encode())
    if path.is_symlink():
        payload = b"symlink\0" + str(path.readlink()).encode()
    else:
        if not stat.S_ISREG(metadata.st_mode):
            raise GateError(f"cannot snapshot non-regular untracked path {path}")
        payload = path.read_bytes()
    digest.update(payload)
    return digest.hexdigest()


def source_snapshot(repo: Path) -> tuple[str, str, bool]:
    head = str(git(repo, "rev-parse", "HEAD")).strip()
    status = git(repo, "status", "--porcelain=v2", "--untracked-files=all", "-z", text=False)
    staged = git(repo, "diff", "--cached", "--binary", "HEAD", text=False)
    unstaged = git(repo, "diff", "--binary", text=False)
    untracked = git(repo, "ls-files", "--others", "--exclude-standard", "-z", text=False)
    assert isinstance(status, bytes) and isinstance(staged, bytes) and isinstance(unstaged, bytes) and isinstance(untracked, bytes)
    digest = hashlib.sha256()
    digest.update(status)
    digest.update(b"\0staged\0")
    digest.update(staged)
    digest.update(b"\0unstaged\0")
    digest.update(unstaged)
    for raw_path in sorted(item for item in untracked.split(b"\0") if item):
        relative = raw_path.decode("utf-8", errors="surrogateescape")
        digest.update(b"\0untracked\0")
        digest.update(raw_path)
        full_path = repo / relative
        try:
            digest.update(_file_digest(full_path).encode())
        except (OSError, IsADirectoryError) as error:
            raise GateError(f"cannot snapshot untracked path {relative}: {error}") from error
    return head, digest.hexdigest(), bool(status)
