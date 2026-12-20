use super::super::composer;
use super::ChatUiRuntimeError;
use super::{ChatUiRuntime, ChatUiRuntimeViewport, FrameGeometry, render_area};
use katana_ui_core::raster_host::{Canvas, UiTreeNodeHit};
use katana_ui_core::render_model::{UiRect, UiTree};

const COMPOSER_NODE_ID: &str = "chat.composer.input";

pub(super) fn composer_bounds(
    hits: &mut Vec<UiTreeNodeHit>,
    bounds: UiRect,
    canvas: &Canvas,
    source_hit: Option<UiTreeNodeHit>,
) -> Result<UiRect, ChatUiRuntimeError> {
    let visible = composer::visible_bounds(bounds, canvas);
    ensure_visible_hit(hits, visible, source_hit)?;
    let Some(hit) = hits
        .iter_mut()
        .find(|hit| hit.node_id.as_str() == COMPOSER_NODE_ID)
    else {
        if visible.width == 0 || visible.height == 0 {
            return Ok(bounds);
        }
        return Err(ChatUiRuntimeError::MissingComposerBounds);
    };
    /* WHY: KUCの汎用TextArea寸法ではなく、上書き描画するTextSurfaceと同じ可視領域で入力を判定する。 */
    hit.rect.x = usize::try_from(visible.x).unwrap_or(0);
    hit.rect.y = usize::try_from(visible.y).unwrap_or(0);
    hit.rect.width = visible.width as usize;
    hit.rect.height = visible.height as usize;
    Ok(bounds)
}

fn ensure_visible_hit(
    hits: &mut Vec<UiTreeNodeHit>,
    visible: UiRect,
    source_hit: Option<UiTreeNodeHit>,
) -> Result<(), ChatUiRuntimeError> {
    if visible.width > 0
        && visible.height > 0
        && !hits
            .iter()
            .any(|hit| hit.node_id.as_str() == COMPOSER_NODE_ID)
    {
        hits.push(source_hit.ok_or(ChatUiRuntimeError::MissingComposerBounds)?);
    }
    Ok(())
}

#[cfg(test)]
#[path = "input_bounds_tests.rs"]
mod tests;

pub(super) fn normal_input(
    runtime: &ChatUiRuntime,
    tree: &UiTree,
    viewport: ChatUiRuntimeViewport,
    geometry: FrameGeometry,
) -> Result<(UiRect, Option<UiTreeNodeHit>), ChatUiRuntimeError> {
    let mut area = render_area(runtime, viewport);
    area.height = usize::MAX;
    let hit = runtime
        .renderer
        .document_node_hit_rects(tree.root(), area)
        .into_iter()
        .find(|hit| hit.node_id.as_str() == "chat.composer.input")
        .ok_or(ChatUiRuntimeError::MissingComposerBounds)?;
    let mut bounds = geometry.composer_input_bounds();
    bounds.x = i32::try_from(hit.rect.x).map_err(|_| ChatUiRuntimeError::MissingComposerBounds)?;
    bounds.y = i32::try_from(hit.rect.y).map_err(|_| ChatUiRuntimeError::MissingComposerBounds)?;
    Ok((bounds, Some(hit)))
}
