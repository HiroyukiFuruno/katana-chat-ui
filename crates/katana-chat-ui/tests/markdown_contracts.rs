#[path = "markdown_contracts/migration.rs"]
mod migration;

use katana_chat_ui::markdown::ListBlock;
use katana_chat_ui::{
    CodeBlock, InlineSegment, ListItem, ListKind, MarkdownBlock, MarkdownSubset, TableBlock,
    TextBlock,
};

#[test]
fn rich_markdown_plain_text_preserves_lists_tables_quotes_code_and_breaks() {
    let document = MarkdownSubset::parse(
        "# Heading\n\n> quoted\n\n3. first\n4. second\n\n- [x] done\n- [ ] pending\n\n| left | right |\n| --- | --- |\n| a | b |\n\n```\nplain code\n```\n\n<span>raw</span>  \nnext\nline\n\n<div>block</div>\n\n---\n",
    );
    let text = document.plain_text();
    for expected in [
        "Heading",
        "quoted",
        "first",
        "second",
        "done",
        "pending",
        "left | right",
        "a | b",
        "plain code",
        "<span>",
        "next",
        "line",
        "<div>block</div>",
    ] {
        assert!(text.contains(expected), "missing {expected:?}: {text:?}");
    }
    assert!(document.blocks.iter().any(|block| matches!(block, MarkdownBlock::List(list) if list.kind == ListKind::Ordered { start: 3 })));
}

#[test]
fn image_plain_text_uses_destination_only_when_alt_is_empty() {
    let text = TextBlock {
        segments: vec![
            InlineSegment::Image {
                alt: String::new(),
                destination: "empty.png".into(),
            },
            InlineSegment::Image {
                alt: "description".into(),
                destination: "hidden.png".into(),
            },
            InlineSegment::Emphasis("emphasis".into()),
            InlineSegment::Strong("strong".into()),
            InlineSegment::Strikethrough("removed".into()),
            InlineSegment::InlineCode("code".into()),
            InlineSegment::Link {
                text: "link".into(),
                destination: "https://example.com".into(),
            },
        ],
    };
    assert_eq!(
        text.plain_text(),
        "empty.pngdescriptionemphasisstrongremovedcodelink"
    );
}

#[test]
fn headerless_and_empty_markdown_collections_have_stable_plain_text() {
    let document = MarkdownSubset {
        blocks: vec![
            MarkdownBlock::List(ListBlock {
                kind: ListKind::Unordered,
                items: vec![ListItem {
                    checked: None,
                    content: TextBlock::from_text("item"),
                }],
            }),
            MarkdownBlock::Table(TableBlock {
                headers: vec![],
                rows: vec![vec![TextBlock::from_text("cell")]],
            }),
        ],
    };
    assert_eq!(document.plain_text(), "item\n\ncell\n");
    assert_eq!(MarkdownSubset { blocks: vec![] }.plain_text(), "");
}

#[test]
fn soft_and_hard_breaks_keep_one_newline_between_the_same_text_segments() {
    for source in ["alpha\nbeta", "alpha  \nbeta", "alpha\\\nbeta"] {
        let parsed = MarkdownSubset::parse(source);
        assert_eq!(parsed.plain_text(), "alpha\nbeta\n");
        assert!(
            matches!(parsed.blocks.as_slice(), [MarkdownBlock::Paragraph(block)]
            if block.plain_text() == "alpha\nbeta" && block.segments == [
                InlineSegment::Text("alpha".into()),
                InlineSegment::Text("\n".into()),
                InlineSegment::Text("beta".into()),
            ])
        );
    }
    let unbroken = MarkdownSubset::parse("alpha beta");
    assert_eq!(unbroken.plain_text(), "alpha beta\n");
    assert!(
        matches!(unbroken.blocks.as_slice(), [MarkdownBlock::Paragraph(block)]
        if block.segments == [InlineSegment::Text("alpha beta".into())])
    );
}

#[test]
fn parsed_code_fences_keep_the_first_language_token_and_exact_code() {
    let parsed = MarkdownSubset::parse("```rust extra\nlet raw = 1;\n```\n\n```\nplain raw\n```");
    assert_eq!(
        parsed.blocks,
        [
            MarkdownBlock::CodeBlock(CodeBlock {
                language: Some("rust".into()),
                code: "let raw = 1;\n".into(),
            }),
            MarkdownBlock::CodeBlock(CodeBlock {
                language: None,
                code: "plain raw\n".into(),
            }),
        ]
    );
    assert_eq!(parsed.plain_text(), "let raw = 1;\n\nplain raw\n\n");
}

#[test]
fn parsed_mixed_inline_keeps_segment_types_destinations_html_and_line_breaks() {
    let parsed = MarkdownSubset::parse(
        "_em_ **strong** ~~gone~~ `x` [link](https://example.com) ![alt](image.png) ![](empty.png) <span>html</span>\nnext  \nlast",
    );
    let segments = styled_segments()
        .into_iter()
        .chain(resource_segments())
        .chain(
            [" ", "<span>", "html", "</span>", "\n", "next", "\n", "last"]
                .map(|text| InlineSegment::Text(text.into())),
        )
        .collect();
    assert_eq!(
        parsed.blocks,
        [MarkdownBlock::Paragraph(TextBlock { segments })]
    );
    assert_eq!(
        parsed.plain_text(),
        "em strong gone x link alt empty.png <span>html</span>\nnext\nlast\n"
    );
}

fn styled_segments() -> [InlineSegment; 7] {
    [
        InlineSegment::Emphasis("em".into()),
        InlineSegment::Text(" ".into()),
        InlineSegment::Strong("strong".into()),
        InlineSegment::Text(" ".into()),
        InlineSegment::Strikethrough("gone".into()),
        InlineSegment::Text(" ".into()),
        InlineSegment::InlineCode("x".into()),
    ]
}

fn resource_segments() -> [InlineSegment; 6] {
    [
        InlineSegment::Text(" ".into()),
        InlineSegment::Link {
            text: "link".into(),
            destination: "https://example.com".into(),
        },
        InlineSegment::Text(" ".into()),
        InlineSegment::Image {
            alt: "alt".into(),
            destination: "image.png".into(),
        },
        InlineSegment::Text(" ".into()),
        InlineSegment::Image {
            alt: String::new(),
            destination: "empty.png".into(),
        },
    ]
}
