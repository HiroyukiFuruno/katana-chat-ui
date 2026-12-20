#!/usr/bin/env bash
set -euo pipefail
limited() { timeout --kill-after=1s 30s "$@"; }
phase_limited() {
  remaining=$((deadline - SECONDS))
  if (( remaining <= 0 )); then return 124; fi
  timeout --kill-after=1s "${remaining}s" "$@"
}

# ユーザーの入力ソースと分離した、container内だけの日本語IMEを起動する。
mkdir -p "$HOME/.config/mozc"
cat > "$HOME/.config/mozc/ibus_config.textproto" <<'CONFIG'
engines {
  name: "mozc-jp"
  longname: "Mozc"
  layout: "us"
  rank: 80
}
active_on_launch: True
CONFIG
cp "$HOME/.config/mozc/ibus_config.textproto" /artifacts/ibus_config.textproto
limited ibus write-cache
limited gsettings set org.freedesktop.ibus.general preload-engines "['mozc-jp']"
limited gsettings set org.freedesktop.ibus.general use-global-engine true
limited ibus-daemon --replace --daemonize --xim
deadline=$((SECONDS + 30))
while ! phase_limited ibus list-engine 2>/dev/null | grep mozc-jp >/dev/null; do
  if (( SECONDS >= deadline )); then
    echo 'Mozc did not become available on the private IBus session' >&2
    exit 1
  fi
  sleep 0.1
done
/usr/lib/ibus-mozc/ibus-engine-mozc --ibus > /artifacts/mozc-engine.log 2>&1 &
phase_limited ibus engine mozc-jp || true
while [[ "$(phase_limited ibus engine 2>/dev/null)" != mozc-jp ]]; do
  if (( SECONDS >= deadline )); then
    echo 'Mozc engine activation did not complete' >&2
    exit 1
  fi
  sleep 0.1
done
limited ibus address > /artifacts/ibus-address.txt
limited ibus list-engine > /artifacts/ibus-engines.txt
: "${KCU_IME_DRIVER:?exact focus driver required}"
[[ "$KCU_IME_DRIVER" == "${KCU_COVERAGE_CODE_ROOT:-/workspace}/scripts/coverage/native/focus/driver.py" ]]
exec /usr/bin/python3 "$KCU_IME_DRIVER"
