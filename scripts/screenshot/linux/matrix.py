#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import platform
import re
import subprocess
from pathlib import Path

HOSTS = ("egui", "floem", "gpui")
SCENARIOS = {"empty-chat", "standard-chat", "thinking-chat", "narrow-chat", "tall-chat"}
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--requests", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def load_json(path):
    with path.open(encoding="utf-8") as source:
        return json.load(source)


def validate_baseline(baseline, request_names):
    if request_names != SCENARIOS:
        raise ValueError("all five required scenarios must be present")
    if baseline.get("architecture") != "aarch64":
        raise ValueError("baseline architecture must be aarch64")
    scenarios = baseline.get("scenarios")
    if not isinstance(scenarios, dict) or set(scenarios) != request_names:
        raise ValueError("baseline scenarios must exactly match request files")
    for name, scenario in scenarios.items():
        viewport = scenario.get("viewport", {})
        hashes = scenario.get("sha256", {})
        if set(hashes) != set(HOSTS) or not valid_viewport(viewport):
            raise ValueError(f"invalid baseline scenario: {name}")
        if not all(isinstance(value, str) and SHA256.fullmatch(value) for value in hashes.values()):
            raise ValueError(f"invalid baseline hash: {name}")


def valid_viewport(viewport):
    return (isinstance(viewport, dict) and set(viewport) == {"width", "height"}
            and type(viewport["width"]) is int and type(viewport["height"]) is int
            and 320 <= viewport["width"] <= 4096 and 240 <= viewport["height"] <= 4096)


def validate_requests(paths, baseline):
    requests = {path.stem: load_json(path) for path in paths}
    for name, request in requests.items():
        if request.get("viewport") != baseline["scenarios"][name]["viewport"]:
            raise ValueError(f"viewport differs from baseline: {name}")
    return requests


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def process_snapshot(pid):
    path = Path(f"/proc/{pid}/stat")
    try:
        fields = path.read_text(encoding="utf-8").rsplit(")", 1)[1].strip().split()
        return {
            "pid": pid,
            "state": fields[0],
            "ppid": fields[1],
            "starttime": fields[19],
        }
    except (OSError, IndexError) as error:
        return {"pid": pid, "status": "unavailable", "error": str(error)}


def binary_record(host):
    root = Path(__file__).resolve().parents[3]
    target = Path(os.environ.get("CARGO_TARGET_DIR", root / "target/native-harness" / host))
    if not target.is_absolute():
        target = root / target
    binary = target / "release" / f"manual-host-{host}"
    record = {"path": str(binary), "exists": binary.is_file()}
    if binary.is_file():
        with binary.open("rb") as stream:
            record["sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    return record


def write_execution_record(case_dir, host, command, pid, started_at, start_state,
                           finished_at, finished_state, returncode):
    diagnostics = case_dir / "failure-diagnostics"
    record = {
        "command": command,
        "cwd": str(Path.cwd()),
        "display": os.environ.get("DISPLAY"),
        "pid": pid,
        "started_at": started_at,
        "finished_at": finished_at,
        "returncode": returncode,
        "process_start": start_state,
        "process_end": finished_state,
        "binary": binary_record(host),
        "app_output": str(case_dir / "capture.log"),
        "failure_diagnostics": sorted(
            str(path.relative_to(case_dir)) for path in diagnostics.rglob("*") if path.is_file()
        ) if diagnostics.is_dir() else [],
    }
    with (case_dir / "execution.json").open("x", encoding="utf-8") as output:
        output.write(json.dumps(record, indent=2) + "\n")


def run_case(name, host, baseline, output, requests_dir):
    case_dir = output / name / host
    case_dir.mkdir(parents=True, exist_ok=True)
    request = requests_dir / f"{name}.json"
    expected = baseline["scenarios"][name]["sha256"][host]
    command = ["cargo", "run", "--locked", "--manifest-path", "scripts/screenshot/Cargo.toml", "--", "--native-host", host, "--native-request", str(request), "--native-baseline-sha256", expected, "--output", str(case_dir)]
    started_at = timestamp()
    process = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    start_state = process_snapshot(process.pid)
    stdout, _ = process.communicate()
    finished_at = timestamp()
    finished_state = {"status": "exited", "returncode": process.returncode}
    (case_dir / "capture.log").write_text(stdout, encoding="utf-8")
    write_execution_record(
        case_dir, host, command, process.pid, started_at, start_state,
        finished_at, finished_state, process.returncode,
    )
    if process.returncode:
        raise RuntimeError(f"capture failed: {name}/{host}")
    png = case_dir / f"native-{host}.png"
    return png, expected


def png_dimensions(path):
    data = path.read_bytes()
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError(f"invalid PNG: {path}")
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def verify_png(path, expected_hash, viewport):
    actual_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    dimensions = png_dimensions(path)
    expected_dimensions = (viewport["width"], viewport["height"])
    if actual_hash != expected_hash or dimensions != expected_dimensions:
        raise ValueError(f"baseline mismatch: {path}")
    return {"path": str(path), "sha256": actual_hash, "dimensions": dimensions}


def write_summary(path, metadata):
    path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")


def run_matrix(args, images):
    if platform.system() != "Linux" or platform.machine() not in ("aarch64", "arm64"):
        raise SystemExit("unsupported architecture; expected aarch64")
    baseline = load_json(args.baseline)
    paths = sorted(args.requests.glob("*.json"))
    names = {path.stem for path in paths}
    validate_baseline(baseline, names)
    validate_requests(paths, baseline)
    for name in sorted(names):
        for host in HOSTS:
            png, expected = run_case(name, host, baseline, args.output, args.requests)
            images[f"{name}/{host}"] = verify_png(png, expected, baseline["scenarios"][name]["viewport"])
    return {"status": "passed", "architecture": platform.machine(), "baseline": str(args.baseline), "images": images}


def failed_metadata(args, images, error):
    return {
        "status": "failed",
        "architecture": platform.machine(),
        "baseline": str(args.baseline),
        "images": images,
        "diagnosis": {"type": type(error).__name__, "message": str(error)},
    }


def main():
    args = arguments()
    args.output.mkdir(parents=True, exist_ok=True)
    images = {}
    summary_path = args.output / "summary.json"
    write_summary(summary_path, {"status": "running"})
    try:
        write_summary(summary_path, run_matrix(args, images))
    except BaseException as error:
        write_summary(summary_path, failed_metadata(args, images, error))
        raise


if __name__ == "__main__":
    main()
