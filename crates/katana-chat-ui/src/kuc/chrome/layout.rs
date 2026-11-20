use super::{ChatUiAction, ChatUiActionError, HEADER_ACTION_SIZE, header_action, node, title};
use crate::{ChatUiChromeSurface, ChatUiVendorBarSurface};
use katana_ui_core::render_model::{UiCommonProps, UiDimension, UiNode, UiNodeKind, UiOverflow};

const GAP: u16 = 8;
const PROVIDER_WIDTH: u16 = 160;
const MIN_TITLE_WIDTH: u16 = 120;

pub(super) fn header(
    surface: &ChatUiChromeSurface,
    vendor: &ChatUiVendorBarSurface,
    open_dropdown: Option<&str>,
    width: u16,
) -> Result<UiNode, ChatUiActionError> {
    let width = width.max(1);
    let actions = actions(surface, width)?;
    let actions_width = action_group_width(width);
    let reserved = PROVIDER_WIDTH + actions_width + GAP * 2;
    if width >= reserved.saturating_add(MIN_TITLE_WIDTH) {
        return Ok(container(UiNodeKind::Row, "chat.chrome", width)
            .child(super::super::vendor::selector(
                vendor,
                open_dropdown,
                PROVIDER_WIDTH,
            )?)
            .child(title(surface, width - reserved))
            .child(actions));
    }
    let controls = compact_controls(vendor, open_dropdown, width, actions, actions_width)?;
    Ok(container(UiNodeKind::Column, "chat.chrome", width)
        .child(title(surface, width))
        .child(controls))
}

fn compact_controls(
    vendor: &ChatUiVendorBarSurface,
    open_dropdown: Option<&str>,
    width: u16,
    actions: UiNode,
    actions_width: u16,
) -> Result<UiNode, ChatUiActionError> {
    let horizontal = width >= actions_width.saturating_add(GAP + HEADER_ACTION_SIZE);
    let provider_width = if horizontal {
        width.saturating_sub(actions_width + GAP)
    } else {
        width
    };
    let kind = if horizontal {
        UiNodeKind::Row
    } else {
        UiNodeKind::Column
    };
    Ok(container(kind, "chat.chrome.controls", width)
        .child(super::super::vendor::selector(
            vendor,
            open_dropdown,
            provider_width,
        )?)
        .child(actions))
}

fn actions(surface: &ChatUiChromeSurface, width: u16) -> Result<UiNode, ChatUiActionError> {
    let horizontal = width >= HEADER_ACTION_SIZE * 2 + GAP;
    let kind = if horizontal {
        UiNodeKind::Row
    } else {
        UiNodeKind::Column
    };
    let action_width = HEADER_ACTION_SIZE.min(width);
    Ok(
        container(kind, "chat.chrome.actions", action_group_width(width))
            .child(header_action(
                &surface.new_chat,
                "chat.chrome.new-chat",
                ChatUiAction::NewChat,
                action_width,
            )?)
            .child(header_action(
                &surface.history,
                "chat.chrome.history",
                ChatUiAction::ToggleHistory,
                action_width,
            )?),
    )
}

fn action_group_width(width: u16) -> u16 {
    if width >= HEADER_ACTION_SIZE * 2 + GAP {
        HEADER_ACTION_SIZE * 2 + GAP
    } else {
        HEADER_ACTION_SIZE.min(width)
    }
}

fn container(kind: UiNodeKind, id: &str, width: u16) -> UiNode {
    node::container(kind, "", id).common(
        UiCommonProps::default()
            .width(UiDimension::px(width))
            .gap(UiDimension::px(GAP))
            .overflow(UiOverflow::Hidden),
    )
}
