# macOS側の品質検査後に公開パッケージを検証する。
release-verify-macos:
    {{RTK_CMD}}python3 -B -m scripts.verification.run --kind release-verify-macos --version {{quote(VERSION)}}

[private]
_release-verify-macos: check-macos coverage
    {{RTK_CMD}}python3 -B -m scripts.verification.space
    bash scripts/release/verify-version.sh "{{VERSION}}"
    bash scripts/release/verify-internal-dependencies.sh "{{VERSION}}"
    {{GUARDED_CARGO}} run -- {{CARGO}} package -p katana-acp-client --locked --allow-dirty
    {{GUARDED_CARGO}} run -- {{CARGO}} package -p katana-chat-ui --locked --allow-dirty --list >/dev/null
    {{GUARDED_CARGO}} run -- {{CARGO}} package -p katana-chat-ui-egui --locked --allow-dirty --list >/dev/null
    {{GUARDED_CARGO}} run -- {{CARGO}} package -p katana-chat-ui-floem --locked --allow-dirty --list >/dev/null
    {{GUARDED_CARGO}} run -- {{CARGO}} package -p katana-chat-ui-gpui --locked --allow-dirty --list >/dev/null
    {{GUARDED_CARGO}} run -- {{CARGO}} publish -p katana-acp-client --dry-run --locked --allow-dirty

# native画像検査をCIの専用runnerから呼び出せるようにする。
release-verify-native-linux-aarch64:
    {{RTK_CMD}}python3 -B -m scripts.verification.run --kind release-verify-native-linux-aarch64 --version {{quote(VERSION)}}

[private]
_release-verify-native-linux-aarch64: check-native-linux-aarch64

# ローカル入口でもCIの両OSの検査を必須にする。
release-verify:
    {{RTK_CMD}}python3 -B -m scripts.verification.run --kind release-verify --version {{quote(VERSION)}}

[private]
_release-verify: _release-verify-macos _release-verify-native-linux-aarch64

# Verify release branch readiness before merging
release-check:
    {{RTK_CMD}}python3 -B -m scripts.verification.run --kind release-check --version {{quote(VERSION)}}

[private]
_release-check: _release-verify
    bash scripts/release/assert-crates-not-published.sh "{{VERSION}}"

# 公開済み版の再利用をマージ前のmacOS側ジョブで拒否する。
release-check-macos:
    {{RTK_CMD}}python3 -B -m scripts.verification.run --kind release-check-macos --version {{quote(VERSION)}}

[private]
_release-check-macos: _release-verify-macos
    bash scripts/release/assert-crates-not-published.sh "{{VERSION}}"

test: check
