use crate::kuc::{ChatUiAction, ChatUiActionError, node};
use crate::{Attachment, ChatUiComposerSurface};
use katana_ui_core::render_model::{UiCommonProps, UiDimension, UiNode, UiNodeKind, UiVariant};

const TARGET: u16 = 44;
const GAP: u16 = 8;

pub(super) fn append(
    mut composer: UiNode,
    surface: &ChatUiComposerSurface,
    width: u16,
) -> Result<UiNode, ChatUiActionError> {
    for (index, attachment) in surface.attachments.iter().enumerate() {
        composer = composer.child(attachment_row(attachment, index, surface, width)?);
    }
    Ok(composer)
}

fn attachment_row(
    attachment: &Attachment,
    index: usize,
    surface: &ChatUiComposerSurface,
    width: u16,
) -> Result<UiNode, ChatUiActionError> {
    let id = format!("chat.composer.attachment.{index}");
    let label = label(attachment);
    let stacked = width < TARGET * 2 + GAP;
    let text_width = if stacked { width } else { width - TARGET - GAP };
    let kind = if stacked {
        UiNodeKind::Column
    } else {
        UiNodeKind::Row
    };
    let row = node::container(kind, "", &format!("{id}.row"))
        .width(UiDimension::px(width))
        .common(
            UiCommonProps::default()
                .width(UiDimension::px(width))
                .gap(UiDimension::px(GAP)),
        );
    let text =
        node::text(&label, &format!("{id}.label"), "attachment").width(UiDimension::px(text_width));
    Ok(row
        .child(text)
        .child(remove_button(&label, &id, index, surface, width)?))
}

fn remove_button(
    label: &str,
    id: &str,
    index: usize,
    surface: &ChatUiComposerSurface,
    width: u16,
) -> Result<UiNode, ChatUiActionError> {
    let action = node::action(
        UiNodeKind::Button,
        label,
        id,
        &ChatUiAction::RemoveAttachment { index },
    )?;
    Ok(node::container(UiNodeKind::Button, "×", id)
        .common(action.props().common.clone())
        .width(UiDimension::px(TARGET.min(width)))
        .height(UiDimension::px(TARGET))
        .variant(UiVariant::Outline)
        .accessibility_label(format!("{}: {label}", surface.remove_attachment_label)))
}

fn label(attachment: &Attachment) -> String {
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
