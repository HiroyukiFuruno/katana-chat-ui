"""Fresh output only: lexical and physical containment before any tool/write."""
from pathlib import Path
from common import require


def fresh_output(value, allowed_roots, protected=()):
    raw = Path(value)
    require(".." not in raw.parts, "output contains parent traversal")
    path = raw.absolute()
    for parent in (path, *path.parents):
        require(not parent.is_symlink(), "output has a symlink component")
        require(not parent.exists() or parent.is_dir(), "output parent is not a directory")
    resolved = path.resolve(strict=False)
    roots = [Path(root).resolve(strict=False) for root in allowed_roots]
    require(any(resolved != root and resolved.is_relative_to(root) for root in roots),
            "output escapes dedicated artifact roots")
    require(not path.exists(), "output already exists")
    for item in protected:
        other = Path(item).resolve(strict=False)
        require(not (resolved == other or resolved.is_relative_to(other) or other.is_relative_to(resolved)),
                "output overlaps source or input evidence")
    return resolved
