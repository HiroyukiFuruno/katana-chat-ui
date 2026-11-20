use super::super::{frame, paint};
use crate::kuc::runtime::{state::ChatUiRuntime, types::ChatUiRuntimeViewport};
use crate::{ChatSession, ChatUiSurface};
use katana_ui_core::atom::{TextAreaAction, TextAreaCompositionPhase, TextAreaSelection};
use katana_ui_core::raster_host::Canvas;
use katana_ui_core::render_model::UiRect;
use katana_ui_core::text_surface::TextSurfaceAction;

const WIDTH: u32 = 320;
const HEIGHT: u32 = 240;
const INPUT_WIDTH: u32 = 240;
const INPUT_HEIGHT: u32 = 88;
const INPUT_X: i32 = 16;
const BACKGROUND: u32 = 0x12_34_56;
const TEXT: &str = "Hello 日本語 🦀";
const PLACEHOLDER: &str = "Message 日本語";

#[path = "tests/pointer.rs"]
mod pointer;
#[path = "tests/position.rs"]
mod position;
#[path = "tests/scroll.rs"]
mod scroll;

#[derive(Clone, Copy, Debug)]
enum Content {
    Placeholder,
    Plain,
    Selection,
    Preedit,
}

#[test]
fn fully_visible_input_matches_the_existing_positive_coordinate_painter()
-> Result<(), Box<dyn std::error::Error>> {
    for scale in [1.0, 2.0] {
        for content in [
            Content::Placeholder,
            Content::Plain,
            Content::Selection,
            Content::Preedit,
        ] {
            assert_positive(content, scale)?;
        }
    }
    Ok(())
}

fn assert_positive(content: Content, scale: f32) -> Result<(), Box<dyn std::error::Error>> {
    let viewport = ChatUiRuntimeViewport::new(WIDTH, HEIGHT, scale);
    let bounds = bounds(100);
    let mut runtime = runtime(content)?;
    let mut canvas = canvas(viewport);
    let actual = frame(
        &mut runtime,
        &mut canvas,
        bounds,
        viewport,
        PLACEHOLDER,
        true,
    )?;
    let mut old_runtime = self::runtime(content)?;
    let mut expected = self::canvas(viewport);
    legacy_paint(&mut old_runtime, &mut expected, bounds, viewport)?;
    assert_eq!(
        canvas.pixels(),
        expected.pixels(),
        "scale={scale} {content:?}"
    );
    assert_eq!(actual.bounds, bounds);
    assert_eq!(actual.text_surface.viewport_bounds, bounds);
    Ok(())
}

fn runtime(content: Content) -> Result<ChatUiRuntime, Box<dyn std::error::Error>> {
    let mut surface = ChatUiSurface::from_render_model(&ChatSession::new().render_model());
    if !matches!(content, Content::Placeholder) {
        surface.composer.text = TEXT.into();
    }
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let _ = runtime
        .composer
        .apply_action(TextSurfaceAction::SetFocus(true));
    if matches!(content, Content::Selection | Content::Preedit) {
        let _ = runtime
            .composer
            .apply_action(TextSurfaceAction::TextArea(TextAreaAction::Select(
                TextAreaSelection {
                    start: 0,
                    end: "Hello".len(),
                },
            )));
    }
    if matches!(content, Content::Preedit) {
        let _ = runtime.composer.apply_action(TextSurfaceAction::TextArea(
            TextAreaAction::composition(TextAreaCompositionPhase::Start, "変換", "変".len()),
        ));
    }
    Ok(runtime)
}

fn bounds(y: i32) -> UiRect {
    UiRect::new(INPUT_X, y, INPUT_WIDTH, INPUT_HEIGHT)
}

fn canvas(viewport: ChatUiRuntimeViewport) -> Canvas {
    Canvas::new_scaled(
        WIDTH as usize,
        viewport.height as usize,
        viewport.scale_factor,
        BACKGROUND,
    )
}

fn legacy_paint(
    runtime: &mut ChatUiRuntime,
    canvas: &mut Canvas,
    bounds: UiRect,
    viewport: ChatUiRuntimeViewport,
) -> Result<katana_ui_core::text_surface::TextSurfaceFrameRecord, Box<dyn std::error::Error>> {
    let _ = runtime
        .composer
        .synchronize_measured_viewport_size(bounds.width, bounds.height);
    let layout = super::super::super::text::layout(runtime, bounds, viewport)?;
    runtime
        .composer
        .synchronize_scroll_bounds(layout.content_bounds, bounds);
    let record = runtime.composer.frame_with_bounds(&layout, bounds, bounds);
    paint::background(canvas, bounds, runtime.composer_background);
    paint::content(runtime, canvas, bounds, viewport, PLACEHOLDER, &record, 0)?;
    Ok(record)
}
