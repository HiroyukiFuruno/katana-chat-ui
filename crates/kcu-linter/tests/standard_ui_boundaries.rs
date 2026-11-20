use kcu_linter::rules::StandardUiContractRule;
use std::path::Path;

const CONTRACT_CASES: &[(&str, &str, usize)] = &[
    (
        "crates/katana-chat-ui-floem/src/widget.rs",
        "fn settings_icon() { let _ = \"debug\"; }",
        2,
    ),
    (
        "tools/manual-host-egui/src/main.rs",
        "fn standard_ui_complete() { let _ = \"標準UI 完了\"; let _ = \"Floem host 応答\"; }",
        3,
    ),
    (
        "tools/manual-host-egui/src/main.rs",
        "fn render() { target.override_icon(SvgIcon::new(\"send\")); target.width(DEBUG_POPUP_WIDTH); }",
        2,
    ),
    (
        "crates/katana-chat-ui-floem/src/widget.rs",
        "fn render() { target.override_icon(SvgIcon::new(\"send\")); target.width(DEBUG_POPUP_WIDTH); }",
        0,
    ),
    (
        "tools/manual-host-egui/src/main.rs",
        "fn render() { target.override_icon(SvgIcon::new(\"stop\")); target.width(42); }",
        0,
    ),
    ("crate/tests/contracts.rs", "struct ChatUiSurface;", 0),
];

#[test]
fn rejects_native_widget_debug_and_manual_completion_claims() -> Result<(), syn::Error> {
    for &(path, source, expected) in CONTRACT_CASES {
        let syntax = syn::parse_file(source)?;
        let failures = StandardUiContractRule::lint(Path::new(path), &syntax);
        assert_eq!(failures.len(), expected, "{path}: {failures:?}");
        assert!(
            failures
                .iter()
                .all(|it| it.file == Path::new(path) && it.line > 0 && it.column > 0)
        );
    }
    Ok(())
}
