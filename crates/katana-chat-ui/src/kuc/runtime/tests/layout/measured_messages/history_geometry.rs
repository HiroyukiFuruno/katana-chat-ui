use super::pixel::history_scroll_rect;
use crate::ChatUiSurface;
use crate::kuc::runtime::tests::helpers::{find_node, hit};
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeViewport};

pub(super) fn full_history_content_height(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    width: u32,
) -> Result<usize, Box<dyn std::error::Error>> {
    let frame = runtime.render(surface, ChatUiRuntimeViewport::new(width, 2000, 1.0))?;
    let scroll = find_node(frame.tree.root(), "chat.history.scroll")
        .ok_or("missing full history scroll node")?;
    assert_eq!(
        scroll.props().scroll_area.content_height,
        scroll.props().scroll_area.viewport_height,
        "the reference viewport must contain the entire history fixture"
    );
    Ok(history_content_bottom(&frame)?.saturating_sub(history_scroll_rect(&frame)?.y as usize))
}

fn history_content_bottom(frame: &ChatUiRuntimeFrame) -> Result<usize, Box<dyn std::error::Error>> {
    frame
        .node_hits
        .iter()
        .filter(|hit| hit.node_id.as_str().starts_with("chat.history.session."))
        .map(|hit| hit.rect.y + hit.rect.height)
        .max()
        .ok_or_else(|| "missing history child hit extent".into())
}

pub(super) fn reveal_second_row(
    runtime: &mut ChatUiRuntime,
    opened: &ChatUiRuntimeFrame,
    surface: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    use super::history_wrapping::history_action;
    let first = history_action(opened, 0)?;
    let second = history_action(opened, 1)?;
    assert!(first.rect.y + first.rect.height <= second.rect.y);
    let (x, y) = first.center_point();
    runtime.dispatch(
        opened,
        crate::kuc::ChatUiRuntimeInput::Scroll {
            x,
            y,
            delta_x: 0,
            delta_y: i32::try_from(first.rect.height)?,
        },
    )?;
    let adjacent = runtime.render(surface, viewport)?;
    let first = history_action(&adjacent, 0)?;
    let second = history_action(&adjacent, 1)?;
    assert!(first.rect.y + first.rect.height <= second.rect.y);
    Ok(adjacent)
}

pub(super) fn assert_history_child_inside_action(
    frame: &ChatUiRuntimeFrame,
    action: &katana_ui_core::raster_host::UiTreeHostActionHit,
    index: usize,
    suffix: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let node_id = format!("chat.history.session.{index}.{suffix}");
    let child = hit(&frame.node_hits, &node_id).ok_or("missing history child hit")?;
    assert!(
        child.rect.x >= action.rect.x
            && child.rect.y >= action.rect.y
            && child.rect.x + child.rect.width <= action.rect.x + action.rect.width
            && child.rect.y + child.rect.height <= action.rect.y + action.rect.height,
        "{node_id} exceeds action: child={:?} action={:?}",
        child.rect,
        action.rect
    );
    Ok(())
}
