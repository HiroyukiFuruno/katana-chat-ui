use super::{CONTROL_GAP, ChatUiActionError, TARGET_HEIGHT, column, node, with_measured_height};
use crate::ChatUiVendorBarSurface;
use katana_ui_core::render_model::{
    UiCommonProps, UiDimension, UiLayoutAxis, UiNode, UiNodeKind, UiVariant,
};

const MIN_ROW_WIDTH: u16 = TARGET_HEIGHT * 2 + CONTROL_GAP;

pub(in crate::kuc) fn options_with_heights(
    surface: &ChatUiVendorBarSurface,
    dropdown_id: &str,
    width: u16,
    measured_heights: &[u16],
) -> Result<Vec<UiNode>, ChatUiActionError> {
    Ok(
        super::super::dropdown::options(surface, dropdown_id, width)?
            .into_iter()
            .enumerate()
            .map(|(index, option)| {
                with_measured_height(option_row(option, width), measured_heights.get(index))
            })
            .collect(),
    )
}

fn option_row(option: UiNode, available_width: u16) -> UiNode {
    let width = available_width.max(1);
    let stacked = width < MIN_ROW_WIDTH;
    let text_width = if stacked {
        width
    } else {
        width - TARGET_HEIGHT - CONTROL_GAP
    };
    let id = option.id().as_str();
    let row = option_container(id, width, stacked);
    row.child(
        node::text(
            &option.props().label,
            &format!("{id}.label"),
            "selection-option",
        )
        .width(UiDimension::px(text_width)),
    )
    .child(option_button(&option, width))
}

fn option_button(option: &UiNode, width: u16) -> UiNode {
    let id = option.id().as_str();
    node::container(UiNodeKind::Button, "›", id)
        .common(
            option
                .props()
                .common
                .clone()
                .width(UiDimension::px(TARGET_HEIGHT.min(width)))
                .height(UiDimension::px(TARGET_HEIGHT)),
        )
        .accessibility_label(&option.props().label)
        .variant(UiVariant::Outline)
        .disabled(option.props().disabled)
}

fn option_container(id: &str, width: u16, stacked: bool) -> UiNode {
    if stacked {
        column(&format!("{id}.row"), width)
    } else {
        node::container(UiNodeKind::Row, "", &format!("{id}.row")).common(
            UiCommonProps::default()
                .width(UiDimension::px(width))
                .layout_axis(UiLayoutAxis::Horizontal)
                .gap(UiDimension::px(CONTROL_GAP)),
        )
    }
}
