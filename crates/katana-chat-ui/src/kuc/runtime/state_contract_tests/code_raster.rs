use super::bidi_selection::{render_area, tree_has_monospace_inline_code};
use super::{HEIGHT, WIDTH};
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeViewport};
use crate::{ChatSession, ChatUiSurface};
use katana_ui_core::atom::Text;
use katana_ui_core::raster_host::{Canvas, UiTreeCanvasRenderer};
use katana_ui_core::render_model::{UiNode, UiTextSpan, UiTextSpanStyle};
use katana_ui_core::text_raster::{PlatformTextFaceSelection, PlatformTextRasterConfig};
use katana_ui_core::theme::ThemeSnapshot;

#[test]
fn code_raster_uses_the_core_monospace_catalog() -> Result<(), Box<dyn std::error::Error>> {
    let session = ChatSession::new();
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let runtime = ChatUiRuntime::new(ThemeSnapshot::dark(), &surface)?;
    let text = "fn main() {}";
    let code: UiNode = Text::new(text)
        .text_role("body")
        .text_spans(vec![UiTextSpan {
            text: text.to_owned(),
            style: UiTextSpanStyle {
                monospace: true,
                ..UiTextSpanStyle::default()
            },
            link_target: String::new(),
        }])
        .into();
    let default_code_renderer = UiTreeCanvasRenderer::with_text_raster_config(
        ThemeSnapshot::dark(),
        PlatformTextRasterConfig::default(),
        PlatformTextFaceSelection::CandidateChain,
    );
    let mut default_canvas = Canvas::new(WIDTH, HEIGHT, 0);
    let mut code_canvas = Canvas::new(WIDTH, HEIGHT, 0);
    default_code_renderer.render(&mut default_canvas, &code, render_area());
    runtime
        .renderer
        .render(&mut code_canvas, &code, render_area());
    assert_canvases_match(&default_canvas, &code_canvas);
    assert!(!code_canvas.text_runs().is_empty());
    Ok(())
}

#[test]
fn runtime_code_raster_keeps_body_system_rendering_and_monospace_model_semantics()
-> Result<(), Box<dyn std::error::Error>> {
    let theme = ThemeSnapshot::dark();
    let mut session = ChatSession::new();
    session.set_provider_configured("Claude Code");
    session.start_assistant_stream("body text with `inline code`")?;
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let mut runtime = ChatUiRuntime::new(theme.clone(), &surface)?;
    let frame = runtime.render(&surface, ChatUiRuntimeViewport::new(640, 480, 1.0))?;
    assert!(tree_has_monospace_inline_code(frame.tree.root()));

    assert_body_renderer_pixels_match(&mut runtime, theme)?;
    Ok(())
}

fn assert_body_renderer_pixels_match(
    runtime: &mut ChatUiRuntime,
    theme: ThemeSnapshot,
) -> Result<(), Box<dyn std::error::Error>> {
    let body: UiNode = Text::new("body face stays on the system renderer")
        .text_role("body")
        .into();
    let baseline_renderer = UiTreeCanvasRenderer::with_text_raster_config(
        theme,
        PlatformTextRasterConfig::default(),
        PlatformTextFaceSelection::System,
    );
    let control_renderer = UiTreeCanvasRenderer::with_text_raster_config(
        ThemeSnapshot::dark(),
        PlatformTextRasterConfig::default(),
        PlatformTextFaceSelection::System,
    )
    .with_code_text_raster_config(
        PlatformTextRasterConfig::default(),
        PlatformTextFaceSelection::CandidateChain,
    );
    let runtime_canvas = render_body(&runtime.renderer, &body);
    let baseline_canvas = render_body(&baseline_renderer, &body);
    let control_canvas = render_body(&control_renderer, &body);
    assert_canvases_match(&baseline_canvas, &runtime_canvas);
    assert_canvases_match(&baseline_canvas, &control_canvas);
    Ok(())
}

fn render_body(renderer: &UiTreeCanvasRenderer, body: &UiNode) -> Canvas {
    let mut canvas = Canvas::new(WIDTH, HEIGHT, 0);
    renderer.render(&mut canvas, body, render_area());
    canvas
}

fn assert_canvases_match(expected: &Canvas, actual: &Canvas) {
    assert_eq!(expected.pixels(), actual.pixels());
    assert_eq!(expected.text_runs(), actual.text_runs());
}
