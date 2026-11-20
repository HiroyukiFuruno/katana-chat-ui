use super::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, frame, scroll_offset};
use katana_ui_core::render_model::UiNode;

pub(super) fn apply(
    runtime: &mut ChatUiRuntime,
    rendered: &ChatUiRuntimeFrame,
    x: f32,
    y: f32,
    delta_y: i32,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) -> bool {
    if !runtime.permission_open {
        return false;
    }
    if !contains_permission(rendered.tree.root()) {
        return true;
    }
    let inside = rendered.node_hits.iter().any(|hit| {
        crate::kuc::permission::is_context_leaf_id(hit.node_id.as_str()) && hit.contains_point(x, y)
    });
    if inside {
        let maximum = scroll_max(rendered.tree.root());
        runtime.permission_scroll_y =
            scroll_offset(runtime.permission_scroll_y, delta_y).min(maximum);
        effects.push(ChatUiRuntimeEffect::Repaint);
    } else {
        let _ = frame::apply(runtime, rendered, x, y, delta_y, effects);
    }
    true
}

fn contains_permission(node: &UiNode) -> bool {
    node.id().as_str() == "chat.permission" || node.children().iter().any(contains_permission)
}

fn scroll_max(node: &UiNode) -> u32 {
    if node.id().as_str() == "chat.permission.details-scroll" {
        return node
            .props()
            .scroll_area
            .content_height
            .saturating_sub(node.props().scroll_area.viewport_height);
    }
    node.children()
        .iter()
        .map(scroll_max)
        .find(|maximum| *maximum > 0)
        .unwrap_or(0)
}
