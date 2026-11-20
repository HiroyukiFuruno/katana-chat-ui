use super::{
    ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, inside_composer, scroll_offset,
};
use katana_ui_core::render_model::UiNode;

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
    if inside_composer(frame, x, y) {
        return false;
    }
    if x >= 0.0 && y >= 0.0 && x < frame.viewport.width as f32 && y < frame.viewport.height as f32 {
        let props = &scroll.props().scroll_area;
        let maximum = props.content_height.saturating_sub(props.viewport_height);
        runtime.frame_scroll_y = Some(scroll_offset(props.offset_y, delta_y).min(maximum));
        effects.push(ChatUiRuntimeEffect::Repaint);
    }
    true
}

fn find_scroll(node: &UiNode) -> Option<&UiNode> {
    if node.id().as_str() == "chat.frame.scroll" {
        return Some(node);
    }
    node.children().iter().find_map(find_scroll)
}
