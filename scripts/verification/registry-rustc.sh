#!/usr/bin/env bash
set -eu
# 依存でも計測中のコード・自社ライブラリ・最終実行ファイルはコンパイラへ直送する。
case ${CARGO_PKG_NAME:-} in ''|katana-*|kcu-*|manual-host-*) exec "$@" ;; esac
case ${CARGO_MANIFEST_DIR:-} in
    "${CARGO_HOME:?}"/registry/src/index.crates.io-*/*) ;;
    *) exec "$@" ;;
esac
[[ -z ${CARGO_PRIMARY_PACKAGE:-} ]] || exec "$@"
previous='' kind='' name=''
for arg in "$@"; do
    case $arg in
        *instrument-coverage*|*profile-generate*|*incremental=*|--crate-type=*|@*) exec "$@" ;;
    esac
    case $previous in
        --crate-name) name=$arg ;;
        --crate-type)
            [[ -z $kind ]] || exec "$@"
            kind=$arg ;;
    esac
    previous=$arg
done
[[ -n $name && ( $kind == lib || $kind == rlib ) ]] || exec "$@"
exec sccache "$@"
