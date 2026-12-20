use super::projection::{kinds, surface};
use crate::OutputStatus;
use katana_ui_core::raster_host::{Canvas, UiTreeCanvasRenderer, UiTreeRenderArea};
use katana_ui_core::theme::ThemeSnapshot;

const WIDTH: usize = 320;
const HEIGHT: usize = 1200;
const PREFIX: &str = "output.7";

const PARTS: &[&str] = &[
    "heading",
    "summary",
    "path",
    "body",
    "original.heading",
    "original",
    "updated.heading",
    "updated",
];

#[test]
fn headings_and_code_sources_have_real_distinct_paint() -> Result<(), Box<dyn std::error::Error>> {
    for theme in [ThemeSnapshot::light(), ThemeSnapshot::dark()] {
        let renderer = UiTreeCanvasRenderer::new(theme);
        let bold = super::super::parts::heading("Output title", PREFIX, "heading");
        let regular = super::super::parts::metadata("Output title", PREFIX, "heading");
        assert_ne!(
            paint(&renderer, &bold).pixels(),
            paint(&renderer, &regular).pixels()
        );
        let code =
            super::super::parts::source(super::projection::SOURCE, PREFIX, "body", Some("rust"));
        let text = super::super::parts::metadata(super::projection::SOURCE, PREFIX, "body");
        assert_eq!(code.props().font_role, "code");
        assert_eq!(code.props().text.role, "code");
        assert!(code.props().text.spans[0].style.monospace);
        assert!(code.props().accessibility_label.contains("rust"));
        assert_ne!(
            paint(&renderer, &code).pixels(),
            paint(&renderer, &text).pixels()
        );
    }
    Ok(())
}

#[test]
fn structured_diff_sections_and_actions_are_measured_without_overlap()
-> Result<(), Box<dyn std::error::Error>> {
    let kind = kinds().into_iter().nth(3).ok_or("diff fixture missing")?;
    let surface = surface(kind, OutputStatus::Ready);
    let tree = super::super::output_node(&surface, PREFIX)?;
    let renderer = UiTreeCanvasRenderer::new(ThemeSnapshot::light());
    let canvas = paint(&renderer, &tree);
    assert!(canvas.pixels().iter().any(|pixel| *pixel != 0));
    let (actions, nodes) = renderer.viewport_interaction_hit_rects(&tree, area());
    let mut last_bottom = 0;
    for part in PARTS {
        let id = format!("{PREFIX}.{part}");
        let rect = nodes
            .iter()
            .find(|hit| hit.node_id.as_str() == id)
            .ok_or("section bounds missing")?
            .rect;
        assert!(rect.y >= last_bottom);
        last_bottom = rect.y + rect.height;
    }
    let action = actions.first().ok_or("action hit missing")?;
    assert!(action.rect.y >= last_bottom);
    assert_eq!(
        action.rect.height,
        usize::from(super::super::OUTPUT_ACTION_HEIGHT)
    );
    Ok(())
}

fn paint(renderer: &UiTreeCanvasRenderer, node: &katana_ui_core::render_model::UiNode) -> Canvas {
    let mut canvas = Canvas::new(WIDTH, HEIGHT, 0);
    renderer.render(&mut canvas, node, area());
    canvas
}

fn area() -> UiTreeRenderArea {
    UiTreeRenderArea {
        x: 0,
        y: 0,
        width: WIDTH,
        height: HEIGHT,
        scroll_y: 0.0,
    }
}
