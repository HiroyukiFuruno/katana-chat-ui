use super::super::ChatUiTreeViewport;
use katana_ui_core::render_model::{UiDimension, UiNode, UiNodeKind, UiScrollAreaProps};

pub(super) fn wrap(content: UiNode, viewport: &ChatUiTreeViewport<'_>) -> UiNode {
    let Some(flow) = viewport.flow.filter(|flow| flow.content_height > 0) else {
        return content;
    };
    let width = u32::from(viewport.geometry.viewport_width);
    UiNode::new(UiNodeKind::ScrollArea, "")
        .stable_node_id("chat.frame.scroll")
        .width(UiDimension::px(viewport.geometry.viewport_width))
        .scroll_area(UiScrollAreaProps {
            viewport_width: width,
            viewport_height: flow.height,
            content_width: width,
            content_height: flow.content_height,
            offset_y: flow.scroll_y,
            ..UiScrollAreaProps::default()
        })
        .child(content)
}
