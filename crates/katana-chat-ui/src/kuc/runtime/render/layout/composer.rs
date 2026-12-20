use crate::ChatUiSurface;
use crate::kuc::{composer, runtime::ChatUiRuntime, runtime::ChatUiRuntimeError, tree::body_width};
use katana_ui_core::raster_host::{UiTreeNodeHit, UiTreeRenderArea};

pub(super) fn measured_height(
    runtime: &ChatUiRuntime,
    surface: &ChatUiSurface,
    width: u32,
) -> Result<u16, ChatUiRuntimeError> {
    let hits = measured_hits(runtime, surface, width)?;
    let bottom = hits
        .iter()
        .filter(|hit| {
            matches!(
                hit.node_id.as_str(),
                "chat.composer.submit" | "chat.composer.stop"
            )
        })
        .map(|hit| hit.rect.y.saturating_add(hit.rect.height))
        .max()
        .ok_or(ChatUiRuntimeError::MissingComposerBounds)?;
    u16::try_from(bottom).map_err(|_| ChatUiRuntimeError::MissingComposerBounds)
}

fn measured_hits(
    runtime: &ChatUiRuntime,
    surface: &ChatUiSurface,
    width: u32,
) -> Result<Vec<UiTreeNodeHit>, ChatUiRuntimeError> {
    let composer = composer::composer(
        &surface.composer,
        &surface.vendor_bar,
        &surface.usage,
        runtime.open_dropdown.as_deref(),
        body_width(width),
    )?;
    Ok(runtime.renderer.document_node_hit_rects(
        &composer,
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width: usize::from(body_width(width)),
            height: usize::MAX,
            scroll_y: 0.0,
        },
    ))
}
