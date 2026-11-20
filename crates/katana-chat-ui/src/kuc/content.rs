use super::{ChatUiActionError, node};
use crate::ChatUiMessageSurface;
use katana_ui_core::render_model::{
    UiCommonProps, UiDimension, UiDisplay, UiEdgeInsets, UiJustifyContent, UiLayoutAxis, UiNode,
    UiNodeKind, UiOverflow,
};

mod frame;
mod metadata;
mod presentation;

#[cfg(test)]
mod tests;

use presentation::{message_activity, message_attachments, message_thinking};

const MESSAGE_CHILD_INDENT: u16 = 16;
const MESSAGE_VERTICAL_PADDING: u16 = 12;

pub(super) use frame::{
    effective_message_heights, minimum_message_heights, thread_content_height, thread_for_width,
};

pub(super) fn thread(messages: &[ChatUiMessageSurface]) -> Result<UiNode, ChatUiActionError> {
    let mut thread = thread_base();
    for surface in messages {
        thread = thread.child(message_row(surface)?);
    }
    Ok(thread)
}

fn thread_base() -> UiNode {
    node::container(UiNodeKind::ScrollArea, "Conversation", "chat.thread").common(
        UiCommonProps::default()
            .display(UiDisplay::Flex)
            .layout_axis(UiLayoutAxis::Vertical)
            .overflow(UiOverflow::Auto),
    )
}

fn message_row(surface: &ChatUiMessageSurface) -> Result<UiNode, ChatUiActionError> {
    let node_id = format!("chat.message.{}.row", surface.id);
    Ok(node::container(UiNodeKind::Row, "", &node_id)
        .common(
            UiCommonProps::default()
                .display(UiDisplay::Flex)
                .layout_axis(UiLayoutAxis::Horizontal)
                .justify_content(message_justify_content(surface)),
        )
        .child(message(surface)?))
}

pub(super) fn message(surface: &ChatUiMessageSurface) -> Result<UiNode, ChatUiActionError> {
    message_for_width(surface, u16::MAX)
}

fn message_for_width(
    surface: &ChatUiMessageSurface,
    body_width: u16,
) -> Result<UiNode, ChatUiActionError> {
    let node_id = format!("chat.message.{}", surface.id);
    let message = message_base(surface, &node_id, body_width);
    let message = message_body(message, surface, &node_id, body_width);
    let message = message_activity(message, surface, &node_id);
    let message = message_thinking(message, surface, &node_id);
    let message = message_attachments(message, surface, &node_id);
    message_outputs(message, surface)
}

fn message_base(surface: &ChatUiMessageSurface, node_id: &str, width: u16) -> UiNode {
    let common = UiCommonProps::default()
        .padding(message_padding())
        .child_indent(MESSAGE_CHILD_INDENT);
    let message = node::container(UiNodeKind::Card, "", node_id)
        .common(common)
        .accessibility_label(&surface.role_label);
    metadata::append(message, surface, node_id, width)
}

fn message_padding() -> UiEdgeInsets {
    UiEdgeInsets {
        top: UiDimension::px(MESSAGE_VERTICAL_PADDING),
        right: UiDimension::px(0),
        bottom: UiDimension::px(MESSAGE_VERTICAL_PADDING),
        left: UiDimension::px(0),
    }
}

fn message_body(
    message: UiNode,
    surface: &ChatUiMessageSurface,
    node_id: &str,
    body_width: u16,
) -> UiNode {
    let blocks = super::markdown::markdown_nodes(&surface.blocks, &format!("{node_id}.body"));
    if blocks.is_empty() {
        return message;
    }
    let mut body = node::container(UiNodeKind::Column, "", &format!("{node_id}.body-scope"))
        .width(metadata::content_width(body_width));
    for block in blocks {
        body = body.child(block.hit_outset_left(MESSAGE_CHILD_INDENT));
    }
    message.child(body)
}

fn message_outputs(
    mut message: UiNode,
    surface: &ChatUiMessageSurface,
) -> Result<UiNode, ChatUiActionError> {
    for (index, output) in surface.outputs.iter().enumerate() {
        message = message.child(super::output::output_node(
            output,
            &format!("chat.message.{}.output.{index}", surface.id),
        )?);
    }
    Ok(message)
}

fn message_justify_content(surface: &ChatUiMessageSurface) -> UiJustifyContent {
    match surface.alignment {
        crate::ChatUiMessageAlignment::Leading => UiJustifyContent::Start,
        crate::ChatUiMessageAlignment::Trailing => UiJustifyContent::End,
    }
}
