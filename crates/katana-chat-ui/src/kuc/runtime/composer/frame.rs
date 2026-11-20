use super::super::state::ChatUiRuntime;
use super::super::types::{ChatUiRuntimeComposerFrame, ChatUiRuntimeError, ChatUiRuntimeViewport};
use super::text;
use katana_ui_core::raster_host::Canvas;
use katana_ui_core::render_model::UiRect;
use katana_ui_core::text_surface::TextSurfaceLayout;

#[path = "clip.rs"]
mod clip;
#[path = "paint.rs"]
mod paint;
#[path = "reveal.rs"]
mod reveal;

pub(in crate::kuc::runtime) use clip::visible_bounds;

pub(in crate::kuc::runtime) fn frame(
    runtime: &mut ChatUiRuntime,
    canvas: &mut Canvas,
    bounds: UiRect,
    viewport: ChatUiRuntimeViewport,
    placeholder: &str,
    submit_enabled: bool,
) -> Result<ChatUiRuntimeComposerFrame, ChatUiRuntimeError> {
    let layout = measured_layout(runtime, bounds, viewport)?;
    let visible = clip::visible_bounds(bounds, canvas);
    let text_surface = runtime.composer.frame_with_bounds(&layout, bounds, visible);
    clip::paint(
        canvas,
        bounds,
        runtime.canvas_background,
        |local, local_bounds| {
            paint::background(local, local_bounds, runtime.composer_background);
            paint::content(
                runtime,
                local,
                local_bounds,
                viewport,
                placeholder,
                &text_surface,
                bounds.y,
            )
        },
    )?;
    Ok(ChatUiRuntimeComposerFrame {
        bounds: visible,
        layout,
        text_surface,
        submit_enabled,
    })
}

fn measured_layout(
    runtime: &mut ChatUiRuntime,
    bounds: UiRect,
    viewport: ChatUiRuntimeViewport,
) -> Result<TextSurfaceLayout, ChatUiRuntimeError> {
    let _ = runtime
        .composer
        .synchronize_measured_viewport_size(bounds.width, bounds.height);
    let layout = text::layout(runtime, bounds, viewport)?;
    reveal::synchronize_bounds(runtime, &layout, bounds);
    reveal::follow(runtime, layout, bounds, viewport)
}
