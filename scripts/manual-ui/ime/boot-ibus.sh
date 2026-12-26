#!/usr/bin/env bash
set -euo pipefail

source /workspace/scripts/manual-ui/ime/lifecycle.sh
ime_lifecycle_init
exec 2>"$ime_lifecycle_dir/boot-ibus.stderr"
ime_lifecycle_event 'stage=boot-ibus start'
finish() {
  local status=$?
  if (( status != 0 )); then set +e; fi
  if [[ -n "${mozc_pid:-}" ]]; then
    kill -KILL "$mozc_pid" 2>/dev/null || true
    local mozc_status=0
    if wait "$mozc_pid" 2>/dev/null; then
      mozc_status=0
    else
      mozc_status=$?
    fi
    ime_lifecycle_child_end mozc-engine "$mozc_pid" "$mozc_status"
  fi
  ime_lifecycle_event "stage=boot-ibus end exit=${status}"
  if (( status != 0 )); then ime_lifecycle_anomaly "stage=boot-ibus exit=${status}"; fi
  exit "$status"
}
trap finish EXIT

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
ime_lifecycle_run ibus-write-cache ibus write-cache
ime_lifecycle_run gsettings-preload gsettings set org.freedesktop.ibus.general preload-engines "['mozc-jp']"
ime_lifecycle_run gsettings-global gsettings set org.freedesktop.ibus.general use-global-engine true
ime_lifecycle_run ibus-daemon ibus-daemon --replace --daemonize --xim
deadline=$((SECONDS + 30))
while ! ibus list-engine 2>/dev/null | grep mozc-jp >/dev/null; do
  if (( SECONDS >= deadline )); then
    ime_lifecycle_anomaly 'stage=ibus-engine-list timeout'
    echo 'Mozc did not become available on the private IBus session' >&2
    exit 1
  fi
  sleep 0.1
done
/usr/lib/ibus-mozc/ibus-engine-mozc --ibus > /artifacts/mozc-engine.log 2>"$ime_lifecycle_dir/mozc-engine.stderr" &
mozc_pid=$!
ime_lifecycle_child_start mozc-engine "$mozc_pid"
ibus engine mozc-jp || true
while [[ "$(ibus engine 2>/dev/null)" != mozc-jp ]]; do
  if (( SECONDS >= deadline )); then
    ime_lifecycle_anomaly 'stage=ibus-engine-activation timeout'
    echo 'Mozc engine activation did not complete' >&2
    exit 1
  fi
  sleep 0.1
done
ibus address > /artifacts/ibus-address.txt
ibus list-engine > /artifacts/ibus-engines.txt
ime_lifecycle_run driver /usr/bin/python3 "${KCU_IME_DRIVER:-/workspace/scripts/manual-ui/ime/probe.py}"
