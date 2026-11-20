use crate::kuc::node;
use crate::{Attachment, ChatUiMessageSurface};
use katana_ui_core::render_model::UiNode;

pub(super) fn message_activity(
    message: UiNode,
    surface: &ChatUiMessageSurface,
    node_id: &str,
) -> UiNode {
    if !surface.body.trim().is_empty() {
        return message;
    }
    if let Some(activity) = &surface.activity {
        return message.child(node::text(
            &activity.label,
            &format!("{node_id}.activity"),
            "message-activity",
        ));
    }
    message
}

pub(super) fn message_thinking(
    mut message: UiNode,
    surface: &ChatUiMessageSurface,
    node_id: &str,
) -> UiNode {
    if let Some(thinking) = &surface.thinking {
        message = message.child(
            node::text(
                &thinking.label,
                &format!("{node_id}.thinking"),
                "message-thinking",
            )
            .style_class(thinking_style_class(thinking)),
        );
        if thinking.expanded {
            message = message.child(node::text(
                &thinking.entries.join("\n"),
                &format!("{node_id}.thinking.entries"),
                "message-thinking-entries",
            ));
        }
    }
    message
}

pub(super) fn message_attachments(
    mut message: UiNode,
    surface: &ChatUiMessageSurface,
    node_id: &str,
) -> UiNode {
    for (index, attachment) in surface.attachments.iter().enumerate() {
        message = message.child(node::text(
            &attachment_label(attachment),
            &format!("{node_id}.attachment.{index}"),
            "message-attachment",
        ));
    }
    message
}

fn thinking_style_class(surface: &crate::ChatUiThinkingSurface) -> &'static str {
    if surface.completed {
        "message-thinking-completed"
    } else {
        "message-thinking-streaming"
    }
}

fn attachment_label(attachment: &Attachment) -> String {
    match attachment {
        Attachment::Text(value) => format!("{}\n{}", value.label, value.text),
        Attachment::FileResource(value) => format!(
            "{} ({}, {} bytes)\n{}",
            value.uri, value.mime_type, value.size_bytes, value.text
        ),
        Attachment::ImageResource(value) => format!(
            "{} ({} bytes)\n{}",
            value.mime_type, value.size_bytes, value.data_ref
        ),
        Attachment::Unsupported(value) => format!("{}: {}", value.label, value.reason),
    }
}
