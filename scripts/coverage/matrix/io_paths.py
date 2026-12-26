"""Explicit canonical identities and physical I/O; no ambient resolver fallback."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path, PurePosixPath
from types import MappingProxyType

_EXPLICIT = ContextVar("coverage_explicit_io_required", default=False)


def require(condition, message):
    from artifacts import require as check
    check(condition, message)


def canonical_path(value):
    text = str(value)
    path = Path(text)
    require(path.is_absolute() and ".." not in path.parts and str(path) == text,
            "noncanonical path or parent traversal")
    return path


def safe_components(path):
    for current in (path, *path.parents):
        require(not current.is_symlink(), "symlink in I/O path")
    require(path.resolve(strict=False) == path, "physical alias in I/O path")
    return path


def _within(path, root):
    # 正規化済みの絶対パスの要素を比較する。物理パスは毎回別途検査する。
    if isinstance(path, PurePosixPath):
        prefix = root.parts
        return path.parts[:len(prefix)] == prefix
    return path.is_relative_to(root)


class CanonicalIO:
    def __init__(self, canonical_roots, bindings):
        require(set(canonical_roots) == set(bindings) and len(canonical_roots) == len(set(canonical_roots))
                and bool(bindings), "missing/extra canonical root binding")
        self.bindings = {canonical_path(key): safe_components(canonical_path(value)) for key, value in bindings.items()}
        self.bindings = MappingProxyType(self.bindings)
        self.external_pin = None
        for actual in self.bindings.values():
            require(actual.is_dir(), "physical root absent")
        actuals = list(self.bindings.values())
        for index, left in enumerate(actuals):
            for right in actuals[index + 1:]:
                require(not any(left.samefile(parent) for parent in (right, *right.parents))
                        and not any(right.samefile(parent) for parent in (left, *left.parents)),
                        "physical root inode alias/overlap")
        for roots in (list(self.bindings), list(self.bindings.values())):
            for index, left in enumerate(roots):
                for right in roots[index + 1:]:
                    require(not (left.is_relative_to(right) or right.is_relative_to(left)),
                            "overlapping/aliased I/O roots")

    def verify_pin(self):
        if self.external_pin is not None:
            from artifacts import sha256
            path, expected = self.external_pin
            safe_components(path)
            require(path.is_file() and sha256(path) == expected, "external I/O binding changed")

    def physical(self, logical):
        path = canonical_path(logical)
        roots = [root for root in self.bindings if _within(path, root)]
        require(len(roots) == 1, "unbound canonical path")
        root = roots[0]
        result = safe_components(self.bindings[root] / path.relative_to(root))
        require(_within(result, self.bindings[root]), "physical root escape")
        return result

    def canonical(self, physical):
        path = safe_components(canonical_path(physical))
        roots = [root for root, actual in self.bindings.items() if _within(path, actual)]
        require(len(roots) == 1, "unbound physical path")
        root = roots[0]
        logical = root / path.relative_to(self.bindings[root])
        require(self.physical(logical) == path, "nonbijective path binding")
        return logical

    def directory(self, logical):
        path = self.physical(logical)
        require(path.is_dir(), "missing I/O directory")
        return path

    def files(self, logical, pattern):
        root = self.directory(logical)
        result = []
        for path in root.rglob("*"):
            safe_components(path)
            if path.match(pattern):
                result.append(self.canonical(path))
        return sorted(result)

    def source_alias(self, original, normalized):
        # LLVMの既存../表記だけは物理的に同一sourceへ戻ることを別検査する。
        normalized = canonical_path(normalized)
        roots = [root for root in self.bindings if normalized.is_relative_to(root)]
        require(len(roots) == 1, "unbound source alias")
        root = roots[0]
        raw = Path(original)
        require(raw.is_relative_to(root), "source alias outside logical root")
        actual = self.bindings[root] / raw.relative_to(root)
        current = self.bindings[root]
        for piece in raw.relative_to(root).parts:
            current /= piece
            require(not current.is_symlink() and current.resolve(strict=False).is_relative_to(self.bindings[root]),
                    "source alias symlink/escape")
        require(actual.resolve() == self.physical(normalized), "source alias changes file identity")
        return self.physical(normalized)


class IdentityIO:
    def physical(self, logical):
        return safe_components(canonical_path(logical))
    def canonical(self, physical):
        return self.physical(physical)
    directory = CanonicalIO.directory
    files = CanonicalIO.files
    def source_alias(self, original, normalized):
        path = self.physical(normalized)
        raw = Path(original)
        current = Path(raw.anchor)
        for piece in raw.parts[1:]:
            current /= piece
            require(not current.is_symlink(), "source alias symlink")
        require(raw.resolve() == path.resolve(), "source alias changes file identity")
        return path


def io_for(io):
    require(io is not None or not _EXPLICIT.get(), "bound operation omitted explicit I/O resolver")
    return IdentityIO() if io is None else io


@contextmanager
def operation(io):
    selected = io_for(io)
    token = _EXPLICIT.set(_EXPLICIT.get() or isinstance(selected, CanonicalIO))
    try:
        if isinstance(selected, CanonicalIO):
            selected.verify_pin()
        yield selected
        if isinstance(selected, CanonicalIO):
            selected.verify_pin()
    finally:
        _EXPLICIT.reset(token)


def io_operation(function):
    @wraps(function)
    def wrapped(*args, io=None, **kwargs):
        with operation(io) as selected:
            return function(*args, io=selected, **kwargs)
    return wrapped


def load_io(path, external_sha256):
    import re
    from artifacts import checked_json
    require(isinstance(external_sha256, str) and re.fullmatch(r"[0-9a-f]{64}", external_sha256),
            "external I/O binding SHA required")
    payload = checked_json({"path": str(Path(path).absolute()), "sha256": external_sha256})
    require(set(payload) == {"schema", "canonical_roots", "bindings"}
            and payload["schema"] == "coverage-canonical-io-v1", "invalid I/O binding schema")
    resolver = CanonicalIO(payload["canonical_roots"], payload["bindings"])
    resolver.external_pin = (safe_components(Path(path).absolute()), external_sha256)
    resolver.verify_pin()
    return resolver


def io_method(function):
    @wraps(function)
    def wrapped(self, *args, **kwargs):
        with operation(self.io):
            return function(self, *args, **kwargs)
    return wrapped
