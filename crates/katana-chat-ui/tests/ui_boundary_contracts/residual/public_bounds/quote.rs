use super::TestResult;
use katana_chat_ui::{ChatSession, ChatUiSurface, MarkdownBlock};

#[test]
fn public_quote_and_paragraph_keep_text_and_their_distinct_block_kinds() -> TestResult {
    for (raw, quote) in [("> 引用 日本語", true), ("引用 日本語", false)] {
        let mut session = ChatSession::new();
        session.set_provider_configured("public-boundary");
        session.start_assistant_stream(raw)?;
        session.finish_assistant_message()?;
        let source = ChatUiSurface::from_render_model(&session.render_model());
        assert_eq!(source.messages.len(), 1);
        assert_eq!(source.message_list.messages.len(), 1);
        assert_eq!(source.messages[0].body, "引用 日本語");
        let message = &source.message_list.messages[0];
        assert_eq!(message.body, "引用 日本語");
        assert!(matches!(message.blocks.as_slice(), [MarkdownBlock::BlockQuote(_)]) == quote);
        assert!(matches!(message.blocks.as_slice(), [MarkdownBlock::Paragraph(_)]) != quote);
    }
    Ok(())
}

#[test]
fn session_code_blocks_keep_both_languages_raw_text_and_rendered_code_semantics() -> TestResult {
    let mut session = ChatSession::new();
    session.set_provider_configured("public-code-contract");
    session.draft_mut().set_text("retained raw draft");
    let id =
        session.start_assistant_stream("```rust\nlet answer = 1;\n```\n\n```\nraw plain\n```")?;
    session.finish_assistant_message()?;
    let source = ChatUiSurface::from_render_model(&session.render_model());
    let expected = "```rust\nlet answer = 1;\n\n```\n```\nraw plain\n\n```";
    assert_eq!(source.messages[0].body, expected);
    assert_eq!(source.message_list.messages[0].body, expected);
    let mut runtime = katana_chat_ui::kuc::ChatUiRuntime::light(&source)?;
    let frame = runtime.render(&source, super::NORMAL)?;
    super::helpers::valid_input(&frame, "retained raw draft");
    for (index, language, code) in [
        (0, "rust", "let answer = 1;\n"),
        (1, "plain", "raw plain\n"),
    ] {
        code_semantics(
            &frame,
            &format!("chat.message.{id}.body.{index}.text"),
            language,
            code,
        )?;
    }
    Ok(())
}

fn code_semantics(
    frame: &katana_chat_ui::kuc::ChatUiRuntimeFrame,
    id: &str,
    language: &str,
    code: &str,
) -> TestResult {
    let node = super::h::node(frame.tree.root(), id).ok_or("rendered code node missing")?;
    assert_eq!(node.props().label, code);
    assert_eq!(node.props().font_role, "code");
    assert_eq!(node.props().text.role, "code");
    assert_eq!(
        node.props().common.accessibility_label,
        format!("Code block ({language})")
    );
    assert_eq!(node.props().text.spans.len(), 1);
    assert_eq!(node.props().text.spans[0].text, code);
    assert!(node.props().text.spans[0].style.monospace);
    assert!(
        frame
            .node_hits
            .iter()
            .any(|hit| { hit.node_id.as_str() == id && hit.rect.width > 0 && hit.rect.height > 0 })
    );
    Ok(())
}
