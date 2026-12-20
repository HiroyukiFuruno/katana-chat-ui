use super::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, scroll_offset};
use katana_ui_core::render_model::{UiDimension, UiNode, UiRect};

fn inside_history(frame: &ChatUiRuntimeFrame, x: f32, y: f32) -> bool {
    history_scroll_rect(frame.tree.root()).is_some_and(|rect| {
        x >= rect.x as f32
            && y >= rect.y as f32
            && x < rect.x.saturating_add_unsigned(rect.width) as f32
            && y < rect.y.saturating_add_unsigned(rect.height) as f32
    })
}

fn history_scroll_rect(node: &UiNode) -> Option<UiRect> {
    if node.id().as_str() == "chat.history.scroll" {
        let margin = &node.props().common.margin;
        let (UiDimension::Px(x), UiDimension::Px(y)) = (&margin.left, &margin.top) else {
            return None;
        };
        let scroll = &node.props().scroll_area;
        return Some(UiRect::new(
            i32::from(*x),
            i32::from(*y),
            scroll.viewport_width,
            scroll.viewport_height,
        ));
    }
    node.children().iter().find_map(history_scroll_rect)
}

fn history_scroll_max(node: &UiNode) -> u32 {
    if node.id().as_str() == "chat.history.scroll" {
        let scroll = &node.props().scroll_area;
        return scroll.content_height.saturating_sub(scroll.viewport_height);
    }
    node.children()
        .iter()
        .map(history_scroll_max)
        .find(|maximum| *maximum > 0)
        .unwrap_or(0)
}

pub(super) fn apply(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    x: f32,
    y: f32,
    delta_y: i32,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) -> bool {
    if !inside_history(frame, x, y) {
        return false;
    }
    runtime.history_scroll_y =
        scroll_offset(runtime.history_scroll_y, delta_y).min(history_scroll_max(frame.tree.root()));
    effects.push(ChatUiRuntimeEffect::Repaint);
    true
}

#[cfg(test)]
mod coverage_tests {
    use super::{history_scroll_rect, scroll_offset};
    use katana_ui_core::render_model::{
        UiCommonProps, UiDimension, UiEdgeInsets, UiNode, UiNodeKind,
    };

    #[test]
    fn history_without_fixed_geometry_is_not_scrollable_and_negative_delta_clamps() {
        let node = UiNode::new(UiNodeKind::ScrollArea, "")
            .stable_node_id("chat.history.scroll")
            .common(UiCommonProps::default().margin(UiEdgeInsets {
                top: UiDimension::Auto,
                ..UiEdgeInsets::default()
            }));
        assert_eq!(history_scroll_rect(&node), None);
        assert_eq!(scroll_offset(20, -5), 15);
        assert_eq!(scroll_offset(2, -5), 0);
        assert_eq!(scroll_offset(u32::MAX, 5), u32::MAX);
    }
}
