#!/usr/bin/env bash
set -euo pipefail
cache=/var/cache/katana-rust
[[ $(uname -sm) == 'Linux aarch64' && $(id -u) == 0 && $CARGO_NET_OFFLINE == true ]]
[[ -z ${RUSTC_WRAPPER:-} && -z ${RUSTC_WORKSPACE_WRAPPER:-} ]] || exec "$@"
[[ ! -L $cache/.lock && ! -L $cache/objects ]]
exec 9>>"$cache/.lock"
if flock -n -E 75 9; then
    true
else
    code=$?
    [[ $code == 75 ]] || exit "$code"
    echo 'KCU cache busy: direct build'
    exec "$@"
fi
# サーバーとソケットはコンテナ固有。ロック取得済みのプロセスだけが起動する。
tool=$(mktemp -d)
cp /tmp/sccache.tar.gz "$tool/tool.tar.gz"
printf '%s  %s\n' "${KCU_ARCHIVE_SHA:?}" "$tool/tool.tar.gz" | sha256sum -c -
tar -zxf "$tool/tool.tar.gz" --strip-components=1 -C "$tool" sccache-v0.22.0-aarch64-unknown-linux-musl/sccache
export PATH="$tool:$PATH" SCCACHE_SERVER_UDS="$tool/socket" SCCACHE_CONF=/dev/null
# 3ホストの画像検査は外部依存だけで約1.48 GiBを使う。
export SCCACHE_DIR="$cache/objects" SCCACHE_CACHE_SIZE=2048M SCCACHE_IDLE_TIMEOUT=0
export RUSTC_WRAPPER=/workspace/scripts/verification/registry-rustc.sh
sccache --start-server
trap 'sccache --stop-server >/dev/null' EXIT
"$@"
sccache --show-stats
du -sk "$SCCACHE_DIR"
