#!/usr/bin/env bash
set -euo pipefail

root_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd -P)"
target_input="${CARGO_TARGET_DIR:-target}"
if [[ "$target_input" == /* ]]; then
  target_dir="$target_input"
else
  target_dir="${root_dir}/${target_input}"
fi
if [[ ${1:-} != "--target-lease-held" ]]; then
  exec python3 "${root_dir}/scripts/maintenance/init-cargo-target.py" \
    --root "$root_dir" --target-dir "$target_dir" \
    -- bash "${BASH_SOURCE[0]}" --target-lease-held "$@"
fi
shift
mode="matrix"
if [[ ${1:-} == "--storybook-smoke" ]]; then
  mode="storybook-smoke"
  shift
fi
if [[ $# -gt 1 || ( $# -eq 1 && $1 == -* ) ]]; then
  echo "usage: run-matrix.sh [--storybook-smoke] [output-dir]" >&2
  exit 2
fi
default_output_dir="${target_dir}/native-harness-screenshots"
if [[ "$mode" == "storybook-smoke" ]]; then
  default_output_dir="${target_dir}/storybook-window-smoke"
fi
output_dir="${1:-$default_output_dir}"
if [[ "$mode" == "matrix" ]]; then
  python3 -B -m unittest discover -s "${root_dir}/scripts/screenshot/linux" -p 'test_*.py'
fi
if [[ $# -eq 0 && -d "$output_dir" ]]; then
  # WHY: 借用targetを再利用しても前回の実行記録を上書きせず、今回の検査だけを保存する。
  [[ ! -L "$output_dir" ]] || { echo "refusing symlink output" >&2; exit 1; }
  output_dir="$(mktemp -d "$output_dir/run.XXXXXXXX")"
else
  mkdir -p "$output_dir"
fi
output_dir="$(cd "$output_dir" && pwd)"

exec python3 -B "${root_dir}/scripts/verification/matrix_run.py" \
  --mode "$mode" --output "$output_dir"
