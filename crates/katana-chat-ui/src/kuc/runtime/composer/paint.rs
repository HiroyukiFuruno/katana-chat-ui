use super::super::super::state::{ChatUiRuntime, Rgba, pack_rgb};
use super::super::super::types::{ChatUiRuntimeError, ChatUiRuntimeViewport};
use super::super::text;
use super::clip;
use katana_ui_core::raster_host::Canvas;
use katana_ui_core::render_model::UiRect;
use katana_ui_core::text_surface::TextSurfaceFrameRecord;

const SELECTION_ALPHA: u8 = 96;
const BACKGROUND_CORNER_RADIUS: usize = 8;

pub(super) fn background(canvas: &mut Canvas, bounds: UiRect, color: u32) {
    canvas.fill_round_rect(
        rect_x(bounds),
        rect_y(bounds),
        bounds.width as usize,
        bounds.height as usize,
        BACKGROUND_CORNER_RADIUS,
        color,
    );
}

pub(super) fn content(
    runtime: &mut ChatUiRuntime,
    canvas: &mut Canvas,
    bounds: UiRect,
    viewport: ChatUiRuntimeViewport,
    placeholder: &str,
    frame: &TextSurfaceFrameRecord,
    origin_y: i32,
) -> Result<(), ChatUiRuntimeError> {
    paint_selection(canvas, frame, runtime.composer_selection, origin_y);
    text::paint(runtime, canvas, bounds, viewport, placeholder)?;
    paint_preedit_underline(canvas, frame, runtime.composer_text, origin_y);
    paint_caret(canvas, frame, runtime.composer_text, origin_y);
    Ok(())
}

fn paint_selection(canvas: &mut Canvas, frame: &TextSurfaceFrameRecord, color: u32, origin_y: i32) {
    for rect in &frame.selection.rects {
        let Some(rect) = clip::local_rect(canvas, *rect, origin_y) else {
            continue;
        };
        canvas.blend_rect(
            rect_x(rect),
            rect_y(rect),
            rect.width as usize,
            rect.height as usize,
            color,
            SELECTION_ALPHA,
        );
    }
}

fn paint_caret(canvas: &mut Canvas, frame: &TextSurfaceFrameRecord, color: Rgba, origin_y: i32) {
    let caret = frame
        .preedit
        .as_ref()
        .map_or(frame.selection.caret, |preedit| preedit.caret);
    let Some(caret) = clip::local_rect(canvas, caret, origin_y) else {
        return;
    };
    canvas.fill_rect(
        rect_x(caret),
        rect_y(caret),
        caret.width.max(1) as usize,
        caret.height.max(1) as usize,
        pack_rgb(color),
    );
}

fn paint_preedit_underline(
    canvas: &mut Canvas,
    frame: &TextSurfaceFrameRecord,
    color: Rgba,
    origin_y: i32,
) {
    let Some(preedit) = &frame.preedit else {
        return;
    };
    for rect in &preedit.rects {
        let underline = UiRect::new(
            rect.x,
            rect.y
                .saturating_add_unsigned(rect.height.saturating_sub(1)),
            rect.width,
            1,
        );
        let Some(rect) = clip::local_rect(canvas, underline, origin_y) else {
            continue;
        };
        canvas.fill_rect(
            rect_x(rect),
            rect_y(rect),
            rect.width.max(1) as usize,
            1,
            pack_rgb(color),
        );
    }
}

fn rect_x(rect: UiRect) -> usize {
    usize::try_from(rect.x).unwrap_or(0)
}

fn rect_y(rect: UiRect) -> usize {
    usize::try_from(rect.y).unwrap_or(0)
}

#[cfg(test)]
mod tests {
    use super::{Canvas, ChatUiRuntime, ChatUiRuntimeViewport, paint_selection};
    use crate::kuc::{ChatUiRuntimeInput, ChatUiRuntimeKey};
    use katana_ui_core::text_surface::TextSurfaceAction;

    #[test]
    fn selection_outside_the_paint_strip_leaves_pixels_unchanged()
    -> Result<(), Box<dyn std::error::Error>> {
        let mut session = crate::ChatSession::new();
        session.draft_mut().set_text("selection");
        let surface = crate::ChatUiSurface::from_render_model(&session.render_model());
        let mut runtime = ChatUiRuntime::light(&surface)?;
        let viewport = ChatUiRuntimeViewport::new(640, 900, 1.0);
        let focus = runtime
            .composer
            .apply_action(TextSurfaceAction::SetFocus(true));
        assert!(focus.handled);
        let before = runtime.render(&surface, viewport)?;
        runtime.dispatch(&before, ChatUiRuntimeInput::Key(ChatUiRuntimeKey::CommandA))?;
        let frame = runtime.render(&surface, viewport)?;
        let text = &frame.composer.text_surface;
        let first = text.selection.rects.first().ok_or("missing selection")?;
        let mut canvas = Canvas::new(640, 32, 0);
        let pixels = canvas.pixels().to_vec();
        paint_selection(&mut canvas, text, runtime.composer_selection, 900);
        assert_eq!(canvas.pixels(), pixels);
        paint_selection(&mut canvas, text, runtime.composer_selection, first.y);
        assert_ne!(canvas.pixels(), pixels);
        Ok(())
    }
}
