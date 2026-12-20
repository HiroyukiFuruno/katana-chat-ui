use katana_ui_core::raster_host::{Canvas, UiTreeCanvasRenderer, UiTreeRenderArea};
use katana_ui_core::render_model::UiDimension;
use katana_ui_core::theme::ThemeSnapshot;

const HEIGHT: usize = 900;
const LINE_HEIGHT: usize = 20;
const LONG_ROLE_REPEATS: usize = 5;

#[test]
fn role_bold_span_has_distinct_pixels_in_both_themes() -> Result<(), Box<dyn std::error::Error>> {
    let surface = super::surface()?;
    let tree = super::super::message_for_width(&surface, super::WIDTH)?;
    let bold = super::find_suffix(&tree, ".role").ok_or("role missing")?;
    let mut text = bold.props().text.clone();
    for span in &mut text.spans {
        span.style.bold = false;
    }
    let plain = bold.clone().text(text);
    for theme in [ThemeSnapshot::light(), ThemeSnapshot::dark()] {
        let renderer = UiTreeCanvasRenderer::new(theme);
        assert_ne!(
            paint(&renderer, bold).pixels(),
            paint(&renderer, &plain).pixels()
        );
    }
    Ok(())
}

#[test]
fn body_scope_constrains_text_hit_to_real_available_width() -> Result<(), Box<dyn std::error::Error>>
{
    let surface = super::surface()?;
    let tree = super::super::message_for_width(&surface, super::WIDTH)?;
    let body = super::find_suffix(&tree, ".body-scope").ok_or("body missing")?;
    assert_eq!(
        body.props().common.width,
        UiDimension::px(super::WIDTH - super::super::MESSAGE_CHILD_INDENT)
    );
    let renderer = UiTreeCanvasRenderer::new(ThemeSnapshot::light());
    let hits = renderer.document_node_hit_rects(&tree, area());
    let prefix = format!("chat.message.{}.body.", surface.id);
    let body_hits = hits
        .iter()
        .filter(|hit| hit.node_id.as_str().starts_with(&prefix))
        .collect::<Vec<_>>();
    assert!(!body_hits.is_empty());
    for hit in body_hits {
        assert!(hit.rect.x + hit.rect.width <= usize::from(super::WIDTH));
    }
    Ok(())
}

#[test]
fn role_and_body_have_separate_real_vertical_bounds() -> Result<(), Box<dyn std::error::Error>> {
    let mut surface = super::surface()?;
    surface.role_label = "long 日本語 role ".repeat(LONG_ROLE_REPEATS);
    let tree = super::super::message_for_width(&surface, super::WIDTH)?;
    let renderer = UiTreeCanvasRenderer::new(ThemeSnapshot::light());
    let hits = renderer.document_node_hit_rects(&tree, area());
    let role_id = format!("chat.message.{}.role", surface.id);
    let body_id = format!("chat.message.{}.body.", surface.id);
    let role = hits
        .iter()
        .find(|hit| hit.node_id.as_str() == role_id)
        .ok_or("role bounds missing")?;
    let body = hits
        .iter()
        .filter(|hit| hit.node_id.as_str().starts_with(&body_id))
        .min_by_key(|hit| hit.rect.y)
        .ok_or("body bounds missing")?;
    assert!(role.rect.y + role.rect.height <= body.rect.y);
    assert!(role.rect.height > LINE_HEIGHT);
    Ok(())
}

fn paint(renderer: &UiTreeCanvasRenderer, node: &katana_ui_core::render_model::UiNode) -> Canvas {
    let mut canvas = Canvas::new(usize::from(super::WIDTH), HEIGHT, 0);
    renderer.render(&mut canvas, node, area());
    canvas
}

fn area() -> UiTreeRenderArea {
    UiTreeRenderArea {
        x: 0,
        y: 0,
        width: usize::from(super::WIDTH),
        height: HEIGHT,
        scroll_y: 0.0,
    }
}
