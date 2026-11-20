use super::super::composer as composer_ui;
use super::{
    ChatUiActionError, ChatUiTreeViewport, chrome, content as conversation, node, output_handoff,
};
use crate::ChatUiSurface;
use katana_ui_core::render_model::{
    UiCommonProps, UiDimension, UiEdgeInsets, UiNode, UiNodeKind, UiPosition,
};

const SPACING: u16 = 16;
mod permission;

pub(super) fn content(
    surface: &ChatUiSurface,
    open_dropdown: Option<&str>,
    viewport: &ChatUiTreeViewport<'_>,
) -> Result<UiNode, ChatUiActionError> {
    let geometry = viewport.geometry;
    let header = chrome::chrome(
        &surface.chrome,
        &surface.vendor_bar,
        open_dropdown,
        geometry.body_width,
    )?;
    let root = node::container(UiNodeKind::Column, "", "chat.root")
        .common(root_common(geometry))
        .child(
            section("chat.frame.header", header, geometry.body_width)
                .height(UiDimension::px(geometry.header_height)),
        );
    let root = append_middle(root, surface, open_dropdown, viewport)?;
    let composer = composer(surface, open_dropdown, geometry.body_width)?;
    Ok(root.child(section(
        "chat.frame.composer",
        composer,
        geometry.body_width,
    )))
}

fn append_middle(
    root: UiNode,
    surface: &ChatUiSurface,
    open_dropdown: Option<&str>,
    viewport: &ChatUiTreeViewport<'_>,
) -> Result<UiNode, ChatUiActionError> {
    Ok(match middle(surface, open_dropdown, viewport)? {
        Some(middle) => root.child(middle),
        None => root,
    })
}

fn middle(
    surface: &ChatUiSurface,
    open_dropdown: Option<&str>,
    viewport: &ChatUiTreeViewport<'_>,
) -> Result<Option<UiNode>, ChatUiActionError> {
    if surface.vendor_bar.permission_request.is_some() {
        return permission::panel(surface, viewport).map(Some);
    }
    if viewport.show_dropdown
        && let Some(id) = open_dropdown
    {
        return super::dropdown::menu(surface, id, viewport).map(Some);
    }
    if surface.history_panel.visible {
        return chrome::history(&surface.history_panel, viewport.history_row_heights)
            .map(|history| Some(history.width(UiDimension::px(viewport.geometry.body_width))));
    }
    thread(surface, viewport)
}

fn thread(
    surface: &ChatUiSurface,
    viewport: &ChatUiTreeViewport<'_>,
) -> Result<Option<UiNode>, ChatUiActionError> {
    let width = viewport.geometry.body_width;
    let heights = conversation::effective_message_heights(
        &surface.message_list.messages,
        width,
        viewport.message_heights,
    );
    let rows = conversation::thread_for_width(&surface.message_list.messages, width, &heights)?;
    let mut thread =
        node::container(UiNodeKind::Column, "", "chat.thread").width(UiDimension::px(width));
    for row in rows.children() {
        thread = thread.child(row.clone());
    }
    if !surface.output_handoff.outputs.is_empty() {
        thread = thread.child(output_handoff(surface)?);
    }
    Ok((!thread.children().is_empty()).then(|| section("chat.frame.thread", thread, width)))
}

fn composer(
    surface: &ChatUiSurface,
    open_dropdown: Option<&str>,
    width: u16,
) -> Result<UiNode, ChatUiActionError> {
    let composer = composer_ui::composer(
        &surface.composer,
        &surface.vendor_bar,
        &surface.usage,
        open_dropdown,
        width,
    )?;
    let mut common = composer.props().common.clone();
    common.position = UiPosition::Static;
    common.height = UiDimension::Auto;
    common.width = UiDimension::px(width);
    Ok(composer.common(common))
}

fn section(id: &str, child: UiNode, width: u16) -> UiNode {
    node::container(UiNodeKind::Column, "", id)
        .width(UiDimension::px(width))
        .child(child)
}

fn root_common(geometry: super::ChatFrameLayout) -> UiCommonProps {
    UiCommonProps::default()
        .width(UiDimension::px(geometry.viewport_width))
        .padding(UiEdgeInsets::axis(
            UiDimension::px(geometry.side_margin),
            UiDimension::px(SPACING),
        ))
        .gap(UiDimension::px(SPACING))
}
