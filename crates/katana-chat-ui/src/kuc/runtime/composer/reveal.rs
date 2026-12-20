use super::super::super::state::ChatUiRuntime;
use super::super::super::types::{ChatUiRuntimeError, ChatUiRuntimeViewport};
use super::super::{pixels, text};
use katana_ui_core::render_model::UiRect;
use katana_ui_core::text_surface::{TextSurfaceAction, TextSurfaceLayout};

pub(super) fn synchronize_bounds(
    runtime: &mut ChatUiRuntime,
    layout: &TextSurfaceLayout,
    bounds: UiRect,
) {
    runtime
        .composer
        .synchronize_scroll_bounds(layout.content_bounds, pixels::text_bounds(bounds));
}

pub(super) fn follow(
    runtime: &mut ChatUiRuntime,
    layout: TextSurfaceLayout,
    bounds: UiRect,
    viewport: ChatUiRuntimeViewport,
) -> Result<TextSurfaceLayout, ChatUiRuntimeError> {
    if !runtime.reveal_composer {
        return Ok(layout);
    }
    let frame = runtime.composer.frame_with_bounds(&layout, bounds, bounds);
    let caret = frame
        .preedit
        .as_ref()
        .map_or(frame.selection.caret, |preedit| preedit.caret);
    let delta_y = scroll_delta(caret, pixels::text_bounds(bounds));
    if delta_y == 0 {
        return Ok(layout);
    }
    let _ = runtime.composer.apply_action(TextSurfaceAction::ScrollBy {
        delta_x: 0,
        delta_y,
    });
    text::layout(runtime, bounds, viewport)
}

fn scroll_delta(caret: UiRect, inner: UiRect) -> i32 {
    if caret.y < inner.y || caret.height > inner.height {
        caret.y.saturating_sub(inner.y)
    } else {
        caret
            .y
            .saturating_add_unsigned(caret.height)
            .saturating_sub(inner.y.saturating_add_unsigned(inner.height))
            .max(0)
    }
}

#[cfg(test)]
#[path = "reveal/tests.rs"]
mod tests;
