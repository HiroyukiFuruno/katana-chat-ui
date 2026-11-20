use super::residual_helpers::{self as h, TestResult};
use katana_chat_ui::kuc::{ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeViewport};
use katana_chat_ui::{ChatUiAction, ChatUiActionMapper, ChatUiSurface};
use katana_ui_core::render_model::UiNodeKind;

#[test]
fn compact_attachments_stack_full_text_and_keep_remove_and_submit_reachable() -> TestResult {
    let source = h::attached_surface();
    let mut runtime = ChatUiRuntime::light(&source)?;
    let footer = compact_footer(&mut runtime, &source)?;
    assert_footer(&footer)?;
    h::action(
        &mut runtime,
        &footer,
        ChatUiAction::RemoveAttachment { index: 2 },
    )?;
    h::action(&mut runtime, &footer, ChatUiAction::Submit)?;
    assert_eq!(source.composer.attachments.len(), 3);
    h::clipped(&footer);
    Ok(())
}

fn compact_footer(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
) -> TestResult<ChatUiRuntimeFrame> {
    let viewport = ChatUiRuntimeViewport::new(120, 300, 1.0);
    let first = runtime.render(source, viewport)?;
    assert_eq!(first.composer.bounds.height, 88);
    let row =
        h::node(first.tree.root(), "chat.composer.attachment.2.row").ok_or("attachment row")?;
    assert_eq!(row.kind(), UiNodeKind::Column);
    let label = h::node(row, "chat.composer.attachment.2.label").ok_or("raw attachment label")?;
    assert_eq!(label.props().label, "添付-2\nraw payload-2");
    h::wheel(runtime, &first, (0.0, 0.0), 100_000)?;
    runtime.render(source, viewport).map_err(Into::into)
}

fn assert_footer(footer: &ChatUiRuntimeFrame) -> TestResult {
    for target in ["chat.composer.attachment.2", "chat.composer.submit"] {
        let hit = footer
            .action_hits
            .iter()
            .find(|hit| hit.action.target.as_str() == target)
            .ok_or_else(|| format!("compact target missing: {target}"))?;
        assert_eq!((hit.rect.width, hit.rect.height), (44, 44));
    }
    let remove = footer
        .action_hits
        .iter()
        .find(|hit| hit.action.target.as_str() == "chat.composer.attachment.2")
        .ok_or("remove missing")?;
    assert_eq!(remove.action.label, "添付-2\nraw payload-2");
    assert_eq!(
        ChatUiActionMapper::from_host_action(&remove.action)?,
        ChatUiAction::RemoveAttachment { index: 2 }
    );
    Ok(())
}
