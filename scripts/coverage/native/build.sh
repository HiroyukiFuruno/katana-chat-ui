#!/usr/bin/env bash
set -euo pipefail
export CARGO_NET_OFFLINE=true
rustc -vV > /artifacts/rustc-linux.txt
cargo llvm-cov --version > /artifacts/cargo-llvm-cov-version.txt
sysroot=$(rustc --print sysroot)
"$sysroot/lib/rustlib/aarch64-unknown-linux-gnu/bin/llvm-cov" --version > /artifacts/llvm-cov-version.txt
"$sysroot/lib/rustlib/aarch64-unknown-linux-gnu/bin/llvm-profdata" --version > /artifacts/llvm-profdata-version.txt
: "${KCU_COVERAGE_CANONICAL_WORKSPACE:?reviewed canonical workspace required}"
: "${KCU_COVERAGE_CANONICAL_CARGO:?reviewed canonical cargo prefix required}"
export RUSTFLAGS="--remap-path-prefix=/workspace=${KCU_COVERAGE_CANONICAL_WORKSPACE} --remap-path-prefix=/cov-cargo=${KCU_COVERAGE_CANONICAL_CARGO}"
cargo llvm-cov show-env --sh --target aarch64-unknown-linux-gnu --dep-coverage manual-host-floem > /artifacts/coverage-env.sh
source /artifacts/coverage-env.sh
case ",${__CARGO_LLVM_COV_RUSTC_WRAPPER_CRATE_NAMES:-}," in
  *,ui_document_extent_contracts,*) ;;
  *) echo "document extent omitted from coverage wrapper" >&2; exit 1 ;;
esac
export LLVM_PROFILE_FILE='/artifacts/build-profiles/build-%p-%m.profraw'
mkdir -p /artifacts/build-profiles /artifacts/native-profiles
python3 ${KCU_COVERAGE_CODE_ROOT:-/workspace}/scripts/coverage/native/build.py
