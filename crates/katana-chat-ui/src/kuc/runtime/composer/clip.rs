use super::super::super::types::ChatUiRuntimeError;
use katana_ui_core::raster_host::{Canvas, CanvasBlitRequest};
use katana_ui_core::render_model::UiRect;

pub(in crate::kuc::runtime) fn visible_bounds(bounds: UiRect, canvas: &Canvas) -> UiRect {
    intersect(bounds, canvas.logical_width(), canvas.logical_height())
}

pub(super) fn local_rect(canvas: &Canvas, rect: UiRect, origin_y: i32) -> Option<UiRect> {
    let rect = UiRect::new(
        rect.x,
        rect.y.saturating_sub(origin_y),
        rect.width,
        rect.height,
    );
    let visible = visible_bounds(rect, canvas);
    (visible.width > 0 && visible.height > 0).then_some(visible)
}

pub(super) fn paint(
    canvas: &mut Canvas,
    bounds: UiRect,
    background: u32,
    paint: impl FnOnce(&mut Canvas, UiRect) -> Result<(), ChatUiRuntimeError>,
) -> Result<(), ChatUiRuntimeError> {
    let visible = visible_bounds(bounds, canvas);
    if visible.width == 0 || visible.height == 0 {
        return Ok(());
    }
    let source_top = visible.y.saturating_sub(bounds.y) as usize;
    let mut local = underlay(canvas, bounds, visible, source_top, background);
    paint(
        &mut local,
        UiRect::new(bounds.x, 0, bounds.width, bounds.height),
    )?;
    canvas.blit_canvas(
        &local,
        transfer(
            visible.y as usize,
            source_top,
            visible.height as usize,
            &local,
        ),
    );
    Ok(())
}

fn underlay(
    canvas: &Canvas,
    bounds: UiRect,
    visible: UiRect,
    source_top: usize,
    background: u32,
) -> Canvas {
    let mut local = Canvas::new_scaled(
        canvas.logical_width(),
        bounds.height as usize,
        canvas.scale_factor(),
        background,
    );
    local.blit_canvas(
        canvas,
        transfer(
            source_top,
            visible.y as usize,
            visible.height as usize,
            canvas,
        ),
    );
    local
}

fn transfer(dest_y: usize, source_top: usize, height: usize, source: &Canvas) -> CanvasBlitRequest {
    CanvasBlitRequest {
        dest_x: 0,
        dest_y,
        width: source.logical_width(),
        height,
        /* WHY: 公開Canvasのsource_yは物理行なので、論理clip量を同じscaleで変換する。 */
        source_y: (source_top as f64 * f64::from(source.scale_factor())).round() as usize,
    }
}

fn intersect(bounds: UiRect, width: usize, height: usize) -> UiRect {
    let right = i64::from(bounds.x).saturating_add(i64::from(bounds.width));
    let bottom = i64::from(bounds.y).saturating_add(i64::from(bounds.height));
    let viewport_right = i64::try_from(width).unwrap_or(i64::MAX);
    let viewport_bottom = i64::try_from(height).unwrap_or(i64::MAX);
    let left = i64::from(bounds.x).clamp(0, viewport_right);
    let top = i64::from(bounds.y).clamp(0, viewport_bottom);
    UiRect::new(
        left as i32,
        top as i32,
        right.min(viewport_right).saturating_sub(left).max(0) as u32,
        bottom.min(viewport_bottom).saturating_sub(top).max(0) as u32,
    )
}

#[cfg(test)]
#[path = "clip/tests.rs"]
mod tests;
