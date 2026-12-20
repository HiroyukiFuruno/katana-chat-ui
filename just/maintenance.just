init:
    @echo "Installing cargo-llvm-cov..."
    @{{RTK_CMD}}{{CARGO}} install cargo-llvm-cov --version 0.9.4 --locked
    @echo "Installing cargo-sweep..."
    @{{RTK_CMD}}{{CARGO}} install cargo-sweep
    @echo "Installing lefthook..."
    @command -v brew >/dev/null 2>&1 && brew install lefthook || echo "lefthook を手動でインストールしてください: https://github.com/evilmartians/lefthook"
    lefthook install

sweep:
    @{{RTK_CMD}}{{GUARDED_CARGO}} cleanup -- {{CARGO}} sweep --time 7

clean:
    {{RTK_CMD}}{{GUARDED_CARGO}} cleanup -- {{CARGO}} clean

update-safe:
    {{RTK_CMD}}{{CARGO}} update
    {{RTK_CMD}}{{CARGO}} update --manifest-path {{HOST_SUPPORT_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} update --manifest-path {{E2E_HOST_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} update --manifest-path {{MANUAL_EGUI_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} update --manifest-path {{MANUAL_FLOEM_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} update --manifest-path {{MANUAL_GPUI_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} update --manifest-path {{SCREENSHOT_MANIFEST}}

update:
    @{{CARGO}} upgrade --help >/dev/null 2>&1 || { echo "error: just update には cargo-edit の cargo-upgrade が必要です。"; echo "install: cargo install cargo-edit"; exit 1; }
    {{RTK_CMD}}{{CARGO}} upgrade -i
    {{RTK_CMD}}{{CARGO}} update
    {{RTK_CMD}}{{CARGO}} upgrade -i --manifest-path {{HOST_SUPPORT_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} update --manifest-path {{HOST_SUPPORT_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} upgrade -i --manifest-path {{E2E_HOST_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} update --manifest-path {{E2E_HOST_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} upgrade -i --manifest-path {{MANUAL_EGUI_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} update --manifest-path {{MANUAL_EGUI_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} upgrade -i --manifest-path {{MANUAL_FLOEM_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} update --manifest-path {{MANUAL_FLOEM_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} upgrade -i --manifest-path {{MANUAL_GPUI_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} update --manifest-path {{MANUAL_GPUI_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} upgrade -i --manifest-path {{SCREENSHOT_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} update --manifest-path {{SCREENSHOT_MANIFEST}}

outdated:
    {{RTK_CMD}}{{CARGO}} outdated --workspace
    {{RTK_CMD}}{{CARGO}} outdated --manifest-path {{HOST_SUPPORT_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} outdated --manifest-path {{E2E_HOST_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} outdated --manifest-path {{MANUAL_EGUI_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} outdated --manifest-path {{MANUAL_FLOEM_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} outdated --manifest-path {{MANUAL_GPUI_MANIFEST}}
    {{RTK_CMD}}{{CARGO}} outdated --manifest-path {{SCREENSHOT_MANIFEST}}
