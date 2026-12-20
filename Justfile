set shell := ["bash", "-uc"]

REPO_ROOT := justfile_directory()
RTK := env_var_or_default("RTK", `command -v rtk 2> /dev/null || true`)
RTK_CMD := if RTK == "" { "" } else { RTK + " " }
JOBS := env_var_or_default("JOBS", "2")
export RUSTFLAGS := env_var_or_default("RUSTFLAGS", "-D warnings")
export PYTHONDONTWRITEBYTECODE := "1"
CARGO := env_var_or_default("CARGO", "cargo")
CARGO_TARGET_DIR := env_var_or_default("CARGO_TARGET_DIR", "target")
GUARDED_CARGO := "\"" + REPO_ROOT + "/scripts/maintenance/cargo-guard\""
VERSION := env_var_or_default("VERSION", `awk -F '"' '/^version = / { print $2; exit }' Cargo.toml`)
COVERAGE_MIN_LINES := env_var_or_default("COVERAGE_MIN_LINES", "100")
E2E_HOST_MANIFEST := "tools/e2e-host-app/Cargo.toml"
HOST_SUPPORT_MANIFEST := "tools/host-support/Cargo.toml"
MANUAL_EGUI_MANIFEST := "tools/manual-host-egui/Cargo.toml"
MANUAL_FLOEM_MANIFEST := "tools/manual-host-floem/Cargo.toml"
MANUAL_GPUI_MANIFEST := "tools/manual-host-gpui/Cargo.toml"
SCREENSHOT_MANIFEST := "scripts/screenshot/Cargo.toml"
SCREENSHOT_REQUEST := "scripts/screenshot/examples/standard-chat.json"
SCREENSHOT_REQUEST_DIR := "scripts/screenshot/examples"
HARNESS_SCREENSHOT_OUTPUT := CARGO_TARGET_DIR + "/harness-screenshots"
NATIVE_HARNESS_SCREENSHOT_OUTPUT := CARGO_TARGET_DIR + "/native-harness-screenshots"

[private]
default: help

help:
    @just --list --unsorted

import "just/maintenance.just"
import "just/quality.just"
import "just/hosts.just"
import "just/release.just"
