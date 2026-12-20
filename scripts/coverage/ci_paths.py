"""Compatibility facade for the explicit canonical I/O used by v3 validators.

Immutable records retain canonical identities; physical paths are only for I/O.
This helper does not approve a cohort or complete live CI transport acceptance.
"""
from pathlib import Path

from common import LOCKS, MEMBERS, require, sha256


from io_paths import CanonicalIO


class BoundPaths(CanonicalIO):
    """Compatibility facade; matrix/native share the same explicit resolver."""
    def check(self, record):
        from artifacts import check_artifact
        return check_artifact(record, io=self)

    def created_artifact(self, actual):
        from artifacts import artifact
        return artifact(self.canonical(actual), io=self)

    def check_sources(self, canonical_workspace, snapshot):
        require({n for n in snapshot if n.endswith("Cargo.lock")} == LOCKS, "all seven locks required")
        workspace = Path(canonical_workspace)
        for relative, digest in snapshot.items():
            require(not Path(relative).is_absolute() and ".." not in Path(relative).parts, "source path escape")
            self.check({"path": str(workspace / relative), "sha256": digest})
        observed = {str(path.relative_to(workspace)) for member in MEMBERS
                    for path in self.files(workspace / member, "*.rs")}
        expected = {name for name in snapshot if name.endswith(".rs")
                    and any(Path(name).is_relative_to(member) for member in MEMBERS)}
        require(observed == expected and expected, "relocated workspace Rust closure differs")
