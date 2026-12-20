use super::super::helpers::{find_node, permission_surface};
use super::{
    ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeViewport, DRAFT, assert_no_changes_or_action,
    cancellation_input, compose, focus, surface,
};
use crate::{ChatUiAction, ChatUiActionMapper};
use katana_ui_core::render_model::UiHostActionPlan;

const VIEWPORT: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(240, 201, 1.0);

#[test]
fn permission_remains_visible_when_marked_text_is_cancelled()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(false)
}

#[test]
fn permission_remains_visible_when_marked_input_loses_focus()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(true)
}

fn exercise(focus_lost: bool) -> Result<(), Box<dyn std::error::Error>> {
    let mut source = surface(DRAFT);
    let mut runtime = ChatUiRuntime::light(&source)?;
    let focused = focus(&mut runtime, &source, VIEWPORT)?;
    let _ = compose(&mut runtime, &source, VIEWPORT, &focused)?;
    source.vendor_bar.permission_request = permission_surface().vendor_bar.permission_request;
    let modal = runtime.render(&source, VIEWPORT)?;
    let request = runtime.permission_request_id;
    assert!(request.is_some());
    let outer = runtime.frame_scroll_y;
    let effects = runtime.dispatch(&modal, cancellation_input(focus_lost))?;
    assert_no_changes_or_action(&effects);
    let after = runtime.render(&source, VIEWPORT)?;
    assert_state(&runtime, &after, focus_lost, request, outer)?;
    Ok(())
}

fn assert_state(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    focus_lost: bool,
    request: Option<u64>,
    outer: Option<u32>,
) -> Result<(), Box<dyn std::error::Error>> {
    assert!(runtime.permission_open);
    assert_eq!(runtime.permission_request_id, request);
    assert_eq!(runtime.frame_scroll_y, outer);
    assert_eq!(runtime.composer.state().text_area.focused, !focus_lost);
    assert_eq!(runtime.composer.state().text_area.value, DRAFT);
    assert_eq!(frame.composer.layout.text(), DRAFT);
    assert!(frame.composer.text_surface.preedit.is_none());
    assert_permission_panel(frame, request);
    Ok(())
}

fn assert_permission_panel(frame: &ChatUiRuntimeFrame, request: Option<u64>) {
    assert!(find_node(frame.tree.root(), "chat.permission").is_some());
    assert!(
        frame
            .node_hits
            .iter()
            .any(|hit| hit.node_id.as_str().starts_with("chat.permission") && hit.rect.height > 0)
    );
    let plans = UiHostActionPlan::collect_from_tree(&frame.tree);
    assert!(
        plans
            .iter()
            .any(|plan| matches!(ChatUiActionMapper::from_host_action(plan),
        Ok(ChatUiAction::RespondPermission { request_id, .. }) if Some(request_id) == request))
    );
}
