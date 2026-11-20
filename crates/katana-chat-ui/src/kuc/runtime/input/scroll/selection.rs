use super::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, scroll_offset};
use katana_ui_core::render_model::{UiDimension, UiNode};

pub(super) fn apply(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    x: f32,
    y: f32,
    delta_y: i32,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) -> bool {
    let Some(scroll) = find_scroll(frame.tree.root()) else {
        return false;
    };
    let inside = contains(scroll, x, y);
    if inside {
        let maximum = scroll
            .props()
            .scroll_area
            .content_height
            .saturating_sub(scroll.props().scroll_area.viewport_height);
        runtime.dropdown_scroll_y = scroll_offset(runtime.dropdown_scroll_y, delta_y).min(maximum);
        effects.push(ChatUiRuntimeEffect::Repaint);
    }
    inside || !super::inside_composer(frame, x, y)
}

fn contains(scroll: &UiNode, x: f32, y: f32) -> bool {
    let margin = &scroll.props().common.margin;
    let (UiDimension::Px(left), UiDimension::Px(top)) = (&margin.left, &margin.top) else {
        return false;
    };
    let viewport = &scroll.props().scroll_area;
    x >= f32::from(*left)
        && y >= f32::from(*top)
        && x < f32::from(*left) + viewport.viewport_width as f32
        && y < f32::from(*top) + viewport.viewport_height as f32
}

fn find_scroll(node: &UiNode) -> Option<&UiNode> {
    if node.id().as_str() == "chat.dropdown.scroll" {
        return Some(node);
    }
    node.children().iter().find_map(find_scroll)
}
