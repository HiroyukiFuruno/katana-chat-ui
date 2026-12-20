use super::{Content, HEIGHT, PLACEHOLDER, WIDTH, bounds, canvas, frame, runtime};
use crate::kuc::runtime::types::ChatUiRuntimeViewport;
use katana_ui_core::text_surface::TextSurfaceAction;

const SCROLL: i32 = 20;
const LINES: usize = 12;

#[test]
fn internal_scroll_translates_global_graphemes_and_caret_with_the_painted_glyphs()
-> Result<(), Box<dyn std::error::Error>> {
    let viewport = ChatUiRuntimeViewport::new(WIDTH, HEIGHT, 1.0);
    let mut runtime = runtime(Content::Plain)?;
    let changed = runtime
        .composer
        .synchronize_value("Hello 日本語\n".repeat(LINES));
    assert!(changed);
    let (first_canvas, before) = sample(&mut runtime, viewport)?;
    let outcome = runtime.composer.apply_action(TextSurfaceAction::ScrollBy {
        delta_x: 0,
        delta_y: SCROLL,
    });
    assert!(outcome.handled);
    let (second_canvas, after) = sample(&mut runtime, viewport)?;
    assert_eq!(after.text_surface.viewport.scroll_y, SCROLL);
    assert_eq!(first_y(&after)?, first_y(&before)? - SCROLL);
    assert_eq!(
        after.text_surface.selection.caret.y,
        before.text_surface.selection.caret.y - SCROLL
    );
    assert_ne!(first_canvas.pixels(), second_canvas.pixels());
    Ok(())
}

fn sample(
    runtime: &mut crate::kuc::runtime::state::ChatUiRuntime,
    viewport: ChatUiRuntimeViewport,
) -> Result<
    (
        katana_ui_core::raster_host::Canvas,
        crate::kuc::runtime::types::ChatUiRuntimeComposerFrame,
    ),
    Box<dyn std::error::Error>,
> {
    let mut canvas = canvas(viewport);
    let record = frame(
        runtime,
        &mut canvas,
        bounds(100),
        viewport,
        PLACEHOLDER,
        true,
    )?;
    Ok((canvas, record))
}

fn first_y(
    record: &crate::kuc::runtime::types::ChatUiRuntimeComposerFrame,
) -> Result<i32, Box<dyn std::error::Error>> {
    Ok(record
        .layout
        .graphemes
        .first()
        .ok_or("first glyph missing")?
        .bounds
        .y)
}
