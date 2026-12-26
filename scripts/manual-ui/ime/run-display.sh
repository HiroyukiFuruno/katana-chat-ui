#!/usr/bin/env bash
set -euo pipefail

source /workspace/scripts/manual-ui/ime/lifecycle.sh
ime_lifecycle_init
exec 2>"$ime_lifecycle_dir/run-display.stderr"
ime_lifecycle_event 'stage=run-display start'

xvfb_pid=""
wm_pid=""
cleanup() {
  # 専用container内の自分のdisplayだけを終了し、IMEの孤児processで待ち続けない。
  for pid in "$wm_pid" "$xvfb_pid"; do
    if [[ -n "$pid" ]]; then
      kill -KILL "$pid" 2>/dev/null || true
      local child_status=0
      if wait "$pid" 2>/dev/null; then
        child_status=0
      else
        child_status=$?
      fi
      local child_label=xvfb
      if [[ "$pid" == "$wm_pid" ]]; then child_label=openbox; fi
      ime_lifecycle_child_end "$child_label" "$pid" "$child_status"
    fi
  done
}
finish() {
  local status=$?
  if (( status != 0 )); then set +e; fi
  cleanup
  ime_lifecycle_event "stage=run-display end exit=${status}"
  if (( status != 0 )); then ime_lifecycle_anomaly "stage=run-display exit=${status}"; fi
  exit "$status"
}
trap finish EXIT
runtime_dir=$(mktemp -d)
export XDG_RUNTIME_DIR="$runtime_dir"
export KCU_X11_HEADLESS=1
export LIBGL_ALWAYS_SOFTWARE=1
unset WAYLAND_DISPLAY
if [[ "$(locale charmap)" != UTF-8 ]]; then
  echo 'The real Japanese IME probe requires a UTF-8 locale for both daemon and clients' >&2
  exit 2
fi
locale > /artifacts/locale.txt
ime_lifecycle_event 'stage=xvfb-ready start'
Xvfb -displayfd 3 -screen 0 4096x4096x24 -nolisten tcp 3>"$runtime_dir/display" 2>"$ime_lifecycle_dir/xvfb.stderr" &
xvfb_pid=$!
ime_lifecycle_child_start xvfb "$xvfb_pid"
deadline=$((SECONDS + 30))
while :; do
  if ! kill -0 "$xvfb_pid" 2>/dev/null; then ime_lifecycle_anomaly 'child=xvfb disappeared'; exit 1; fi
  if [[ -s "$runtime_dir/display" ]] && read -r number < "$runtime_dir/display"; then
    export DISPLAY=":$number"
    if xdpyinfo >/dev/null 2>&1; then break; fi
  fi
  if (( SECONDS >= deadline )); then ime_lifecycle_anomaly 'stage=xvfb-ready timeout'; exit 1; fi
  sleep 0.1
done
ime_lifecycle_event 'stage=xvfb-ready end exit=0'
ime_lifecycle_event 'stage=openbox-ready start'
openbox --sm-disable > "$ime_lifecycle_dir/openbox.log" 2>&1 &
wm_pid=$!
ime_lifecycle_child_start openbox "$wm_pid"
while ! xprop -root _NET_SUPPORTING_WM_CHECK | grep 'window id' >/dev/null; do
  if ! kill -0 "$wm_pid" 2>/dev/null; then ime_lifecycle_anomaly 'child=openbox disappeared'; exit 1; fi
  if (( SECONDS >= deadline )); then ime_lifecycle_anomaly 'stage=openbox-ready timeout'; exit 1; fi
  sleep 0.1
done
ime_lifecycle_event 'stage=openbox-ready end exit=0'
ime_lifecycle_run dbus-session dbus-run-session -- bash /workspace/scripts/manual-ui/ime/boot-ibus.sh
