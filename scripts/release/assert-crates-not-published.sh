#!/usr/bin/env bash
set -euo pipefail

version="$(bash "$(dirname "$0")/verify-version.sh" "${1:-}" | awk -F= '$1 == "version_bare" { print $2 }')"
source "$(dirname "$0")/packages.sh"

for package in "${release_packages[@]}"; do
  status="$(registry_status "${package}" "${version}")"
  if [[ "${status}" != absent ]]; then
    echo "${package} ${version} is already published on crates.io." >&2
    exit 1
  fi
done

echo "crates.io target versions are unpublished"
