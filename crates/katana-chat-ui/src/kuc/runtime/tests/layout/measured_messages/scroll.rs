use super::STORYBOOK_VIEWPORT;
use super::fixtures::surface_with_history;
use super::pixel::{document_hits, history_scroll_rect, pixel, rect_center};
use crate::kuc::runtime::tests::helpers::find_node;
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, ChatUiRuntimeInput};
use crate::{ChatUiAction, ChatUiSurface};

pub(super) fn open_storybook_history(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    session_count: usize,
) -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
    let frame = runtime.render(surface, STORYBOOK_VIEWPORT)?;
    let history_action = frame
        .action_hits
        .iter()
        .find(|hit| hit.action.payload.contains("ToggleHistory"))
        .ok_or("missing Storybook history action")?;
    let (x, y) = history_action.center_point();
    let effects = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection: false,
        },
    )?;
    assert!(effects.iter().any(|effect| matches!(
        effect,
        ChatUiRuntimeEffect::Action(ChatUiAction::ToggleHistory)
    )));
    Ok(surface_with_history(surface, session_count))
}

pub(super) fn scroll_thread_to_end(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    frame: &ChatUiRuntimeFrame,
) -> Result<u32, Box<dyn std::error::Error>> {
    dispatch_scroll_to_end(runtime, frame, 640.0, 500.0)?;
    let rendered = runtime.render(surface, STORYBOOK_VIEWPORT)?;
    thread_scroll_offset(runtime, &rendered)
}

pub(super) fn dispatch_scroll_to_end(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    x: f32,
    y: f32,
) -> Result<(), Box<dyn std::error::Error>> {
    runtime.dispatch(
        frame,
        ChatUiRuntimeInput::Scroll {
            x,
            y,
            delta_x: 0,
            delta_y: i32::MAX,
        },
    )?;
    Ok(())
}

pub(super) fn assert_last_message_text_is_visible(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    message_id: u64,
) -> Result<(), Box<dyn std::error::Error>> {
    let prefix = format!("chat.message.{message_id}.body.");
    let document_last = document_hits(runtime, frame)
        .into_iter()
        .filter(|hit| hit.node_id.as_str().starts_with(&prefix))
        .max_by_key(|hit| hit.rect.y.saturating_add(hit.rect.height))
        .ok_or("no document body text at thread scroll max")?;
    let last = frame
        .node_hits
        .iter()
        .find(|hit| hit.node_id == document_last.node_id)
        .ok_or("no rendered body text at thread scroll max")?;
    let bottom = last.rect.y.saturating_add(last.rect.height);
    assert!(bottom <= frame.composer.bounds.y as usize);
    assert_eq!(document_last.rect.height, last.rect.height);
    let background = pixel(frame, 0, 0);
    let has_ink = (last.rect.y..bottom).any(|y| {
        (last.rect.x..last.rect.x.saturating_add(last.rect.width)).any(|x| {
            x < frame.rgba.width as usize
                && y < frame.rgba.height as usize
                && pixel(frame, x, y) != background
        })
    });
    assert!(has_ink, "last visible Markdown block has no rendered text");
    Ok(())
}

pub(super) fn thread_scroll_offset(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
) -> Result<u32, Box<dyn std::error::Error>> {
    Ok(find_node(frame.tree.root(), "chat.thread")
        .map(|node| node.props().scroll_area.offset_y)
        .unwrap_or(runtime.tree_scroll_y))
}

pub(super) fn history_scroll_offset(
    frame: &ChatUiRuntimeFrame,
) -> Result<u32, Box<dyn std::error::Error>> {
    find_node(frame.tree.root(), "chat.history.scroll")
        .map(|node| node.props().scroll_area.offset_y)
        .ok_or_else(|| "missing KUC history scroll area".into())
}

pub(super) fn scroll_history_to_end(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    let viewport = history_scroll_rect(frame)?;
    let (x, y) = rect_center(viewport);
    runtime.dispatch(
        frame,
        ChatUiRuntimeInput::Scroll {
            x: x as f32,
            y: y as f32,
            delta_x: 0,
            delta_y: i32::MAX,
        },
    )?;
    Ok(())
}
