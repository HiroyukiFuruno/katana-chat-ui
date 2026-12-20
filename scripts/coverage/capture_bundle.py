"""Preserve every declared official object/profile and reexport unchanged counts."""
from pathlib import Path
import shlex
import sys

from common import artifact, command, evidence_text, require, save_json, sha256, successful
from coverage_data import document, same_measurement

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.verification.records import copy_artifact


def export_argv(record,*,io=None):
    lines = [line.strip()[9:-1] for line in evidence_text(record,io=io).splitlines()
             if line.strip().startswith("Running `") and line.strip().endswith("`")
             and "llvm-cov export " in line]
    require(len(lines) == 1, "exactly one actual cargo LLVM export invocation required")
    argv = shlex.split(lines[0])
    require(Path(argv[0]).name == "llvm-cov" and argv[1:3] == ["export", "-format=text"],
            "unexpected actual export")
    require(argv[-2] == "-ignore-filename-regex", "original ignore policy absent")
    require("--dump" not in argv, "dump is not a JSON export")
    return argv


def inputs(argv, root, target):
    objects = [(root / argv[i + 1]).absolute() for i, value in enumerate(argv[:-1]) if value == "-object"]
    profiles = [Path(v.split("=", 1)[1]) for v in argv if v.startswith("-instr-profile=")]
    require(objects and len(objects) == len(set(objects)) and len(profiles) == 1,
            "ambiguous object/profile inventory")
    indexed = profiles[0]
    listing = indexed.with_name(indexed.stem + "-profraw-list")
    raw = [(root / line).absolute() for line in listing.read_text().splitlines() if line]
    require(raw and len(raw) == len(set(raw)), "empty/duplicate raw profile list")
    require(set(target.rglob("*.profraw")) == set(raw), "unknown/missing fresh raw profile")
    require(set(target.rglob("*.profdata")) == {indexed}, "unknown/missing indexed profile")
    require(all(p.is_relative_to(target) for p in objects + raw + [indexed]), "input outside fresh target")
    return objects, raw, indexed


def preserve(paths, root, target):
    records = []
    for path in paths:
        require(path.is_file() and not path.is_symlink(), "nonregular capture input")
        saved = target / path.relative_to(root)
        saved.parent.mkdir(parents=True, exist_ok=True)
        before = sha256(path)
        copy_artifact(path, saved)
        require(before == sha256(saved) == sha256(path), "object/profile changed while saving")
        records.append({"original": str(path), "saved": str(saved), "sha256": before,
                        "bytes": saved.stat().st_size})
    return records


def bundle(root, out, target, exported, baseline, source, run_record):
    argv = export_argv(exported)
    objects, raw, indexed = inputs(argv, root, target)
    destination = out / "capture"
    destination.mkdir(exist_ok=False)
    records = preserve(objects + raw + [indexed], root, destination)
    saved = {r["original"]: r["saved"] for r in records}
    replay = [saved.get(str((root / value).absolute()), value)
              if i and argv[i - 1] == "-object" else value for i, value in enumerate(argv)]
    replay = ["-instr-profile=" + saved[str(indexed)] if v.startswith("-instr-profile=") else v
              for v in replay]
    empty = out / "empty-build-id-search"
    empty.mkdir()
    replay[2:2] = ["--check-binary-ids", "--debuginfod=false", "--debug-file-directory=" + str(empty)]
    result = command(root, out, "official-reexport", replay)
    successful(result, diagnostics=True)
    from artifacts import checked_json, read_json
    original, repeated = read_json(baseline), read_json(result["stdout"]["path"])
    same_measurement(original, repeated)
    manifest = {"objects": len(objects), "raw_profiles": len(raw), "files": records,
                "original_export_argv": argv, "source_snapshot": str(source),
                "run": artifact(run_record), "reexport": artifact(out / "official-reexport.command.json"),
                "counts_mapping_segments_functions_exact": True, "release_admission": False}
    save_json(destination / "manifest.json", manifest)
    return artifact(destination / "manifest.json"), document(original)
