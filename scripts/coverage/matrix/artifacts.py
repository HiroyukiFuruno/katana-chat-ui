"""Immutable input validation for the unintegrated LLVM matrix collector."""

import hashlib
import json
from pathlib import Path
from io_paths import io_operation, io_for


class InvalidEvidence(ValueError):
    """Evidence is incomplete or differs from the reviewed input."""


def require(condition, message):
    if not condition:
        raise InvalidEvidence(message)


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@io_operation
def artifact(path, *, io=None):
    path = Path(path).absolute()
    return {"path": str(path), "sha256": sha256(io.physical(path))}


@io_operation
def check_artifact(record, *, io=None):
    require(isinstance(record, dict), "artifact must be an object")
    require(set(record) == {"path", "sha256"}, "unexpected artifact fields")
    path = io.physical(record["path"])
    require(path.is_absolute() and path.is_file() and not path.is_symlink(),
            f"missing/relative/symlink artifact: {path}")
    require(sha256(path) == record["sha256"], f"SHA mismatch: {path}")
    return path


def _read_json_physical(path):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(Path(path).read_text(), object_pairs_hook=unique_pairs,
                      parse_constant=lambda value: require(False, f"invalid JSON: {value}"))


@io_operation
def read_json(path, *, io=None):
    return _read_json_physical(io.physical(path))


@io_operation
def checked_json(record, *, io=None):
    return _read_json_physical(check_artifact(record, io=io))


@io_operation
def save_json(path, data, *, io=None):
    with io.physical(path).open("x") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


@io_operation
def check_sources(plan, expected_count=628, *, io=None):
    snapshot = checked_json(plan["source_snapshot"], io=io)
    require(type(expected_count) is int and expected_count > 0, "invalid expected source count")
    require(len(snapshot) == expected_count,
            f"original {expected_count}-source snapshot required")
    root = Path(plan["workspace"])
    require(root.is_absolute() and io.directory(root).is_dir(), "invalid workspace")
    for relative, expected in snapshot.items():
        path = io.physical(root / relative)
        require(not Path(relative).is_absolute() and ".." not in Path(relative).parts,
                "source path escapes workspace")
        require(path.is_file() and not path.is_symlink(), f"missing source: {relative}")
        require(sha256(path) == expected, f"source SHA mismatch: {relative}")
    return snapshot


@io_operation
def check_profile_closure(producer, *, io=None):
    profiles = producer["profiles"] + producer["auxiliary_profiles"]
    expected = {str(check_artifact(item, io=io)) for item in profiles}
    require(len(expected) == len(profiles), "duplicate profile artifact")
    roots = [io.directory(value) for value in producer["profile_roots"]]
    require(roots and all(p.is_absolute() and p.is_dir() and not p.is_symlink()
                          for p in roots), "missing profile root")
    observed = set()
    for root in roots:
        for path in root.rglob("*"):
            require(not path.is_symlink(), f"symlink in profile root: {path}")
            io.physical(io.canonical(path))
            if path.suffix in {".profraw", ".profdata"}:
                observed.add(str(path))
    require(observed == expected,
            f"unknown/missing profile producer: extra={sorted(observed - expected)}, "
            f"missing={sorted(expected - observed)}")
