#!/usr/bin/env bash
set -euo pipefail
proposal="${KCU_COVERAGE_CODE_ROOT:-/workspace}/scripts/coverage/native/focus"
before_exit=2
finish() {
  entry_exit=$?
  trap - EXIT
  set +e
  python3 "$proposal/verify.py" --manifest /artifacts/focus-execution-manifest.json --sha256 "${FOCUS_EXECUTION_MANIFEST_SHA256-}" > /artifacts/seal-after.json 2> /artifacts/seal-after.stderr
  after_exit=$?
  printf '{"before_exit":%s,"entry_exit":%s,"after_exit":%s}\n' "$before_exit" "$entry_exit" "$after_exit" > /artifacts/seal-exits.json
  if [[ "$after_exit" != 0 ]]; then exit 2; fi
  exit "$entry_exit"
}
trap finish EXIT
if python3 "$proposal/verify.py" --manifest /artifacts/focus-execution-manifest.json --sha256 "${FOCUS_EXECUTION_MANIFEST_SHA256-}" > /artifacts/seal-before.json 2> /artifacts/seal-before.stderr; then
  before_exit=0
else
  before_exit=$?
  exit "$before_exit"
fi
bash "$proposal/run-display.sh"
