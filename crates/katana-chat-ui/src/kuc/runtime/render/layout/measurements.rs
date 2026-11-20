use super::super::{
    ChatUiRuntime, ChatUiRuntimeError, ChatUiRuntimeViewport, ChatUiSurface, FrameGeometry,
    TreeLayout, history, selection, surface_width,
};
use katana_ui_core::raster_host::UiTreeRenderArea;

pub(in crate::kuc::runtime::render) fn flow_hits(
    runtime: &ChatUiRuntime,
    surface: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    layout: &TreeLayout,
) -> Result<Vec<katana_ui_core::raster_host::UiTreeNodeHit>, ChatUiRuntimeError> {
    let tree = super::super::build_tree(
        runtime,
        surface,
        viewport,
        layout,
        super::super::TreeBuildState {
            show_dropdown: true,
            scroll_y: 0,
            message_heights: &layout.message_heights,
            history_row_heights: &layout.history_row_heights,
            hide_thread: surface.history_panel.visible || runtime.open_dropdown.is_some(),
        },
    )?;
    Ok(runtime.renderer.document_node_hit_rects(
        tree.tree().root(),
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width: viewport.width as usize,
            height: usize::MAX,
            scroll_y: 0.0,
        },
    ))
}

pub(super) fn initial_layout(
    runtime: &ChatUiRuntime,
    surface: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
) -> Result<TreeLayout, ChatUiRuntimeError> {
    let (history_content_height, history_row_heights) =
        history::history_layout(runtime, surface, viewport.width)?;
    Ok(TreeLayout {
        flow: None,
        selection: selection::measure(runtime, surface, surface_width(viewport.width))?,
        geometry: FrameGeometry::from_viewport(
            viewport.width,
            viewport.height,
            surface.vendor_bar.controls.len(),
            super::header::measured_height(runtime, surface, viewport.width)?,
        )
        .with_composer_height(
            viewport.height,
            super::composer::measured_height(runtime, surface, viewport.width)?,
        ),
        history_content_height,
        history_row_heights,
        permission_content_height: permission_content_height(runtime, surface, viewport.width),
        message_heights: Vec::new(),
    })
}

fn permission_content_height(runtime: &ChatUiRuntime, surface: &ChatUiSurface, width: u32) -> u32 {
    let Some(request) = &surface.vendor_bar.permission_request else {
        return 0;
    };
    let details_width = surface_width(width)
        .saturating_sub(crate::kuc::permission::PANEL_HORIZONTAL_INSET)
        .max(1);
    let context = crate::kuc::permission::context_node(request, details_width);
    let measured = runtime.renderer.document_node_hit_rects(
        &context,
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width: usize::from(details_width),
            height: usize::MAX,
            scroll_y: 0.0,
        },
    );
    measured
        .iter()
        .filter(|hit| crate::kuc::permission::is_context_leaf_id(hit.node_id.as_str()))
        .map(|hit| {
            u32::try_from(hit.rect.y)
                .unwrap_or(u32::MAX)
                .saturating_add(u32::try_from(hit.rect.height).unwrap_or(u32::MAX))
        })
        .max()
        .unwrap_or(0)
}
