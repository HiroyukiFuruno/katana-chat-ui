"""Cargo metadata target resolution."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from cargo_guard_arguments import _cargo_indexes, _operation_index
from cargo_guard_targets import validate_targets


def _metadata_target(result, manifest: str) -> Path:
    try:
        payload = json.loads(result.stdout)
        target = Path(payload["target_directory"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise RuntimeError(f"cargo metadata returned invalid target for {manifest}") from error
    return target


def metadata_target_paths(root: Path, command: list[str], manifests: tuple[str, ...], runner=subprocess.run) -> list[Path]:
    _, subcommand_index = _operation_index(command)
    prefix = command[:subcommand_index]
    tail_args = command[subcommand_index + 1 :]
    if any(argument == "--manifest-path" or argument.startswith("--manifest-path=") or argument == "--target-dir" or argument.startswith("--target-dir=") for argument in tail_args):
        raise ValueError("cleanup does not accept --manifest-path or --target-dir")
    metadata_tail = tail_args if command[subcommand_index] == "clean" else []
    targets: list[Path] = []
    for manifest in manifests:
        metadata = prefix + ["metadata", *metadata_tail, "--manifest-path", str(root / manifest), "--no-deps", "--offline", "--locked", "--format-version", "1"]
        result = runner(metadata, capture_output=True, text=True, check=False, cwd=root)
        if result.returncode != 0:
            raise RuntimeError(f"cargo metadata failed for {manifest}: exit {result.returncode}")
        target = _metadata_target(result, manifest)
        targets.append(target if target.is_absolute() else root / target)
    return validate_targets(root, targets)


def producer_target_paths(root: Path, command: list[str], manifests: tuple[str, ...], runner=subprocess.run) -> list[Path]:
    _, subcommand_index = _cargo_indexes(command)
    prefix = command[:subcommand_index]
    command_cwd = Path.cwd().resolve()
    metadata_env = os.environ.copy()
    metadata_options: list[str] = []
    arguments = command[subcommand_index + 1 :]
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        if argument == "--":
            break
        if argument == "--target-dir":
            index += 1
            if index >= len(arguments) or arguments[index] == "--" or arguments[index].startswith("-"):
                raise ValueError("producer --target-dir requires a value")
            target_dir = Path(arguments[index])
            if not target_dir.is_absolute():
                target_dir = command_cwd / target_dir
            metadata_env["CARGO_TARGET_DIR"] = str(target_dir)
        elif argument.startswith("--target-dir="):
            value = argument.partition("=")[2]
            if not value:
                raise ValueError("producer --target-dir requires a value")
            target_dir = Path(value)
            if not target_dir.is_absolute():
                target_dir = command_cwd / target_dir
            metadata_env["CARGO_TARGET_DIR"] = str(target_dir)
        elif argument == "--config":
            index += 1
            if index >= len(arguments) or arguments[index] == "--" or arguments[index].startswith("-"):
                raise ValueError("producer --config requires a value")
            metadata_options.extend(("--config", arguments[index]))
        elif argument.startswith("--config="):
            if not argument.partition("=")[2]:
                raise ValueError("producer --config requires a value")
            metadata_options.append(argument)
        index += 1
    targets: list[Path] = []
    for manifest in manifests:
        metadata = prefix + metadata_options + ["metadata", "--manifest-path", str(root / manifest), "--no-deps", "--offline", "--locked", "--format-version", "1"]
        result = runner(metadata, capture_output=True, text=True, check=False, cwd=command_cwd, env=metadata_env)
        if result.returncode != 0:
            raise RuntimeError(f"cargo metadata failed for {manifest}: exit {result.returncode}")
        target = _metadata_target(result, manifest)
        targets.append(target if target.is_absolute() else root / target)
    return targets
