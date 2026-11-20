use std::collections::BTreeSet;

use katana_chat_ui::MarkdownSubset;
use serde::Deserialize;

const CASE_NAMES: [&str; 16] = [
    "styled",
    "table",
    "tasks",
    "autolink",
    "crlf-code",
    "cr-code",
    "crlf-inline",
    "crlf-html",
    "linebreaks",
    "task-marker-boundary",
    "table-pipe-boundary",
    "email-entity",
    "autolink-punctuation",
    "strike-mismatch",
    "source-copy",
    "disabled-extensions",
];

#[derive(Deserialize)]
struct Baseline {
    name: String,
    source: String,
    parsed: MarkdownSubset,
    plain_text: String,
}

#[test]
fn dependency_migration_preserves_preexisting_markdown_meaning()
-> Result<(), Box<dyn std::error::Error>> {
    let cases: Vec<Baseline> = serde_json::from_str(include_str!("migration.json"))?;
    assert_eq!(cases.len(), CASE_NAMES.len());
    let names: BTreeSet<_> = cases.iter().map(|case| case.name.clone()).collect();
    let expected: BTreeSet<_> = CASE_NAMES.into_iter().map(str::to_owned).collect();
    assert_eq!(names, expected);
    let mut changes = Vec::new();
    for case in cases {
        let parsed = MarkdownSubset::parse(&case.source);
        if parsed != case.parsed || parsed.plain_text() != case.plain_text {
            eprintln!("semantic change {}: {parsed:?}", case.name);
            changes.push(case.name);
        }
    }
    assert!(
        changes.is_empty(),
        "public Markdown meaning changed: {changes:?}"
    );
    Ok(())
}
