use super::super::helpers::find_node;
use crate::kuc::ChatUiRuntimeFrame;
use katana_ui_core::render_model::UiRect;

pub(super) fn geometry(frame: &ChatUiRuntimeFrame) -> String {
    let outer =
        find_node(frame.tree.root(), "chat.frame.scroll").map(|node| &node.props().scroll_area);
    format!(
        "input={:?}, inner_scroll={}, outer={outer:?}",
        frame.composer.bounds, frame.composer.text_surface.viewport.scroll_y
    )
}

pub(super) fn visibility_failures(frame: &ChatUiRuntimeFrame, phase: &str) -> Vec<String> {
    let caret = frame
        .composer
        .text_surface
        .preedit
        .as_ref()
        .map_or(frame.composer.text_surface.selection.caret, |preedit| {
            preedit.caret
        });
    let glyph = frame
        .composer
        .layout
        .graphemes
        .last()
        .map_or(caret, |glyph| glyph.bounds);
    [("caret", caret), ("last glyph", glyph)]
        .into_iter()
        .filter_map(|(label, rect)| rect_failure(frame, phase, label, rect))
        .collect()
}

fn rect_failure(
    frame: &ChatUiRuntimeFrame,
    phase: &str,
    label: &str,
    rect: UiRect,
) -> Option<String> {
    let canvas = UiRect::new(0, 0, frame.viewport.width, frame.viewport.height);
    if !inside(frame.composer.bounds, rect) || !inside(canvas, rect) {
        Some(format!(
            "{phase} {label} outside input/canvas: {rect:?}, {}",
            geometry(frame)
        ))
    } else if !has_ink(frame, rect, label == "last glyph") {
        Some(format!(
            "{phase} {label} is unpainted: {rect:?}, {}",
            geometry(frame)
        ))
    } else {
        None
    }
}

fn inside(outer: UiRect, inner: UiRect) -> bool {
    inner.x >= outer.x
        && inner.y >= outer.y
        && inner.x.saturating_add_unsigned(inner.width)
            <= outer.x.saturating_add_unsigned(outer.width)
        && inner.y.saturating_add_unsigned(inner.height)
            <= outer.y.saturating_add_unsigned(outer.height)
}

fn has_ink(frame: &ChatUiRuntimeFrame, rect: UiRect, glyph: bool) -> bool {
    let scale = frame.viewport.scale_factor;
    let physical = |value: i32| (value as f32 * scale).round() as usize;
    let Some(background) = pixel(
        frame,
        physical(frame.composer.bounds.x + 8),
        physical(frame.composer.bounds.y + 4),
    ) else {
        return false;
    };
    let height = if glyph {
        rect.height.saturating_sub(2)
    } else {
        rect.height
    };
    (physical(rect.y)..physical(rect.y.saturating_add_unsigned(height))).any(|y| {
        (physical(rect.x)..physical(rect.x.saturating_add_unsigned(rect.width)))
            .any(|x| pixel(frame, x, y).is_some_and(|color| color != background))
    })
}

fn pixel(frame: &ChatUiRuntimeFrame, x: usize, y: usize) -> Option<u32> {
    frame
        .rgba
        .pixels
        .get(y * frame.rgba.width as usize + x)
        .copied()
}
