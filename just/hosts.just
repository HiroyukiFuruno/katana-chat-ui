docker-cache-preview:
    {{RTK_CMD}}python3 scripts/maintenance/docker-cache.py

docker-cache-remove volume:
    {{RTK_CMD}}python3 scripts/maintenance/docker-cache.py --remove {{quote(volume)}}

docker-cache-check:
    {{RTK_CMD}}python3 scripts/maintenance/test-docker-cache.py

container-tls-check:
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{REPO_ROOT}}"
    output="tmp/verification/container-tls-$(date -u +%Y%m%dT%H%M%SZ)-$$"
    mkdir -p "${output}-build"
    if docker build --platform linux/arm64 --file scripts/manual-ui/ime/Dockerfile \
        --tag kcu-ime-linux-arm64:local scripts/manual-ui/ime 2>&1 | tee "${output}-build/ime-build.log"; then
        printf '0\n' > "${output}-build/ime-build.exit"
    else
        build_exit=$?
        printf '%s\n' "$build_exit" > "${output}-build/ime-build.exit"
        exit "$build_exit"
    fi
    {{RTK_CMD}}python3 scripts/security/check-images.py --output-dir "$output" \
        kcu-screenshot-linux-arm64:local kcu-ime-linux-arm64:local

host-support-check: local-provider-launcher-check
    {{GUARDED_CARGO}} run -- {{CARGO}} clippy --manifest-path {{HOST_SUPPORT_MANIFEST}} --all-targets --locked -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity
    {{GUARDED_CARGO}} run -- {{CARGO}} test --manifest-path {{HOST_SUPPORT_MANIFEST}} --all-targets --locked

local-provider-launcher-check:
    {{RTK_CMD}}python3 scripts/manual-ui/test_local_provider.py
    {{RTK_CMD}}python3 -B -m unittest discover -s scripts/manual-ui -p test_acp_metadata.py
    {{RTK_CMD}}python3 -B -m unittest discover -s scripts/manual-ui/ime -p 'test_*.py'

host-e2e:
    {{GUARDED_CARGO}} run -- {{CARGO}} clippy --manifest-path {{E2E_HOST_MANIFEST}} --all-targets --locked -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity
    {{GUARDED_CARGO}} run -- {{CARGO}} test --manifest-path {{E2E_HOST_MANIFEST}} --all-targets --locked

harness-screenshot request=SCREENSHOT_REQUEST output=HARNESS_SCREENSHOT_OUTPUT:
    bash scripts/screenshot/run.sh --request {{request}} --output {{output}}

headless-adapter-check:
    {{GUARDED_CARGO}} run -- {{CARGO}} test -j {{JOBS}} --locked -p katana-chat-ui-egui -p katana-chat-ui-floem -p katana-chat-ui-gpui --lib

harness-screenshot-matrix-check: headless-adapter-check
    {{GUARDED_CARGO}} run -- {{CARGO}} clippy --manifest-path {{SCREENSHOT_MANIFEST}} --all-targets --locked -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity
    {{GUARDED_CARGO}} run -- {{CARGO}} test --manifest-path {{SCREENSHOT_MANIFEST}} --all-targets --locked
    status=0; for request in {{SCREENSHOT_REQUEST_DIR}}/*.json; do bash scripts/screenshot/run.sh --request "$request" --output {{quote(CARGO_TARGET_DIR)}}/harness-screenshots || status=$?; done; exit "$status"

harness-screenshot-check: harness-screenshot-matrix-check

harness-native-linux-matrix-check:
    {{RTK_CMD}}python3 -B -m scripts.verification.space
    bash scripts/screenshot/linux/run-matrix.sh
    just docker-cache-check
    just container-tls-check

harness-native-screenshot vendor="floem" output=NATIVE_HARNESS_SCREENSHOT_OUTPUT: harness-screenshot-matrix-check
    @echo "harness-native-screenshot is headless by default. Use harness-visible-native-screenshot only when visible native windows are acceptable."

harness-native-screenshot-check output=NATIVE_HARNESS_SCREENSHOT_OUTPUT: harness-screenshot-matrix-check
    bash scripts/screenshot/linux/run-matrix.sh "{{output}}"

harness-visible-native-screenshot vendor="floem" output=NATIVE_HARNESS_SCREENSHOT_OUTPUT:
    @if [[ "${KCU_ALLOW_VISIBLE_WINDOWS:-}" != "1" ]]; then echo "error: this opens visible native windows. Set KCU_ALLOW_VISIBLE_WINDOWS=1 to run it."; exit 2; fi
    bash scripts/screenshot/run.sh --native-host {{vendor}} --output {{output}}

harness-visible-native-screenshot-check output=NATIVE_HARNESS_SCREENSHOT_OUTPUT:
    @if [[ "${KCU_ALLOW_VISIBLE_WINDOWS:-}" != "1" ]]; then echo "error: this opens visible native windows. Set KCU_ALLOW_VISIBLE_WINDOWS=1 to run it."; exit 2; fi
    @if [[ "$(uname -s)" != "Darwin" ]]; then echo "native screenshot check is macOS-only; skipped"; exit 0; fi
    {{GUARDED_CARGO}} run -- {{CARGO}} clippy --manifest-path {{SCREENSHOT_MANIFEST}} --all-targets --locked -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity
    {{GUARDED_CARGO}} run -- {{CARGO}} test --manifest-path {{SCREENSHOT_MANIFEST}} --all-targets --locked
    for vendor in egui floem gpui; do bash scripts/screenshot/run.sh --native-host "$vendor" --output {{output}} || exit $?; done

harness-up vendor="floem":
    @case "{{vendor}}" in \
        egui) {{GUARDED_CARGO}} run -- {{CARGO}} run --manifest-path {{MANUAL_EGUI_MANIFEST}} --locked ;; \
        floem) {{GUARDED_CARGO}} run -- {{CARGO}} run --manifest-path {{MANUAL_FLOEM_MANIFEST}} --locked ;; \
        gpui) {{GUARDED_CARGO}} run -- {{CARGO}} run --manifest-path {{MANUAL_GPUI_MANIFEST}} --locked ;; \
        *) echo "error: unknown harness vendor '{{vendor}}'. expected: egui, floem, gpui"; exit 2 ;; \
    esac

manual-ui-egui:
    @just harness-up egui

manual-ui-floem:
    @just harness-up floem

manual-ui-gpui:
    @just harness-up gpui

# 明示選択した場合だけ検証用のClaude/Ollama設定をmanual hostへ引き渡す。
manual-ui-local-claude MODE="egui":
    {{RTK_CMD}}bash scripts/manual-ui/local-provider.sh manual-ui "{{MODE}}"

# 実provider probeへ同じ隔離Claude/Ollama設定を明示的に引き渡す。
provider-probe-local-claude:
    {{RTK_CMD}}bash scripts/manual-ui/local-provider.sh probe

manual-ui-check-egui:
    {{GUARDED_CARGO}} run -- {{CARGO}} clippy --manifest-path {{MANUAL_EGUI_MANIFEST}} --all-targets --locked -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity
    {{GUARDED_CARGO}} run -- {{CARGO}} check --manifest-path {{MANUAL_EGUI_MANIFEST}} --locked
    {{GUARDED_CARGO}} run -- {{CARGO}} test --manifest-path {{MANUAL_EGUI_MANIFEST}} --all-targets --locked

manual-ui-check-floem:
    {{GUARDED_CARGO}} run -- {{CARGO}} clippy --manifest-path {{MANUAL_FLOEM_MANIFEST}} --all-targets --locked -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity
    {{GUARDED_CARGO}} run -- {{CARGO}} check --manifest-path {{MANUAL_FLOEM_MANIFEST}} --locked
    {{GUARDED_CARGO}} run -- {{CARGO}} test --manifest-path {{MANUAL_FLOEM_MANIFEST}} --all-targets --locked

manual-ui-check-gpui:
    {{GUARDED_CARGO}} run -- {{CARGO}} clippy --manifest-path {{MANUAL_GPUI_MANIFEST}} --all-targets --locked -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity
    {{GUARDED_CARGO}} run -- {{CARGO}} check --manifest-path {{MANUAL_GPUI_MANIFEST}} --locked
    {{GUARDED_CARGO}} run -- {{CARGO}} test --manifest-path {{MANUAL_GPUI_MANIFEST}} --all-targets --locked

manual-ui: harness-up

manual-ui-check: manual-ui-check-egui manual-ui-check-floem manual-ui-check-gpui

# 開発者がKUC共通UIを実際に操作して確認する、provider-freeのStorybook。
storybook:
    {{RTK_CMD}}{{GUARDED_CARGO}} run -- {{CARGO}} run --release --locked -p kcu-storybook

# Linux/Xvfb上でStorybookの実windowを描画して終了する。
storybook-window-smoke:
    {{RTK_CMD}}bash scripts/screenshot/linux/run-matrix.sh --storybook-smoke

storybook-entrypoint-check:
    {{RTK_CMD}}bash scripts/storybook/check-entrypoint.sh

storybook-check: storybook-entrypoint-check
    {{RTK_CMD}}{{GUARDED_CARGO}} run -- {{CARGO}} test -p kcu-storybook --locked
