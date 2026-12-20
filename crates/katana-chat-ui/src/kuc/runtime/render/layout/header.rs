use crate::ChatUiSurface;
use crate::kuc::chrome;
use crate::kuc::runtime::state::ChatUiRuntime;
use crate::kuc::runtime::types::ChatUiRuntimeError;
use crate::kuc::tree::body_width;
use katana_ui_core::raster_host::UiTreeRenderArea;

pub(super) fn measured_height(
    runtime: &ChatUiRuntime,
    surface: &ChatUiSurface,
    width: u32,
) -> Result<u16, ChatUiRuntimeError> {
    let header = chrome::chrome(
        &surface.chrome,
        &surface.vendor_bar,
        runtime.open_dropdown.as_deref(),
        body_width(width),
    )?;
    let measured = runtime.renderer.document_node_hit_rects(
        &header,
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width: usize::from(body_width(width)),
            height: usize::MAX,
            scroll_y: 0.0,
        },
    );
    let bottom = measured
        .iter()
        .map(|hit| hit.rect.y.saturating_add(hit.rect.height))
        .max()
        .ok_or_else(missing_header_geometry)?;
    u16::try_from(bottom.max(usize::from(chrome::HEADER_ACTION_SIZE)))
        .map_err(|_| missing_header_geometry())
}

fn missing_header_geometry() -> ChatUiRuntimeError {
    ChatUiRuntimeError::MissingMessageGeometry {
        message_id: "header".to_owned(),
        component: "measured header bounds".to_owned(),
    }
}
