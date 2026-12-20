use super::ChatUiRuntime;
use crate::{ChatSession, ChatUiSurface};
use katana_ui_core::atom::Text;
use katana_ui_core::raster_host::{Canvas, UiTreeRenderArea};
use katana_ui_core::render_model::{UiNode, UiTextSpan, UiTextSpanStyle};
use katana_ui_core::theme::ThemeSnapshot;

const CANVAS_WIDTH: usize = 320;
const CANVAS_HEIGHT: usize = 100;

#[test]
fn runtime_code_uses_equal_latin_advances_in_both_themes() -> Result<(), Box<dyn std::error::Error>>
{
    let session = ChatSession::new();
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    for theme in [ThemeSnapshot::light(), ThemeSnapshot::dark()] {
        let runtime = ChatUiRuntime::new(theme, &surface)?;
        for role in ["body", "code"] {
            assert_eq!(
                code_dimensions(&runtime, role, "iiiiiiii")?.0,
                code_dimensions(&runtime, role, "WWWWWWWW")?.0,
                "monospace advances must not depend on Latin letter width for {role}"
            );
        }
    }
    Ok(())
}

#[test]
fn fenced_code_keeps_the_theme_code_size_in_both_themes() -> Result<(), Box<dyn std::error::Error>>
{
    let session = ChatSession::new();
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    for theme in [ThemeSnapshot::light(), ThemeSnapshot::dark()] {
        let runtime = ChatUiRuntime::new(theme, &surface)?;
        let (_, inline_height) = code_dimensions(&runtime, "body", "fn main() {}")?;
        let (_, fenced_height) = code_dimensions(&runtime, "code", "fn main() {}")?;
        assert!(
            fenced_height <= inline_height,
            "fenced code must not enlarge the theme code face"
        );
    }
    Ok(())
}

#[test]
fn explicit_document_code_typography_is_preserved() -> Result<(), Box<dyn std::error::Error>> {
    let session = ChatSession::new();
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let mut theme = ThemeSnapshot::dark();
    let mut font = theme
        .font("code")
        .cloned()
        .ok_or("theme has no code font")?;
    font.name = "document-code".to_owned();
    font.size *= 2.0;
    theme.fonts.push(font);
    let runtime = ChatUiRuntime::new(theme, &surface)?;
    let (_, inline_height) = code_dimensions(&runtime, "body", "fn main() {}")?;
    let (_, fenced_height) = code_dimensions(&runtime, "code", "fn main() {}")?;
    assert!(fenced_height > inline_height);
    Ok(())
}

fn code_dimensions(
    runtime: &ChatUiRuntime,
    role: &str,
    text: &str,
) -> Result<(usize, usize), Box<dyn std::error::Error>> {
    let node: UiNode = Text::new(text)
        .text_role(role)
        .text_spans(vec![UiTextSpan {
            text: text.to_owned(),
            style: UiTextSpanStyle {
                monospace: true,
                inline_code: role == "body",
                ..UiTextSpanStyle::default()
            },
            link_target: String::new(),
        }])
        .into();
    let mut canvas = Canvas::new(CANVAS_WIDTH, CANVAS_HEIGHT, 0);
    runtime.renderer.render(
        &mut canvas,
        &node,
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width: CANVAS_WIDTH,
            height: CANVAS_HEIGHT,
            scroll_y: 0.0,
        },
    );
    canvas
        .text_runs()
        .first()
        .map(|run| (run.width(), run.height()))
        .ok_or_else(|| "code text must produce a selectable run".into())
}
