use super::{ChatUiRuntime, ChatUiRuntimeError, ChatUiSurface};
use crate::kuc::vendor;
use katana_ui_core::raster_host::UiTreeRenderArea;
use katana_ui_core::render_model::UiNode;

pub(super) const SETTINGS_TRIGGER: &str = "chat.composer.settings";
const ROW_GAP: u16 = 8;
const MINIMUM_ROW_HEIGHT: u16 = 44;

#[derive(Default)]
pub(super) struct SelectionLayout {
    pub(super) content_height: u32,
    pub(super) row_heights: Vec<u16>,
}

pub(super) fn synchronize(runtime: &mut ChatUiRuntime, surface: &ChatUiSurface) {
    let Some(id) = runtime.open_dropdown.as_deref() else {
        return;
    };
    let valid = if id == SETTINGS_TRIGGER {
        !surface.vendor_bar.controls.is_empty()
    } else if id == "chat.chrome.provider-selector" {
        !surface.vendor_bar.vendor_options.is_empty()
    } else {
        id.strip_prefix("chat.composer.control.")
            .and_then(|index| index.parse::<usize>().ok())
            .and_then(|index| surface.vendor_bar.controls.get(index))
            .is_some_and(|control| control.enabled && !control.options.is_empty())
    };
    if !valid {
        runtime.open_dropdown = None;
        runtime.dropdown_scroll_y = 0;
    }
}

pub(super) fn measure(
    runtime: &ChatUiRuntime,
    surface: &ChatUiSurface,
    width: u16,
) -> Result<SelectionLayout, ChatUiRuntimeError> {
    let Some(id) = runtime.open_dropdown.as_deref() else {
        return Ok(SelectionLayout::default());
    };
    let rows = rows(surface, id, width, &[])?;
    let row_heights = rows
        .iter()
        .map(|row| measure_row(runtime, row, width))
        .collect::<Result<Vec<_>, _>>()?;
    let gaps = u32::try_from(row_heights.len().saturating_sub(1))
        .unwrap_or(u32::MAX)
        .saturating_mul(u32::from(ROW_GAP));
    let content_height = row_heights
        .iter()
        .fold(gaps, |height, row| height.saturating_add(u32::from(*row)));
    Ok(SelectionLayout {
        content_height,
        row_heights,
    })
}

fn rows(
    surface: &ChatUiSurface,
    id: &str,
    width: u16,
    heights: &[u16],
) -> Result<Vec<UiNode>, crate::ChatUiActionError> {
    if id == SETTINGS_TRIGGER {
        return vendor::settings(&surface.vendor_bar, Some(id), width, heights)
            .map(|root| root.children().to_vec());
    }
    vendor::options_with_heights(&surface.vendor_bar, id, width, heights)
}

fn measure_row(
    runtime: &ChatUiRuntime,
    row: &UiNode,
    width: u16,
) -> Result<u16, ChatUiRuntimeError> {
    let hits = runtime.renderer.document_node_hit_rects(
        row,
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width: usize::from(width.max(1)),
            height: usize::MAX,
            scroll_y: 0.0,
        },
    );
    let bottom = hits
        .iter()
        .map(|hit| hit.rect.y.saturating_add(hit.rect.height))
        .max()
        .ok_or_else(|| missing_geometry(row))?;
    u16::try_from(bottom.max(usize::from(MINIMUM_ROW_HEIGHT))).map_err(|_| missing_geometry(row))
}

fn missing_geometry(row: &UiNode) -> ChatUiRuntimeError {
    ChatUiRuntimeError::MissingMessageGeometry {
        message_id: row.id().as_str().to_owned(),
        component: "selection row".to_owned(),
    }
}

#[cfg(test)]
#[path = "selection_tests.rs"]
mod tests;
