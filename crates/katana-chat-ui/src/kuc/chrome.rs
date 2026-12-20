use super::{ChatUiAction, ChatUiActionError, node};
use crate::{
    ChatUiActionButtonSurface, ChatUiChromeSurface, ChatUiHistoryPanelSurface,
    ChatUiVendorBarSurface,
};
use katana_ui_core::render_model::{UiDimension, UiIconProps, UiNode, UiNodeKind, UiVariant};

mod layout;

pub(super) const HEADER_ACTION_SIZE: u16 = 44;
const HISTORY_ROW_CHILDREN: usize = 3;

pub(super) fn chrome(
    surface: &ChatUiChromeSurface,
    vendor: &ChatUiVendorBarSurface,
    open_dropdown: Option<&str>,
    available_width: u16,
) -> Result<UiNode, ChatUiActionError> {
    layout::header(surface, vendor, open_dropdown, available_width)
}

fn title(surface: &ChatUiChromeSurface, width: u16) -> UiNode {
    let title = node::text(&surface.title, "chat.chrome.title", "chat-title")
        .width(UiDimension::px(width.max(1)));
    let mut text = title.props().text.clone();
    for span in &mut text.spans {
        span.style.bold = true;
    }
    title.text(text)
}

fn header_action(
    surface: &ChatUiActionButtonSurface,
    node_id: &str,
    action: ChatUiAction,
    width: u16,
) -> Result<UiNode, ChatUiActionError> {
    node::action(UiNodeKind::IconTextButton, &surface.label, node_id, &action).map(|node| {
        node.icon(UiIconProps::new(&surface.icon.svg).role(format!("surface.{node_id}")))
            .variant(UiVariant::Icon)
            .width(UiDimension::px(width))
            .height(UiDimension::px(HEADER_ACTION_SIZE))
            .disabled(!surface.enabled)
    })
}

pub(super) fn history(
    surface: &ChatUiHistoryPanelSurface,
    row_heights: &[u16],
) -> Result<UiNode, ChatUiActionError> {
    let mut panel =
        node::container(UiNodeKind::Panel, &surface.label, "chat.history").visible(surface.visible);
    if surface.sessions.is_empty() {
        panel = panel.child(node::text(
            &surface.empty_label,
            "chat.history.empty-label",
            "history-empty-label",
        ));
    }
    for (index, session) in surface.sessions.iter().enumerate() {
        panel = panel.child(history_row(
            index,
            session,
            row_heights.get(index).copied(),
        )?);
    }
    Ok(panel)
}

fn history_row(
    index: usize,
    session: &crate::ChatUiHistorySessionSurface,
    measured_height: Option<u16>,
) -> Result<UiNode, ChatUiActionError> {
    let action = ChatUiAction::SelectHistory {
        session_id: session.session_id.clone(),
    };
    let accessibility_label = format!(
        "{} {} {} {} {}",
        session.title,
        session.provider_id,
        session.provider_label,
        session.updated_at_label,
        session.preview
    );
    let mut row = node::action_with_visual_label(
        UiNodeKind::SelectionList,
        &session.title,
        "",
        &format!("chat.history.session.{index}"),
        &action,
    )?
    .accessibility_label(accessibility_label);
    if let Some(height) = measured_height {
        row = row.height(UiDimension::px(height));
    }
    for child in history_row_children(index, session) {
        row = row.child(child);
    }
    Ok(row)
}

fn history_row_children(
    index: usize,
    session: &crate::ChatUiHistorySessionSurface,
) -> [UiNode; HISTORY_ROW_CHILDREN] {
    [
        node::text(
            &session.title,
            &format!("chat.history.session.{index}.title"),
            "history-session-title",
        ),
        node::text(
            &format!("{} · {}", session.provider_label, session.updated_at_label),
            &format!("chat.history.session.{index}.meta"),
            "history-session-meta",
        ),
        node::text(
            &session.preview,
            &format!("chat.history.session.{index}.preview"),
            "history-session-preview",
        ),
    ]
}
