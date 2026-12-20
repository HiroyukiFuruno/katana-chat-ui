use super::TEXT_PADDING;
use crate::kuc::ChatUiRuntimeFrame;
use katana_ui_core::render_model::UiRect;

pub(super) fn ink_rect(label: &str, rect: UiRect) -> UiRect {
    if label == "glyph" {
        UiRect::new(
            rect.x.saturating_add(1),
            rect.y,
            rect.width.saturating_sub(1),
            rect.height,
        )
    } else {
        rect
    }
}

pub(super) fn inside(outer: UiRect, inner: UiRect) -> bool {
    inner.x >= outer.x
        && inner.y >= outer.y
        && inner.x.saturating_add_unsigned(inner.width)
            <= outer.x.saturating_add_unsigned(outer.width)
        && inner.y.saturating_add_unsigned(inner.height)
            <= outer.y.saturating_add_unsigned(outer.height)
}

pub(super) fn has_ink(frame: &ChatUiRuntimeFrame, rect: UiRect) -> bool {
    let physical = |value: i32| (value as f32 * frame.viewport.scale_factor).round() as usize;
    let background = pixel(
        frame,
        physical(frame.composer.bounds.x + TEXT_PADDING),
        physical(frame.composer.bounds.y + TEXT_PADDING / 2),
    );
    (physical(rect.y)..physical(rect.y.saturating_add_unsigned(rect.height))).any(|y| {
        (physical(rect.x)..physical(rect.x.saturating_add_unsigned(rect.width)))
            .any(|x| pixel(frame, x, y).is_some_and(|pixel| Some(pixel) != background))
    })
}

fn pixel(frame: &ChatUiRuntimeFrame, x: usize, y: usize) -> Option<u32> {
    frame
        .rgba
        .pixels
        .get(y * frame.rgba.width as usize + x)
        .copied()
}
