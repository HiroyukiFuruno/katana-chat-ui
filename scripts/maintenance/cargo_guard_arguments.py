"""Cargo command parsing helpers."""

from __future__ import annotations

from pathlib import Path

MAINTENANCE_SUBCOMMANDS = {"clean", "sweep"}


def _is_cargo_executable(value: str) -> bool:
    name = Path(value).name
    return name == "cargo" or name == "cargo.exe" or name.startswith("cargo-")


def _cargo_indexes(command: list[str]) -> tuple[int, int]:
    for index, value in enumerate(command):
        if _is_cargo_executable(value):
            skip_value = False
            for subcommand_index, argument in enumerate(command[index + 1 :], index + 1):
                if argument == "--":
                    break
                if skip_value:
                    skip_value = False
                    continue
                if argument in {"--config", "--color", "-Z"}:
                    skip_value = True
                    continue
                if argument.startswith("-") or argument.startswith("+"):
                    continue
                return index, subcommand_index
    raise ValueError("the command does not contain a Cargo executable and subcommand")


def cargo_subcommand(command: list[str]) -> str | None:
    try:
        return command[_cargo_indexes(command)[1]]
    except ValueError:
        return None


def _operation_index(command: list[str]) -> tuple[str, int]:
    for index in range(len(command) - 1, -1, -1):
        if command[index] in MAINTENANCE_SUBCOMMANDS:
            return command[index], index
    raise ValueError("cleanup command does not contain clean or sweep")
