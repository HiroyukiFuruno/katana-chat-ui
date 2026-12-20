use super::{MESSAGE_CHILD_INDENT, node};
use crate::ChatUiMessageSurface;
use katana_ui_core::render_model::{UiDimension, UiNode, UiNodeKind};

pub(super) fn append(
    message: UiNode,
    surface: &ChatUiMessageSurface,
    id: &str,
    width: u16,
) -> UiNode {
    let role = node::text(&surface.role_label, &format!("{id}.role"), "message-role");
    let mut text = role.props().text.clone();
    for span in &mut text.spans {
        span.style.bold = true;
    }
    let mut metadata = node::container(UiNodeKind::Column, "", &format!("{id}.meta-scope"))
        .width(content_width(width))
        .child(role.text(text));
    if !surface.status_label.trim().is_empty() {
        metadata = metadata.child(node::text(
            &surface.status_label,
            &format!("{id}.status"),
            "message-status",
        ));
    }
    message.child(metadata)
}

pub(super) fn content_width(width: u16) -> UiDimension {
    if width == u16::MAX {
        UiDimension::Auto
    } else {
        UiDimension::px(width.saturating_sub(MESSAGE_CHILD_INDENT).max(1))
    }
}
