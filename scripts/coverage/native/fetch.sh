#!/usr/bin/env bash
set -euo pipefail
export CARGO_NET_OFFLINE=false
cargo fetch --locked --manifest-path /workspace/Cargo.toml
cargo fetch --locked --manifest-path /workspace/scripts/screenshot/Cargo.toml
cargo fetch --locked --manifest-path /workspace/tools/e2e-host-app/Cargo.toml
cargo fetch --locked --manifest-path /workspace/tools/host-support/Cargo.toml
cargo fetch --locked --manifest-path /workspace/tools/manual-host-egui/Cargo.toml
cargo fetch --locked --manifest-path /workspace/tools/manual-host-floem/Cargo.toml
cargo fetch --locked --manifest-path /workspace/tools/manual-host-gpui/Cargo.toml
