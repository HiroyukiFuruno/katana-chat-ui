use super::{CONTROL_GAP, ChatUiActionError, node};
use crate::{ChatUiVendorBarSurface, ChatUiVendorControlSurface};
use katana_ui_core::render_model::{
    UiCommonProps, UiDimension, UiInteractionState, UiLayoutAxis, UiNode, UiNodeKind, UiVariant,
};

mod choices;
pub(in crate::kuc) use choices::options_with_heights;

pub(super) const TARGET_HEIGHT: u16 = 44;
const MIN_TRIGGER_LABEL_WIDTH: u16 = 96;

pub(in crate::kuc) fn selector(
    surface: &ChatUiVendorBarSurface,
    open_dropdown: Option<&str>,
    available_width: u16,
) -> Result<UiNode, ChatUiActionError> {
    let id = "chat.chrome.provider-selector";
    let width = available_width.max(1);
    let trigger = trigger(&selector_label(surface, width), id, width)
        .disabled(surface.vendor_options.is_empty())
        .interaction(UiInteractionState {
            open: open_dropdown == Some(id),
            value: format!("{} ▾", surface.active_vendor_label),
            item_count: surface.vendor_options.len(),
            ..UiInteractionState::default()
        })
        .accessibility_label(format!(
            "{} {}",
            surface.vendor_selector_label, surface.active_vendor_label
        ));
    Ok(column("chat.chrome.provider", width).child(trigger).child(
        node::text(
            &surface.active_vendor_label,
            "chat.chrome.provider-selector.value",
            "provider-selected-value",
        )
        .width(UiDimension::px(width)),
    ))
}

fn selector_label(surface: &ChatUiVendorBarSurface, width: u16) -> String {
    if width >= MIN_TRIGGER_LABEL_WIDTH {
        format!("{} ▾", surface.vendor_selector_label)
    } else {
        "▾".to_owned()
    }
}

pub(in crate::kuc) fn settings(
    surface: &ChatUiVendorBarSurface,
    open_dropdown: Option<&str>,
    available_width: u16,
    measured_heights: &[u16],
) -> Result<UiNode, ChatUiActionError> {
    let width = available_width.max(1);
    let mut root = column("chat.settings.controls", width);
    for (index, control) in surface.controls.iter().enumerate() {
        let field = setting(control, index, open_dropdown, width);
        root = root.child(with_measured_height(field, measured_heights.get(index)));
    }
    Ok(root)
}

fn setting(
    control: &ChatUiVendorControlSurface,
    index: usize,
    open_dropdown: Option<&str>,
    width: u16,
) -> UiNode {
    let id = format!("chat.composer.control.{index}");
    let button = trigger("▾", &id, width)
        .interaction(UiInteractionState {
            open: open_dropdown == Some(id.as_str()),
            value: control.value.clone(),
            item_count: control.options.len(),
            ..UiInteractionState::default()
        })
        .accessibility_label(format!("{} {}", control.label, control.value))
        .disabled(!control.enabled);
    column(&format!("{id}.field"), width)
        .child(
            node::text(&control.label, &format!("{id}.label"), "setting-label")
                .width(UiDimension::px(width)),
        )
        .child(
            node::text(&control.value, &format!("{id}.value"), "setting-value")
                .width(UiDimension::px(width)),
        )
        .child(button)
}

fn trigger(label: &str, id: &str, width: u16) -> UiNode {
    node::container(UiNodeKind::Button, label, id)
        .width(UiDimension::px(width))
        .height(UiDimension::px(TARGET_HEIGHT))
        .variant(UiVariant::Outline)
}

fn column(id: &str, width: u16) -> UiNode {
    node::container(UiNodeKind::Column, "", id).common(
        UiCommonProps::default()
            .width(UiDimension::px(width))
            .layout_axis(UiLayoutAxis::Vertical)
            .gap(UiDimension::px(CONTROL_GAP)),
    )
}

fn with_measured_height(node: UiNode, height: Option<&u16>) -> UiNode {
    match height {
        Some(height) => node.height(UiDimension::px((*height).max(TARGET_HEIGHT))),
        None => node,
    }
}
