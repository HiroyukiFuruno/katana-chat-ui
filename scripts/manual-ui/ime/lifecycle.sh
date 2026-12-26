#!/usr/bin/env bash

ime_lifecycle_init() {
  ime_lifecycle_dir=${IME_LIFECYCLE_DIR:-/artifacts/ime-lifecycle}
  mkdir -p "$ime_lifecycle_dir"
  touch "$ime_lifecycle_dir/events.log" "$ime_lifecycle_dir/first-anomaly.log"
}

ime_lifecycle_event() {
  printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" >> "$ime_lifecycle_dir/events.log"
}

ime_lifecycle_anomaly() {
  if [[ ! -s "$ime_lifecycle_dir/first-anomaly.log" ]]; then
    printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" > "$ime_lifecycle_dir/first-anomaly.log"
  fi
}

ime_lifecycle_run() {
  local label=$1
  shift
  local stderr_file="$ime_lifecycle_dir/${label}.stderr"
  ime_lifecycle_event "stage=${label} start"
  if "$@" 2>"$stderr_file"; then
    ime_lifecycle_event "stage=${label} end exit=0"
    return 0
  else
    local status=$?
  fi
  ime_lifecycle_event "stage=${label} end exit=${status}"
  ime_lifecycle_anomaly "stage=${label} exit=${status}"
  return "$status"
}

ime_lifecycle_child_start() {
  ime_lifecycle_event "child=$1 pid=$2 start"
}

ime_lifecycle_child_end() {
  ime_lifecycle_event "child=$1 pid=$2 end exit=$3"
}
