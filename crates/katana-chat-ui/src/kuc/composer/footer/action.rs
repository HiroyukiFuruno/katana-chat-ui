use super::{ACTION_HEIGHT, ACTION_WIDTH};
use crate::kuc::{ChatUiAction, ChatUiActionError, node};
use crate::{ChatUiActionButtonSurface, ChatUiComposerSurface};
use katana_ui_core::render_model::{UiDimension, UiIconProps, UiNode, UiNodeKind, UiVariant};

pub(super) fn primary_action(
    surface: &ChatUiComposerSurface,
    width: u16,
) -> Result<UiNode, ChatUiActionError> {
    if surface.stop_enabled {
        return action_button(
            &surface.stop,
            "chat.composer.stop",
            ChatUiAction::Stop,
            surface.stop.enabled,
            width,
            UiVariant::Outline,
        );
    }
    action_button(
        &surface.send,
        "chat.composer.submit",
        ChatUiAction::Submit,
        surface.send_available && surface.send_enabled && surface.send.enabled,
        width,
        UiVariant::Filled,
    )
}

fn action_button(
    surface: &ChatUiActionButtonSurface,
    node_id: &str,
    action: ChatUiAction,
    enabled: bool,
    width: u16,
    variant: UiVariant,
) -> Result<UiNode, ChatUiActionError> {
    let compact = width < ACTION_WIDTH;
    let kind = if compact {
        UiNodeKind::IconTextButton
    } else {
        UiNodeKind::Button
    };
    node::action(kind, &surface.label, node_id, &action).map(|node| {
        node.icon(UiIconProps::new(&surface.icon.svg).role(format!("surface.{node_id}")))
            .accessibility_label(&surface.label)
            .variant(if compact {
                UiVariant::Icon
            } else if !enabled {
                UiVariant::Outline
            } else {
                variant
            })
            .width(UiDimension::px(width))
            .height(UiDimension::px(ACTION_HEIGHT))
            .disabled(!enabled)
    })
}
