#!/usr/bin/env python3
"""Export the optional Linux IME target before guarded legacy-volume cleanup."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Callable

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.verification.matrix_export import safe, verify_saved
from scripts.verification.records import save_json

TARGET = "kcu-v010-linux-target"
CACHE = ROOT / "scripts/maintenance/docker-cache.py"
EXPORTER = ROOT / "scripts/verification/matrix_export.py"
Runner = Callable[..., subprocess.CompletedProcess[str]]


def _write(path: Path, record: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    save_json(path, record)


def _preview(target: str, runner: Runner) -> dict[str, object]:
    result = runner([sys.executable, str(CACHE)], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError("docker-cache preview failed")
    preview = json.loads(result.stdout)
    rows = [row for row in preview.get("volumes", []) if row.get("name") == target]
    if len(rows) != 1:
        raise RuntimeError("target preview record is missing or ambiguous")
    return rows[0]


def run_lifecycle(
    target: str,
    output: Path,
    cleanup_json: Path,
    partial: bool,
    runner: Runner = subprocess.run,
) -> int:
    if target != TARGET:
        raise ValueError("only the fixed Linux target is allowed")
    output = safe(output)
    cleanup_json = safe(cleanup_json)
    if cleanup_json.exists() and (cleanup_json.is_symlink() or not cleanup_json.is_file()):
        raise ValueError("cleanup receipt must be a regular file")
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise ValueError("native export output must be fresh")
    record: dict[str, object] = {"target": target, "export": "not_started", "cleanup": "not_started"}
    try:
        preview = _preview(target, runner)
    except (RuntimeError, ValueError, json.JSONDecodeError) as error:
        record.update({"cleanup": "preserved_unknown", "reason": str(error)})
        _write(cleanup_json, record)
        return 1
    if preview.get("state") == "absent":
        record.update({"target_absent": True, "cleanup": "no-op"})
        _write(cleanup_json, record)
        return 0
    if preview.get("eligible_for_removal") is not True:
        record.update({"cleanup": "preserved_preview_rejection", "preview": preview})
        _write(cleanup_json, record)
        return 1

    image = os.environ.get("KCU_NATIVE_EXPORT_IMAGE", "kcu-screenshot-linux-arm64:local")
    image_id = runner(["docker", "image", "inspect", image, "--format", "{{.Id}}"], capture_output=True, text=True, check=False)
    resolved_image = image_id.stdout.strip()
    if image_id.returncode != 0 or not re.fullmatch(r"sha256:[0-9a-f]{64}", resolved_image):
        record.update({"cleanup": "preserved_image_identity_failure"})
        _write(cleanup_json, record)
        return 1
    record["image_id"] = resolved_image
    export_command = [
        "docker", "run", "--rm", "--platform", "linux/arm64",
        "--pull", "never", "--network", "none",
        "--mount", f"type=volume,src={target},dst=/target,readonly",
        "--mount", f"type=bind,src={output.parent},dst=/artifacts",
        "--mount", f"type=bind,src={ROOT},dst=/workspace,readonly",
        resolved_image, "python3", "-B", "/workspace/scripts/verification/matrix_export.py",
        "--target", "/target", "--output", f"/artifacts/{output.relative_to(output.parent)}", "--mode", "ime",
    ]
    if partial:
        export_command.append("--partial")
    exported = runner(export_command, capture_output=True, text=True, check=False)
    record["export_exit"] = exported.returncode
    if exported.returncode != 0:
        record.update({"export": "failed", "cleanup": "preserved_export_failure"})
        _write(cleanup_json, record)
        return 1
    try:
        receipt = verify_saved(output)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        record.update({"export": "save_failed", "cleanup": "preserved_save_failure", "reason": str(error)})
        _write(cleanup_json, record)
        return 1

    if (
        receipt.get("schema") != "kcu-native-target-export-v1"
        or receipt.get("mode") != "ime"
        or type(receipt.get("partial")) is not bool
        or receipt.get("partial") is not partial
    ):
        record.update({"export": "save_failed", "cleanup": "preserved_save_failure", "reason": "export receipt mode/partial mismatch"})
        _write(cleanup_json, record)
        return 1
    record["export"] = "saved_and_verified"
    removed = runner([sys.executable, str(CACHE), "--remove", TARGET], capture_output=True, text=True, check=False)
    record["cleanup_exit"] = removed.returncode
    record["cleanup"] = "removed" if removed.returncode == 0 else "preserved_cleanup_failure"
    _write(cleanup_json, record)
    return 0 if removed.returncode == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", default=TARGET)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cleanup-json", type=Path, required=True)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    return run_lifecycle(args.target, args.output, args.cleanup_json, args.partial)


if __name__ == "__main__":
    raise SystemExit(main())
