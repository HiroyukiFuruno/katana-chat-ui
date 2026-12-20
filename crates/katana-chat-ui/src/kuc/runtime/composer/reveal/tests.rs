use super::super::measured_layout;
use crate::kuc::runtime::{state::ChatUiRuntime, types::ChatUiRuntimeViewport};
use crate::{ChatSession, ChatUiSurface};
use katana_ui_core::atom::{TextAreaAction, TextAreaSelection};
use katana_ui_core::render_model::UiRect;
use katana_ui_core::text_surface::{TextSurfaceAction, TextSurfaceLayout};

const BOUNDS: UiRect = UiRect::new(16, 100, 240, 88);
const VIEWPORT: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(320, 240, 1.0);
const TEXT_HEIGHT: u32 = 72;
const TEXT_WIDTH: u32 = 224;
const LINE_COUNT: usize = 20;
const SCROLL: i32 = 20;

#[test]
fn reveal_uses_the_same_text_viewport_as_pixel_paint_and_keeps_outer_request()
-> Result<(), Box<dyn std::error::Error>> {
    let (runtime, layout) = sample(true)?;
    let inner = super::pixels::text_bounds(BOUNDS);
    assert_eq!((inner.width, inner.height), (TEXT_WIDTH, TEXT_HEIGHT));
    let maximum = runtime
        .composer
        .state()
        .scroll_bounds
        .ok_or("scroll measurement missing")?
        .max_y;
    assert_eq!(
        maximum,
        layout.content_bounds.height.saturating_sub(TEXT_HEIGHT) as i32
    );
    assert!(runtime.composer.state().scroll_y > 0);
    assert!(
        runtime.reveal_composer,
        "outer reveal must retain its request"
    );
    let record = runtime.composer.frame_with_bounds(&layout, BOUNDS, BOUNDS);
    let caret = record.selection.caret;
    assert!(caret.y >= inner.y);
    assert!(
        caret.y.saturating_add_unsigned(caret.height)
            <= inner.y.saturating_add_unsigned(inner.height)
    );
    Ok(())
}

#[test]
fn manual_inner_scroll_does_not_follow_the_offscreen_caret_without_a_request()
-> Result<(), Box<dyn std::error::Error>> {
    let (mut runtime, _) = sample(false)?;
    let outcome = runtime.composer.apply_action(TextSurfaceAction::ScrollBy {
        delta_x: 0,
        delta_y: SCROLL,
    });
    assert!(outcome.handled);
    let layout = measured_layout(&mut runtime, BOUNDS, VIEWPORT)?;
    assert_eq!(runtime.composer.state().scroll_y, SCROLL);
    let record = runtime.composer.frame_with_bounds(&layout, BOUNDS, BOUNDS);
    assert!(record.selection.caret.y > BOUNDS.y.saturating_add_unsigned(BOUNDS.height));
    Ok(())
}

fn sample(reveal: bool) -> Result<(ChatUiRuntime, TextSurfaceLayout), Box<dyn std::error::Error>> {
    let mut source = ChatUiSurface::from_render_model(&ChatSession::new().render_model());
    source.composer.text = "long draft 日本語\n".repeat(LINE_COUNT);
    let end = source.composer.text.len();
    let mut runtime = ChatUiRuntime::light(&source)?;
    runtime.reveal_composer = reveal;
    let _ = runtime
        .composer
        .apply_action(TextSurfaceAction::TextArea(TextAreaAction::Select(
            TextAreaSelection { start: end, end },
        )));
    let layout = measured_layout(&mut runtime, BOUNDS, VIEWPORT)?;
    Ok((runtime, layout))
}

const DELTA_CASES: [(UiRect, i32); 4] = [
    (UiRect::new(0, 80, 1, 20), -20),
    (UiRect::new(0, 180, 1, 20), 28),
    (UiRect::new(0, 110, 1, 20), 0),
    (UiRect::new(0, 110, 1, 100), 10),
];

#[test]
fn caret_delta_handles_above_below_inside_and_taller_than_text_viewport() {
    let inner = UiRect::new(0, 100, TEXT_WIDTH, TEXT_HEIGHT);
    for (caret, expected) in DELTA_CASES {
        assert_eq!(super::scroll_delta(caret, inner), expected);
    }
}
