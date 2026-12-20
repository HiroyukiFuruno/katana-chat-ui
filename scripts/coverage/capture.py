#!/usr/bin/env python3
"""Capture a fresh Mac cohort; capture completion never approves a matrix."""
import argparse
import os
import shutil
import subprocess
from pathlib import Path
import sys

from common import (MEMBERS, artifact, checked_json, command, evidence_text, head,
                    require, save_json, snapshot, source_modes, successful, threshold)
from capture_bundle import bundle, export_argv
from safe_output import fresh_output
from coverage_data import strict_gate
from cargo_gate import cli_threshold
from plan import COMPILER
from reviewed_anchor import integer_totals

ROOT = Path(__file__).resolve().parents[2]
TRACE0 = ["llvm-cov", "--workspace", "--all-features", "--locked", "--summary-only"]
TRACE1 = ["llvm-cov", "--workspace", "--all-features", "--locked", "--no-report", "--lib"]
MAC_GATE = ["llvm-cov", "report", "--summary-only", "--fail-under-lines", "100", "--fail-uncovered-lines", "0"]
TARGET_INITIALIZER = ROOT / "scripts/maintenance/init-cargo-target.py"


def environment(target):
    result = dict(os.environ)
    forbidden = ("CARGO_ENCODED_RUSTFLAGS", "RUSTC_WRAPPER", "RUSTC_WORKSPACE_WRAPPER", "RUSTC",
                 "CARGO_BUILD_TARGET", "LLVM_COV", "LLVM_PROFDATA", "LLVM_PROFILE_FILE", "CARGO_LLVM_COV_TARGET_DIR")
    require(not any(result.get(n) for n in forbidden), "unreviewed compiler/tool override")
    require(result.get("RUSTFLAGS", "-D warnings") in ("", "-D warnings"), "unreviewed Rust flags")
    result.pop("KCU_IME_STATE_TRACE", None)
    available = os.cpu_count() or 2
    jobs = max(1, min(6, available - 1, int(result.get("CARGO_BUILD_JOBS", "6"))))
    result.update(RUSTFLAGS="-D warnings", CARGO_TARGET_DIR=str(target), CARGO_INCREMENTAL="0", CARGO_BUILD_JOBS=str(jobs),
                  RUSTUP_TOOLCHAIN="1.100.1", CARGO_TERM_COLOR="never", DEBUGINFOD_URLS="")
    return result


def target_parent(source):
    configured = os.environ.get("CARGO_TARGET_DIR")
    if not configured:
        return source / "target"
    candidate = Path(configured)
    return candidate if candidate.is_absolute() else source / candidate


def cohort_leaf(parent, output):
    name = output.parent.name if output.name == "measurement" else output.name
    require(name not in ("", ".", "..") and "/" not in name and "\\" not in name,
            "coverage cohort leaf is unsafe")
    return parent / "coverage-required" / name


def initialize_target(source, output, name, target):
    init_environment = dict(os.environ)
    init_environment["CARGO_TARGET_DIR"] = str(target)
    record = command(source, output, name,
                     [sys.executable, "-B", str(TARGET_INITIALIZER), "--root", str(source),
                      "--target-dir", str(target)], init_environment)
    successful(record)
    return record


def prepare_targets(source, output, protected):
    selected = target_parent(source)
    lexical_parent = Path(os.path.normpath(str(selected.absolute())))
    require(not output.is_relative_to(lexical_parent) and not lexical_parent.is_relative_to(output),
            "target parent overlaps measurement evidence")
    target = fresh_output(cohort_leaf(lexical_parent, output),
                          [lexical_parent / "coverage-required"], protected + [output])
    parent_record = initialize_target(source, output, "target-parent-init", selected)
    parent = lexical_parent
    leaf_record = initialize_target(source, output, "target-leaf-init", target)
    return target, {"parent_selected": str(selected), "parent": str(parent), "leaf": str(target),
                    "commands": {"target-parent-init": parent_record, "target-leaf-init": leaf_record}}


def compiler(root, out, env):
    records = {}
    for name, argv in (("rustc", ["rustc", "-vV"]), ("cargo-llvm-cov", ["cargo", "llvm-cov", "--version"])):
        records[name] = command(root, out, name, argv, env)
        successful(records[name])
    text = evidence_text(records["rustc"])
    require(all(f"{label}: {COMPILER[key]}" in text for key, label in
                (("release", "release"), ("commit", "commit-hash"), ("llvm", "LLVM version"))),
            "Mac compiler differs from pinned matrix compiler")
    require("cargo-llvm-cov 0.9.4" in evidence_text(records["cargo-llvm-cov"]), "cargo-llvm-cov differs")
    return records


def capture(out):
    require(sys.platform == "darwin", "fresh baseline requires the Mac producer")
    protected = [ROOT / name for name in ("scripts", "crates", "tools", ".git", "Cargo.lock", "Cargo.toml")]
    out = fresh_output(out, [ROOT / "tmp"], protected)
    protected += [ROOT / name for name in snapshot(ROOT)]
    out.mkdir(parents=True, exist_ok=False)
    target, targets = prepare_targets(ROOT, out, protected)
    env = environment(target)
    before = snapshot(ROOT)
    save_json(out / "before-source.json", before)
    modes = source_modes(ROOT, before)
    save_json(out / "source-modes.json", modes)
    base_head = head(ROOT)
    records = dict(targets["commands"])
    records.update(compiler(ROOT, out, env))
    guard = [str(ROOT / "scripts/maintenance/cargo-guard"), "run", "--", "cargo"]
    metadata = command(ROOT, out, "metadata", guard + ["metadata", "--locked", "--all-features", "--no-deps", "--format-version", "1"], env)
    successful(metadata)
    records["metadata"]=metadata
    model = checked_json(metadata["stdout"])
    require({str(Path(p["manifest_path"]).parent.relative_to(ROOT)) for p in model["packages"]} == MEMBERS,
            "all seven workspace members required")
    for name, flags, trace in (("trace0", TRACE0, "0"), ("trace1", TRACE1, "1")):
        records[name] = command(ROOT, out, name, guard + flags, dict(env, KCU_IME_STATE_TRACE=trace))
        records[name]["trace"] = trace
        successful(records[name])
    records["mac-gate"] = command(ROOT, out, "mac-gate", guard + MAC_GATE, env)
    require(records["mac-gate"]["exit"] in (0, 1), "Mac gate failed before a valid measurement")
    records["json"] = command(ROOT, out, "json", guard + ["llvm-cov", "report", "--json", "--output-path", str(out / "coverage.json"), "--verbose"], env)
    successful(records["json"])
    actual_export = export_argv(records["json"])
    cov = Path(actual_export[0])
    tools = {"llvm_cov": artifact(cov), "llvm_profdata": artifact(cov.with_name("llvm-profdata"))}
    versions = {}
    for tool, record in tools.items():
        records[tool] = command(ROOT, out, tool, [record["path"], "--version"], env)
        successful(records[tool], diagnostics=True)
        from artifacts import check_artifact
        versions[tool] = check_artifact(records[tool]["stdout"]).read_text()
        require("23.1.5-rust-1.100.1-stable" in versions[tool], "LLVM tool version differs")
    after = snapshot(ROOT)
    save_json(out / "after-source.json", after)
    require(before == after and base_head == head(ROOT), "source/HEAD changed during fresh Mac capture")
    plugin = shutil.which("cargo-llvm-cov", path=env.get("PATH"))
    require(plugin is not None, "cargo-llvm-cov binary is absent")
    run = {"cargo_llvm_cov_binary": artifact(Path(plugin).resolve()), "schema": "fresh-mac-coverage-run-v1", "canonical_cargo": str(Path(os.environ.get("CARGO_HOME", str(Path.home()/".cargo"))).resolve()), "base_head": base_head, "source_state": "worktree", "python": sys.executable, "code_root": str(ROOT),
           "source_snapshot": artifact(out / "before-source.json"),
           "source_after": artifact(out / "after-source.json"),
           "source_modes": artifact(out / "source-modes.json"), "output": str(out), "commands": records,
           "workspace_metadata": metadata["stdout"], "target": str(target), "targets": targets,
           "release_admission": False}
    save_json(out / "run.json", run)
    captured, data = bundle(ROOT, out, target, records["json"], out / "coverage.json", out / "before-source.json", out / "run.json")
    gate = strict_gate(checked_json(artifact(out / "coverage.json")))
    cli=cli_threshold(checked_json(artifact(out/'coverage.json')),actual_export[-1],ROOT,before)
    from artifacts import check_artifact
    require(not check_artifact(records['mac-gate']['stderr']).read_bytes(),'unexpected Mac threshold stderr/error')
    require(records['mac-gate']['exit']==cli['exit'],'Mac gate/official CLI criteria disagree')
    require(before == snapshot(ROOT) and modes == source_modes(ROOT, before) and base_head == head(ROOT), "source/HEAD/modes changed during official reexport")
    manifest = checked_json(captured)
    proposal = {"schema": "fresh-mac-capture-candidate-v1", "base_head": base_head, "source_state": "worktree",
        "scope": "workspace/all-features", "workspace": str(ROOT),
        "source_snapshot": run["source_snapshot"], "workspace_metadata": metadata["stdout"],
        "workspace_manifest": artifact(ROOT / "Cargo.toml"),
        "workspace_manifests": [artifact(ROOT / member / "Cargo.toml") for member in sorted(MEMBERS)],
        "baseline": {"capture": captured, "json": artifact(out / "coverage.json")},
        "tools": tools, "tool_versions": versions, "compiler": COMPILER,
        "ignore_filename_regex": actual_export[-1],
        "expected": {"source_count": len(before), "objects": manifest["objects"],
            "raw_profiles": manifest["raw_profiles"], "auxiliary_profiles": 1,
            "files": len(data["files"]), "function_records": len(data["functions"]),
            "totals": integer_totals(data)},
        "mac_gate": gate, "cli_threshold": cli, "release_admission": False}
    save_json(out / "anchor-candidate-inputs.json", proposal)
    return records["mac-gate"]["exit"]


def main():
    threshold()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    return capture(Path(args.output))


if __name__ == "__main__":
    from artifacts import InvalidEvidence
    try:
        sys.exit(main())
    except (InvalidEvidence, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
