use super::super::super::{ChatUiActionError, node, vendor};
use super::super::ChatUiTreeViewport;
use super::ChatFrameLayout;
use crate::ChatUiSurface;
use katana_ui_core::render_model::{
    UiCommonProps, UiDimension, UiEdgeInsets, UiNode, UiNodeKind, UiPosition, UiScrollAreaProps,
};

const SETTINGS_TRIGGER: &str = "chat.composer.settings";
const ROW_GAP: u16 = 8;

pub(super) fn append(
    root: UiNode,
    surface: &ChatUiSurface,
    open_dropdown: Option<&str>,
    viewport: &ChatUiTreeViewport<'_>,
) -> Result<UiNode, ChatUiActionError> {
    let Some(id) = open_dropdown else {
        return Ok(root);
    };
    let scroll = node::container(UiNodeKind::ScrollArea, "", "chat.dropdown.scroll")
        .common(scroll_common(viewport.geometry))
        .scroll_area(scroll_props(viewport))
        .child(menu(surface, id, viewport)?);
    Ok(root.child(scroll))
}

pub(super) fn menu(
    surface: &ChatUiSurface,
    id: &str,
    viewport: &ChatUiTreeViewport<'_>,
) -> Result<UiNode, ChatUiActionError> {
    let layout = viewport.geometry;
    let rows = if id == SETTINGS_TRIGGER {
        vendor::settings(
            &surface.vendor_bar,
            Some(id),
            layout.body_width,
            viewport.dropdown_row_heights,
        )?
        .children()
        .to_vec()
    } else {
        vendor::options_with_heights(
            &surface.vendor_bar,
            id,
            layout.body_width,
            viewport.dropdown_row_heights,
        )?
    };
    let mut menu = node::container(UiNodeKind::Column, "", "chat.dropdown.menu").common(
        UiCommonProps::default()
            .width(UiDimension::px(layout.body_width))
            .gap(UiDimension::px(ROW_GAP)),
    );
    for row in rows {
        menu = menu.child(row);
    }
    Ok(menu)
}

fn scroll_common(layout: ChatFrameLayout) -> UiCommonProps {
    UiCommonProps::default()
        .width(UiDimension::px(layout.body_width))
        .height(UiDimension::px(layout.thread_height))
        .position(UiPosition::Absolute)
        .margin(UiEdgeInsets {
            top: UiDimension::px(layout.thread_top),
            right: UiDimension::px(0),
            bottom: UiDimension::px(0),
            left: UiDimension::px(layout.side_margin),
        })
}

fn scroll_props(viewport: &ChatUiTreeViewport<'_>) -> UiScrollAreaProps {
    let layout = viewport.geometry;
    let height = u32::from(layout.thread_height);
    let content_height = viewport.dropdown_content_height.max(height);
    UiScrollAreaProps {
        viewport_width: u32::from(layout.body_width),
        viewport_height: height,
        content_width: u32::from(layout.body_width),
        content_height,
        offset_y: viewport
            .dropdown_scroll_y
            .min(content_height.saturating_sub(height)),
        ..UiScrollAreaProps::default()
    }
}
