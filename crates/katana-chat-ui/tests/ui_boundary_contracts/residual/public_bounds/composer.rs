use super::{NORMAL, TestResult, h, helpers};
use katana_chat_ui::kuc::{ChatUiRuntime, ChatUiRuntimeError, ChatUiRuntimeFrame};
use katana_chat_ui::{Attachment, ChatUiAction, ChatUiSurface};

#[test]
fn attachment_u16_boundary_keeps_raw_footer_and_recovers_after_overflow() -> TestResult {
    let mut source = super::super::helpers::surface();
    let payload = helpers::newlines(3000);
    set_attachment(&mut source, &payload);
    let mut runtime = ChatUiRuntime::light(&source)?;
    let before = runtime.render(&source, NORMAL)?;
    bounded(&source, &before, &payload)?;
    set_attachment(&mut source, &helpers::newlines(3300));
    assert!(matches!(
        runtime.render(&source, NORMAL),
        Err(ChatUiRuntimeError::MissingComposerBounds)
    ));
    assert_eq!(
        source.composer.attachments,
        [Attachment::text("bounded", helpers::newlines(3300))]
    );
    set_attachment(&mut source, &payload);
    let restored = runtime.render(&source, NORMAL)?;
    bounded(&source, &restored, &payload)?;
    assert!(
        before.rgba == restored.rgba,
        "composer recovery changed pixels"
    );
    footer(&mut runtime, &source, &restored)
}

fn set_attachment(source: &mut ChatUiSurface, payload: &str) {
    source.composer.attachments = vec![Attachment::text("bounded", payload)];
}

fn bounded(source: &ChatUiSurface, frame: &ChatUiRuntimeFrame, payload: &str) -> TestResult {
    let row =
        h::node(frame.tree.root(), "chat.composer.attachment.0.row").ok_or("attachment row")?;
    let label = h::node(row, "chat.composer.attachment.0.label").ok_or("attachment label")?;
    assert_eq!(label.props().label, format!("bounded\n{payload}"));
    assert_eq!(
        source.composer.attachments,
        [Attachment::text("bounded", payload)]
    );
    helpers::bounded_height(row)?;
    helpers::valid_input(frame, &source.composer.text);
    Ok(())
}

fn footer(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
    first: &ChatUiRuntimeFrame,
) -> TestResult {
    target(first, "chat.composer.attachment.0")?;
    h::action(runtime, first, ChatUiAction::RemoveAttachment { index: 0 })?;
    h::wheel(runtime, first, (0.0, 0.0), 100_000)?;
    let frame = runtime.render(source, NORMAL)?;
    target(&frame, "chat.composer.submit")?;
    assert_eq!(frame.composer.layout.text(), source.composer.text);
    h::clipped(&frame);
    Ok(())
}

fn target(frame: &ChatUiRuntimeFrame, id: &str) -> TestResult {
    let hit = frame
        .action_hits
        .iter()
        .find(|hit| hit.action.target.as_str() == id)
        .ok_or_else(|| format!("attachment action unreachable: {id}"))?;
    assert_eq!(hit.rect.height, 44);
    Ok(())
}
