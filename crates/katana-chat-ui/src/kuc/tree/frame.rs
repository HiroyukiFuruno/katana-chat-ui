use super::{
    ChatUiActionError, ChatUiTree, ChatUiTreeViewport, chrome, composer, content, node,
    output_handoff,
};
use crate::ChatUiSurface;
use katana_ui_core::render_model::{
    UiCommonProps, UiDimension, UiEdgeInsets, UiNode, UiNodeKind, UiPosition, UiTree,
};

mod dropdown;
mod flow;
mod geometry;
mod outer;
mod overlays;
mod thread;

use geometry::FrameGeometry as ChatFrameLayout;
pub(in crate::kuc) use geometry::{FrameGeometry, body_width};
use overlays::{append_history_overlay, append_permission_overlay};
use thread::thread;

pub(super) fn build(
    surface: &ChatUiSurface,
    open_dropdown: Option<&str>,
    viewport: ChatUiTreeViewport<'_>,
) -> Result<ChatUiTree, ChatUiActionError> {
    let layout = viewport.geometry;
    let root = if viewport.flow.is_some() {
        outer::wrap(flow::content(surface, open_dropdown, &viewport)?, &viewport)
    } else {
        frame_root(surface, open_dropdown, viewport, layout)?
    };
    Ok(ChatUiTree {
        source: surface.clone(),
        tree: UiTree::new(root),
    })
}

fn frame_root(
    surface: &ChatUiSurface,
    open_dropdown: Option<&str>,
    viewport: ChatUiTreeViewport<'_>,
    layout: ChatFrameLayout,
) -> Result<UiNode, ChatUiActionError> {
    let mut root = node::container(UiNodeKind::Stack, "", "chat.root")
        .common(root_common(layout))
        .child(header(surface, open_dropdown, layout)?);
    if !viewport.hide_thread {
        root = root.child(thread(
            surface,
            layout,
            viewport.scroll_y,
            viewport.message_heights,
        )?);
    }
    root = root.child(composer(surface, open_dropdown, layout)?);
    if !viewport.show_dropdown || open_dropdown.is_none() {
        root = append_history_overlay(root, surface, &viewport, layout)?;
    }
    if viewport.show_dropdown {
        root = dropdown::append(root, surface, open_dropdown, &viewport)?;
    }
    append_permission_overlay(root, surface, viewport, layout)
}

fn header(
    surface: &ChatUiSurface,
    open_dropdown: Option<&str>,
    layout: ChatFrameLayout,
) -> Result<UiNode, ChatUiActionError> {
    chrome::chrome(
        &surface.chrome,
        &surface.vendor_bar,
        open_dropdown,
        layout.body_width,
    )
    .map(|node| {
        positioned(
            node,
            "chat.frame.header",
            layout,
            layout.header_top,
            layout.header_height,
        )
    })
}

fn composer(
    surface: &ChatUiSurface,
    open_dropdown: Option<&str>,
    layout: ChatFrameLayout,
) -> Result<UiNode, ChatUiActionError> {
    composer::composer(
        &surface.composer,
        &surface.vendor_bar,
        &surface.usage,
        open_dropdown,
        layout.body_width,
    )
    .map(|node| {
        positioned(
            node,
            "chat.frame.composer",
            layout,
            layout.composer_top(),
            layout.composer_height,
        )
    })
}

fn root_common(layout: ChatFrameLayout) -> UiCommonProps {
    UiCommonProps::default()
        .width(UiDimension::px(layout.viewport_width))
        .height(UiDimension::px(layout.viewport_height))
}

fn positioned(
    node: UiNode,
    node_id: &str,
    layout: ChatFrameLayout,
    top: u16,
    height: u16,
) -> UiNode {
    node::container(UiNodeKind::Stack, "", node_id)
        .common(
            UiCommonProps::default()
                .width(UiDimension::px(layout.body_width))
                .height(UiDimension::px(height))
                .position(UiPosition::Absolute)
                .margin(UiEdgeInsets {
                    top: UiDimension::px(top),
                    right: UiDimension::px(0),
                    bottom: UiDimension::px(0),
                    left: UiDimension::px(layout.side_margin),
                }),
        )
        .child(node)
}
