use super::pixel::history_scroll_rect;
use crate::ChatUiSurface;
use crate::kuc::runtime::tests::helpers::find_node;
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
