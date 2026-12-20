use super::{
    ChatUiRuntime, ChatUiRuntimeError, ChatUiRuntimeViewport, ChatUiSurface, FrameGeometry,
    TreeLayout,
};
use katana_ui_core::raster_host::UiTreeNodeHit;
use katana_ui_core::render_model::UiRect;

const GUTTER: u32 = 16;
const MINIMUM_THREAD_VIEWPORT: u16 = 88;

mod reveal;
pub(super) use reveal::reveal_caret;

#[derive(Default)]
pub(super) struct FlowLayout {
    pub(super) content_height: u32,
    pub(super) scroll_y: u32,
    pub(super) composer_bounds: UiRect,
    pub(super) input_hit: Option<UiTreeNodeHit>,
}

impl FlowLayout {
    pub(super) fn composer_bounds(&self) -> UiRect {
        UiRect::new(
            self.composer_bounds.x,
            self.composer_bounds
                .y
                .saturating_sub(i32::try_from(self.scroll_y).unwrap_or(i32::MAX)),
            self.composer_bounds.width,
            self.composer_bounds.height,
        )
    }
}

pub(super) fn prepare(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    layout: &mut TreeLayout,
) -> Result<(), ChatUiRuntimeError> {
    if layout.geometry.thread_height >= MINIMUM_THREAD_VIEWPORT {
        runtime.frame_scroll_y = None;
        return Ok(());
    }
    layout.flow = Some(FlowLayout::default());
    let hits = super::layout::flow_hits(runtime, surface, viewport, layout)?;
    layout.flow = Some(measured(
        runtime,
        surface,
        viewport,
        &hits,
        layout.geometry,
    )?);
    Ok(())
}

fn measured(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    hits: &[UiTreeNodeHit],
    geometry: FrameGeometry,
) -> Result<FlowLayout, ChatUiRuntimeError> {
    let input = hits
        .iter()
        .find(|hit| hit.node_id.as_str() == "chat.composer.input")
        .ok_or(ChatUiRuntimeError::MissingComposerBounds)?;
    let composer_bounds = UiRect::new(
        i32::try_from(input.rect.x).map_err(|_| missing_geometry())?,
        i32::try_from(input.rect.y).map_err(|_| missing_geometry())?,
        u32::from(geometry.body_width),
        u32::from(crate::kuc::composer::INPUT_HEIGHT),
    );
    let content_height = content_height(hits)?;
    let target = initial_target(
        runtime,
        surface,
        geometry.thread_top,
        composer_bounds,
        viewport.height,
    );
    let scroll_y = runtime
        .frame_scroll_y
        .unwrap_or(target)
        .min(content_height.saturating_sub(viewport.height));
    runtime.frame_scroll_y = Some(scroll_y);
    Ok(FlowLayout {
        content_height,
        composer_bounds,
        scroll_y,
        input_hit: Some(input.clone()),
    })
}

fn initial_target(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    panel_top: u16,
    input: UiRect,
    height: u32,
) -> u32 {
    let panel = panel_identity(runtime, surface);
    if runtime.flow_panel != panel {
        runtime.frame_scroll_y = None;
    }
    runtime.flow_panel = panel;
    let top = if runtime.flow_panel.is_some() {
        u32::from(panel_top)
    } else {
        input.y as u32
    };
    let gutter = if height >= u32::from(crate::kuc::composer::INPUT_HEIGHT) + GUTTER {
        GUTTER
    } else {
        0
    };
    top.saturating_sub(gutter)
}

fn panel_identity(runtime: &ChatUiRuntime, surface: &ChatUiSurface) -> Option<String> {
    surface
        .vendor_bar
        .permission_request
        .as_ref()
        .map(|request| format!("permission-{}", request.request_id))
        .or_else(|| runtime.open_dropdown.clone())
        .or_else(|| surface.history_panel.visible.then(|| "history".to_owned()))
}

fn content_height(hits: &[UiTreeNodeHit]) -> Result<u32, ChatUiRuntimeError> {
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
        .ok_or_else(missing_geometry)?;
    u32::try_from(bottom)
        .map(|bottom| bottom.saturating_add(GUTTER))
        .map_err(|_| missing_geometry())
}

fn missing_geometry() -> ChatUiRuntimeError {
    ChatUiRuntimeError::MissingMessageGeometry {
        message_id: "chat.root".to_owned(),
        component: "flow layout".to_owned(),
    }
}

#[cfg(test)]
#[path = "flow_tests.rs"]
mod tests;
