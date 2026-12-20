use super::super::{ChatUiActionError, node};
use crate::{ChatUiComposerSurface, ChatUiUsageSurface, ChatUiVendorBarSurface};
use katana_ui_core::render_model::{
    UiCommonProps, UiDimension, UiEdgeInsets, UiNode, UiNodeKind, UiOverflow, UiPosition,
};

mod action;
mod settings;

#[cfg(test)]
#[path = "footer/tests.rs"]
mod tests;

const ACTION_WIDTH: u16 = 96;
const ACTION_HEIGHT: u16 = 44;
/* WHY: Usageを別行へ移しても既存の操作ラベルとcompact切替を維持する。 */
const MIN_LABELLED_ACTION_WIDTH: u16 = 132;
const FOOTER_GAP: u16 = 4;

pub(super) fn footer(
    surface: &ChatUiComposerSurface,
    vendor: &ChatUiVendorBarSurface,
    open_dropdown: Option<&str>,
    available_width: u16,
) -> Result<UiNode, ChatUiActionError> {
    let mut footer = node::container(UiNodeKind::Column, "", "chat.composer.footer").common(
        UiCommonProps::default()
            .width(UiDimension::px(available_width.max(1)))
            .gap(UiDimension::px(FOOTER_GAP)),
    );
    if !vendor.controls.is_empty() {
        footer = footer.child(settings::trigger(vendor, open_dropdown, available_width));
    }
    Ok(footer.child(action_row(surface, available_width)?))
}

pub(super) fn height(control_count: usize, _available_width: u16) -> u16 {
    let settings_height = if control_count == 0 {
        0
    } else {
        settings::HEIGHT
    };
    settings_height
        .saturating_add(FOOTER_GAP)
        .saturating_add(ACTION_HEIGHT)
}

fn action_row(
    surface: &ChatUiComposerSurface,
    available_width: u16,
) -> Result<UiNode, ChatUiActionError> {
    let action_width = action_width(available_width);
    let row = node::container(UiNodeKind::Stack, "", "chat.composer.actions").common(
        UiCommonProps::default()
            .width(UiDimension::px(available_width))
            .height(UiDimension::px(ACTION_HEIGHT))
            .overflow(UiOverflow::Hidden),
    );
    Ok(row.child(at_x(
        action::primary_action(surface, action_width)?,
        trailing_left(available_width, action_width),
    )))
}

fn action_width(available_width: u16) -> u16 {
    if available_width >= MIN_LABELLED_ACTION_WIDTH {
        ACTION_WIDTH
    } else {
        ACTION_HEIGHT.min(available_width)
    }
}

fn at_x(node: UiNode, left: u16) -> UiNode {
    node.position(UiPosition::Absolute).margin(insets(left, 0))
}

fn trailing_left(available_width: u16, occupied_width: u16) -> u16 {
    available_width.saturating_sub(occupied_width)
}

fn insets(left: u16, right: u16) -> UiEdgeInsets {
    UiEdgeInsets {
        top: UiDimension::px(0),
        right: UiDimension::px(right),
        bottom: UiDimension::px(0),
        left: UiDimension::px(left),
    }
}

pub(super) fn usage(surface: &ChatUiUsageSurface) -> UiNode {
    let label = format!(
        "{} / {} ({}%) {} {}",
        surface.used_tokens,
        surface.max_tokens,
        surface.context_percentage,
        surface.context_status,
        surface.account_label
    );
    node::text(&label, "chat.composer.usage", "context-usage")
        .accessibility_label(&label)
        .progress(true, surface.context_percentage)
        .margin(UiEdgeInsets {
            bottom: UiDimension::px(FOOTER_GAP),
            ..UiEdgeInsets::default()
        })
}
