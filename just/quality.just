check: recheck-admission-quality recheck-admission check-macos check-native-linux-aarch64 coverage

recheck-admission-settings:
    @test {{quote(COVERAGE_MIN_LINES)}} = "100" || { echo "coverage requires 100%; threshold overrides are refused" >&2; exit 1; }

recheck-admission-target-init: recheck-admission-settings
    {{RTK_CMD}}python3 -B scripts/maintenance/init-cargo-target.py --root {{quote(REPO_ROOT)}} --target-dir {{quote(CARGO_TARGET_DIR)}}

# macOS/local の正式工程前に、native preflightより軽いworkspace品質gateを先行する。
recheck-admission-quality: recheck-admission-target-init fmt-check lint unit-test ast-lint build-cache-guard-check repository-maintenance-check

recheck-admission: recheck-admission-target-init
    if [[ "${GITHUB_ACTIONS:-}" == true && "${GITHUB_JOB:-}" == *-native-linux-aarch64 ]]; then python3 -B tmp/recheck-code/scripts/maintenance/recheck_admission.py --source {{quote(REPO_ROOT)}}; else {{RTK_CMD}}python3 -B scripts/maintenance/recheck_admission.py --source {{quote(REPO_ROOT)}}; fi

# macOSで採取した画像基準を含む検査を同じOSへまとめる。
check-macos: recheck-admission-quality recheck-admission fmt-check lint unit-test ast-lint build-cache-guard-check repository-maintenance-check host-support-check manual-ui-check storybook-check host-e2e harness-screenshot-check release-source-check

release-source-check:
    {{RTK_CMD}}bash scripts/release/test-verify-release-source.sh
    {{RTK_CMD}}python3 scripts/release/test-release-source-fixture-routing.py

# native画像基準はLinux/aarch64コンテナで検証する。
check-native-linux-aarch64: recheck-admission harness-native-linux-matrix-check

fmt-check:
    cargo fmt --all -- --check
    cargo fmt --manifest-path {{HOST_SUPPORT_MANIFEST}} --all -- --check
    cargo fmt --manifest-path {{E2E_HOST_MANIFEST}} --all -- --check
    cargo fmt --manifest-path {{MANUAL_EGUI_MANIFEST}} --all -- --check
    cargo fmt --manifest-path {{MANUAL_FLOEM_MANIFEST}} --all -- --check
    cargo fmt --manifest-path {{MANUAL_GPUI_MANIFEST}} --all -- --check
    cargo fmt --manifest-path {{SCREENSHOT_MANIFEST}} --all -- --check

fmt:
    cargo fmt --all
    cargo fmt --manifest-path {{HOST_SUPPORT_MANIFEST}} --all
    cargo fmt --manifest-path {{E2E_HOST_MANIFEST}} --all
    cargo fmt --manifest-path {{MANUAL_EGUI_MANIFEST}} --all
    cargo fmt --manifest-path {{MANUAL_FLOEM_MANIFEST}} --all
    cargo fmt --manifest-path {{MANUAL_GPUI_MANIFEST}} --all
    cargo fmt --manifest-path {{SCREENSHOT_MANIFEST}} --all

source-length-check:
    {{RTK_CMD}}python3 -B scripts/maintenance/source_length.py --changed

source-length-inventory:
    {{RTK_CMD}}python3 -B scripts/maintenance/source_length.py

lint: source-length-check
    {{GUARDED_CARGO}} run -- {{CARGO}} clippy -j {{JOBS}} --workspace --all-targets --all-features -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity

lint-fix:
    {{RTK_CMD}}{{CARGO}} clippy -j {{JOBS}} --workspace --all-targets --all-features --fix --allow-dirty --allow-staged -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::todo -D clippy::unimplemented -D clippy::dbg_macro -D clippy::panic -D clippy::wildcard_imports -D clippy::too_many_lines -D clippy::cognitive_complexity

ast-lint:
    @echo "Running AST-based custom lint checks..."
    {{GUARDED_CARGO}} run -- {{CARGO}} test -j {{JOBS}} -p kcu-linter --test ast_linter -- --nocapture

build-cache-guard-check:
    {{RTK_CMD}}python3 scripts/maintenance/test-cargo-guard.py

repository-maintenance-check:
    {{RTK_CMD}}python3 -B -m unittest scripts.release.test_registry_status
    {{RTK_CMD}}python3 -B -m unittest scripts.hooks.test_docs_scope scripts.hooks.test_mac_receipt
    {{RTK_CMD}}env PYTHONPATH=scripts/coverage:scripts/coverage/matrix python3 -B -m unittest test_ci_predecessors test_producer_attempt test_common_consume.OuterRunTests test_common_consume.ResultConsumerTests test_empty_raw test_empty_raw_mapped test_matrix test_measurement_v2 test_capture
    {{RTK_CMD}}python3 -B scripts/test_cargo_lifetime.py
    {{RTK_CMD}}python3 -B scripts/test_dev_cargo.py
    {{RTK_CMD}}python3 -B -m unittest discover -s scripts/verification -t . -p 'test_*.py'
    {{RTK_CMD}}python3 -B -m unittest discover -s scripts/screenshot/linux -p 'test_*.py'
    {{RTK_CMD}}env PYTHONPATH=scripts/coverage:scripts/coverage/matrix python3 -B -m unittest test_native_execution test_native_snapshot test_io_audit
    {{RTK_CMD}}python3 -B -m unittest scripts.maintenance.test_source_length scripts.coverage.test_snapshot_deletions
    {{RTK_CMD}}env PYTHONPATH=scripts/coverage:scripts/coverage/matrix python3 -B -m unittest scripts.hooks.test_issue_gate scripts.release.test_release_cleanup scripts.coverage.test_recheck_admission scripts.coverage.test_native_stage_code_root scripts.coverage.test_focus_manifest_producer scripts.coverage.test_transport_fetch
    {{RTK_CMD}}python3 -B -m unittest discover -s scripts/security -p 'test_*.py'

unit-test:
    {{GUARDED_CARGO}} run -- {{CARGO}} test --workspace --all-targets --all-features --locked

# 全入口で同じ公式100/0集約。CIはGit checkout Tのverifierのみ実行する。
coverage: recheck-admission-quality recheck-admission
    #!/usr/bin/env bash
    set -euo pipefail
    test "{{COVERAGE_MIN_LINES}}" = "100" || { echo "coverage requires 100%; threshold overrides are refused" >&2; exit 1; }
    python3 -B -m scripts.verification.space
    if [[ "${GITHUB_ACTIONS:-}" == "true" ]]; then
        case "${GITHUB_JOB:-}" in
            release-verify-macos) mode=release ;;
            release-preflight-macos) mode=preflight ;;
            *) echo 'unknown CI coverage consumer' >&2; exit 1 ;;
        esac
        python3 -B "$GITHUB_WORKSPACE/tmp/.coverage-code/scripts/coverage/common_chain.py" consume --source "$GITHUB_WORKSPACE/tmp/.coverage-source" --mode "$mode"
    else
        arguments=()
        if [[ "${KCU_COVERAGE_REQUIRE_CLEAN_HEAD:-}" == "1" ]]; then arguments+=(--require-clean-head); fi
        {{RTK_CMD}}python3 -B scripts/coverage/common_chain.py local --source "{{REPO_ROOT}}" "${arguments[@]}"
    fi

coverage-prepush:
    KCU_COVERAGE_REQUIRE_CLEAN_HEAD=1 just coverage


ci-lint: fmt-check lint

ci-tests: local-provider-launcher-check unit-test repository-maintenance-check

ci-ui: manual-ui-check storybook-check host-e2e harness-screenshot-check
