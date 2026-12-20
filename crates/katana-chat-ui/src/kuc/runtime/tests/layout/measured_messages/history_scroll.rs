use super::STORYBOOK_VIEWPORT;
use super::fixtures::{long_storybook_surface, surface_with_history};
use super::pixel::{assert_history_row_visible, history_scroll_rect, px};
use super::scroll::{
    history_scroll_offset, open_storybook_history, scroll_history_to_end, scroll_thread_to_end,
    thread_scroll_offset,
};
use crate::ChatUiAction;
use crate::kuc::runtime::tests::helpers::find_node;
use crate::kuc::{
    ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, ChatUiRuntimeInput,
    ChatUiRuntimeViewport,
};

#[test]
fn long_storybook_history_scrolls_independently_and_selects_last_row()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = long_storybook_surface()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let before = runtime.render(&surface, STORYBOOK_VIEWPORT)?;
    let thread_offset = scroll_thread_to_end(&mut runtime, &surface, &before)?;
    surface = open_storybook_history(&mut runtime, &surface, 40)?;
    let opened = runtime.render(&surface, STORYBOOK_VIEWPORT)?;
    assert_history_row_visible(&runtime, &opened, 0)?;
    let opened_thread_offset = thread_scroll_offset(&runtime, &opened)?;
    scroll_history_to_end(&mut runtime, &opened)?;
    let scrolled = runtime.render(&surface, STORYBOOK_VIEWPORT)?;

    assert_eq!(thread_offset, opened_thread_offset);
    assert_eq!(thread_offset, thread_scroll_offset(&runtime, &scrolled)?);
    let history_scroll = find_node(scrolled.tree.root(), "chat.history.scroll")
        .ok_or("missing history scroll node")?;
    assert!(
        history_scroll.props().scroll_area.offset_y > 0,
        "history offset={} content={} viewport={} bounds={:?}",
        history_scroll.props().scroll_area.offset_y,
        history_scroll.props().scroll_area.content_height,
        history_scroll.props().scroll_area.viewport_height,
        history_scroll_rect(&scrolled)?
    );
    assert_history_row_visible(&runtime, &scrolled, 39)?;
    assert_history_viewport_is_bounded(&scrolled)?;
    assert_selection_action(&mut runtime, &scrolled, "storybook-history-39")?;
    Ok(())
}

#[test]
fn closing_or_replacing_history_resets_its_scroll_offset() -> Result<(), Box<dyn std::error::Error>>
{
    let mut surface = long_storybook_surface()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    surface = open_storybook_history(&mut runtime, &surface, 40)?;
    let opened = runtime.render(&surface, STORYBOOK_VIEWPORT)?;
    scroll_history_to_end(&mut runtime, &opened)?;
    let scrolled = runtime.render(&surface, STORYBOOK_VIEWPORT)?;
    assert!(history_scroll_offset(&scrolled)? > 0);

    let mut changed = surface_with_history(&surface, 40);
    changed.history_panel.sessions[0].session_id = "replacement-session".to_string();
    let replaced = runtime.render(&changed, STORYBOOK_VIEWPORT)?;
    assert_eq!(0, history_scroll_offset(&replaced)?);

    scroll_history_to_end(&mut runtime, &replaced)?;
    let scrolled = runtime.render(&changed, STORYBOOK_VIEWPORT)?;
    assert!(history_scroll_offset(&scrolled)? > 0);
    let mut closed = surface.clone();
    closed.history_panel.visible = false;
    runtime.render(&closed, STORYBOOK_VIEWPORT)?;
    let reopened = surface_with_history(&closed, 40);
    let reset = runtime.render(&reopened, STORYBOOK_VIEWPORT)?;
    assert_eq!(0, history_scroll_offset(&reset)?);
    Ok(())
}

#[test]
fn resizing_history_viewport_clamps_its_scroll_offset() -> Result<(), Box<dyn std::error::Error>> {
    let mut surface = long_storybook_surface()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    surface = open_storybook_history(&mut runtime, &surface, 40)?;
    let opened = runtime.render(&surface, STORYBOOK_VIEWPORT)?;
    scroll_history_to_end(&mut runtime, &opened)?;
    let scrolled = runtime.render(&surface, STORYBOOK_VIEWPORT)?;

    let resized_viewport = ChatUiRuntimeViewport::new(1280, 1000, 1.0);
    let resized = runtime.render(&surface, resized_viewport)?;
    let scroll = find_node(resized.tree.root(), "chat.history.scroll")
        .ok_or("missing resized history scroll node")?;
    let maximum = scroll
        .props()
        .scroll_area
        .content_height
        .saturating_sub(scroll.props().scroll_area.viewport_height);
    assert_eq!(maximum, scroll.props().scroll_area.offset_y);
    assert!(history_scroll_offset(&scrolled)? >= maximum);
    assert_history_row_visible(&runtime, &resized, 39)?;
    Ok(())
}

pub(super) fn assert_history_viewport_is_bounded(
    frame: &ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    let viewport = history_scroll_rect(frame)?;
    let header =
        find_node(frame.tree.root(), "chat.frame.header").ok_or("missing measured header frame")?;
    let header_bottom = px(&header.props().common.margin.top)? + px(&header.props().common.height)?;
    assert_eq!(i32::try_from(header_bottom + 16)?, viewport.y);
    assert!(viewport.y.saturating_add_unsigned(viewport.height) <= frame.composer.bounds.y);
    let history_toggle = frame
        .action_hits
        .iter()
        .find(|hit| hit.action.payload.contains("ToggleHistory"))
        .ok_or("history toggle action is not reachable")?;
    assert!(history_toggle.rect.y + history_toggle.rect.height <= viewport.y as usize);
    Ok(())
}

pub(super) fn assert_selection_action(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    session_id: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let action = frame
        .action_hits
        .iter()
        .find(|hit| hit.action.payload.contains(session_id))
        .ok_or("visible Storybook history row has no selection action")?;
    let (x, y) = action.center_point();
    let effects = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection: false,
        },
    )?;
    assert!(effects.iter().any(|effect| matches!(
        effect,
        ChatUiRuntimeEffect::Action(ChatUiAction::SelectHistory { session_id: selected })
            if selected == session_id
    )));
    Ok(())
}
