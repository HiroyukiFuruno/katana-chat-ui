use super::super::super::node;
use crate::ChatUiVendorBarSurface;
use katana_ui_core::render_model::{
    UiDimension, UiInteractionState, UiNode, UiNodeKind, UiVariant,
};

pub(super) const ID: &str = "chat.composer.settings";
pub(super) const HEIGHT: u16 = 44;
const WIDTH: u16 = 96;
const LABEL: &str = "実行設定";

pub(super) fn trigger(
    vendor: &ChatUiVendorBarSurface,
    open_dropdown: Option<&str>,
    width: u16,
) -> UiNode {
    let labels = vendor
        .controls
        .iter()
        .map(|control| format!("{}: {}", control.label, control.value))
        .collect::<Vec<_>>()
        .join(" · ");
    let label = if width >= WIDTH { LABEL } else { "⋯" };
    node::container(UiNodeKind::Button, label, ID)
        .width(UiDimension::px(width.clamp(1, WIDTH)))
        .height(UiDimension::px(HEIGHT))
        .variant(UiVariant::Outline)
        .accessibility_label(format!("{LABEL} · {labels}"))
        .interaction(UiInteractionState {
            open: open_dropdown == Some(ID),
            item_count: vendor.controls.len(),
            ..UiInteractionState::default()
        })
}
