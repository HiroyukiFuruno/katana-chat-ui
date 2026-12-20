use super::{AstLintRunner, Violation, ast};
use std::path::Path;
use syn::spanned::Spanned;

fn reject_every_file(file: &Path, _: &syn::File) -> Vec<Violation> {
    vec![Violation::new(file, 2, 3, "fixture violation")]
}

#[test]
fn missing_and_invalid_files_report_the_original_path() -> Result<(), Box<dyn std::error::Error>> {
    let directory = tempfile::tempdir()?;
    let missing = directory.path().join("missing.rs");
    let failure = AstLintRunner::parse_file(&missing).err();
    assert_eq!(failure.as_ref().map(|it| &it.file), Some(&missing));
    assert_eq!(
        failure.as_ref().map(|it| (it.line, it.column)),
        Some((1, 1))
    );
    assert!(failure.is_some_and(|it| it.message.contains("Rust ファイルを読めません")));

    let invalid = directory.path().join("invalid.rs");
    std::fs::write(&invalid, "fn {\n")?;
    let failures = AstLintRunner::lint_file(&invalid, reject_every_file);
    assert_eq!(failures.len(), 1);
    assert_eq!(failures[0].file, invalid);
    assert!(failures[0].message.contains("Rust 構文を解析できません"));
    Ok(())
}

#[test]
fn collecting_files_filters_extensions_and_orders_results() -> Result<(), Box<dyn std::error::Error>>
{
    let directory = tempfile::tempdir()?;
    std::fs::write(directory.path().join("z.rs"), "fn z() {}")?;
    std::fs::write(directory.path().join("a.rs"), "fn a() {}")?;
    std::fs::write(directory.path().join("notes.txt"), "not rust")?;
    let files = AstLintRunner::collect_rust_files(directory.path());
    assert_eq!(
        files,
        vec![directory.path().join("a.rs"), directory.path().join("z.rs")]
    );
    let failures =
        AstLintRunner::collect_violations(&[directory.path().to_owned()], reject_every_file);
    assert_eq!(failures.len(), 2);
    assert_eq!(failures[0].file, files[0]);
    assert_eq!(failures[1].file, files[1]);
    Ok(())
}

#[test]
fn report_preserves_every_location_and_repair_hint() {
    let failures = [
        Violation::new("a.rs", 2, 3, "first"),
        Violation::new("b.rs", 5, 7, "second"),
    ];
    let report = AstLintRunner::format_report("contract", "repair", &failures);
    assert!(report.contains("[AST Lint Error] contract"));
    assert!(report.contains("a.rs:2:3 - first"));
    assert!(report.contains("b.rs:5:7 - second"));
    assert!(report.contains("修正方針: repair"));
    assert!(
        std::panic::catch_unwind(|| AstLintRunner::panic_on_violations(
            "contract", "repair", &failures
        ))
        .is_err()
    );
}

#[test]
fn incomplete_workspace_cannot_pass_with_no_lint_targets() -> std::io::Result<()> {
    let directory = tempfile::tempdir()?;
    let root = directory.path();
    let manifest = root.join("crates/kcu-linter");
    assert!(AstLintRunner::root_for_linter(&manifest).is_err());
    std::fs::write(root.join("Cargo.toml"), "[workspace]")?;
    assert!(AstLintRunner::root_for_linter(&manifest).is_err());
    for dir in AstLintRunner::target_src_dirs(root) {
        std::fs::create_dir_all(dir)?;
    }
    assert_eq!(
        AstLintRunner::root_for_linter(&manifest),
        Ok(root.to_owned())
    );
    Ok(())
}

#[test]
fn workspace_layout_and_empty_report_are_accepted() -> Result<(), String> {
    let root = AstLintRunner::workspace_root()?;
    assert!(root.join("Cargo.toml").is_file());
    assert!(
        AstLintRunner::target_src_dirs(&root)
            .iter()
            .all(|path| path.is_dir())
    );
    AstLintRunner::panic_on_violations("contract", "repair", &[]);
    Ok(())
}

#[test]
fn attribute_file_and_span_matchers_distinguish_test_boundaries()
-> Result<(), Box<dyn std::error::Error>> {
    for (source, expected) in [
        ("#[test] fn sample() {}", true),
        ("#[cfg(test)] fn sample() {}", true),
        ("#[cfg(any(test, unix))] fn sample() {}", false),
        ("#[cfg(feature = \"test\")] fn sample() {}", false),
        ("#[inline] fn sample() {}", false),
    ] {
        let item: syn::ItemFn = syn::parse_str(source)?;
        assert_eq!(ast::AttributeMatcher::has_cfg_test(&item.attrs), expected);
    }
    assert!(ast::TestFileMatcher::is_test_file(Path::new(
        r"crate\tests\flow.rs"
    )));
    assert!(ast::TestFileMatcher::is_test_file(Path::new(
        "crate/unit_tests.rs"
    )));
    assert!(!ast::TestFileMatcher::is_test_file(Path::new(
        "crate/src/main.rs"
    )));
    let item: syn::ItemFn = syn::parse_str("fn sample() {\n let value = 3;\n}")?;
    assert_eq!(ast::SpanLocator::line_span(item.span()), (1, 3));
    assert_eq!(ast::SpanLocator::locate(item.sig.ident.span()), (1, 4));
    Ok(())
}

#[test]
fn numeric_and_method_matchers_reject_nearby_values_and_find_nested_calls()
-> Result<(), Box<dyn std::error::Error>> {
    for value in [0.0, 1.0, 2.0, 100.0, -1.0] {
        assert!(ast::NumericLiteralMatcher::is_allowed(value));
    }
    assert!(!ast::NumericLiteralMatcher::is_allowed(3.0));
    assert!(!ast::NumericLiteralMatcher::is_allowed(f64::NAN));
    let expr: syn::Expr = syn::parse_str("outer(inner.send()).finish()")?;
    assert!(ast::MethodCallFinder::contains(&expr, "send"));
    assert!(ast::MethodCallFinder::contains(&expr, "finish"));
    assert!(!ast::MethodCallFinder::contains(&expr, "missing"));
    Ok(())
}
