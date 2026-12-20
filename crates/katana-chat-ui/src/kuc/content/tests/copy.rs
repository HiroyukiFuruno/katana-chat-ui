use katana_ui_core::raster_host::{Canvas, UiTreeCanvasRenderer, UiTreeRenderArea};
use katana_ui_core::theme::ThemeSnapshot;

const WIDTH: usize = 320;
const HEIGHT: usize = 900;

#[test]
fn selecting_body_copies_the_same_source_after_role_changes()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = super::surface()?;
    let before = copy_body(&surface)?;
    surface.role_label = "visible role 日本語 ".repeat(8);
    let after = copy_body(&surface)?;
    assert_eq!(before, after);
    assert!(after.contains("source 日本語"));
    assert!(after.contains("fn main() {}"));
    assert!(!after.contains("visible role"));
    Ok(())
}

fn copy_body(surface: &crate::ChatUiMessageSurface) -> Result<String, Box<dyn std::error::Error>> {
    let tree = super::super::message_for_width(surface, WIDTH as u16)?;
    let renderer = UiTreeCanvasRenderer::new(ThemeSnapshot::light());
    let area = UiTreeRenderArea {
        x: 0,
        y: 0,
        width: WIDTH,
        height: HEIGHT,
        scroll_y: 0.0,
    };
    let mut canvas = Canvas::new(WIDTH, HEIGHT, 0);
    renderer.render(&mut canvas, &tree, area);
    let (top, bottom) = selection_bounds(&renderer, &tree, area, surface.id)?;
    canvas
        .copy_text_in_selection(Some((0, top)), Some((WIDTH, bottom)))
        .ok_or_else(|| "body copy missing".into())
}

fn selection_bounds(
    renderer: &UiTreeCanvasRenderer,
    tree: &katana_ui_core::render_model::UiNode,
    area: UiTreeRenderArea,
    message_id: u64,
) -> Result<(usize, usize), Box<dyn std::error::Error>> {
    let prefix = format!("chat.message.{}.body.", message_id);
    let hits = renderer.document_node_hit_rects(tree, area);
    let rows = hits
        .iter()
        .filter(|hit| hit.node_id.as_str().starts_with(&prefix))
        .collect::<Vec<_>>();
    let top = rows
        .iter()
        .map(|hit| hit.rect.y)
        .min()
        .ok_or("body top missing")?;
    let bottom = rows
        .iter()
        .map(|hit| hit.rect.y + hit.rect.height)
        .max()
        .ok_or("body bottom missing")?;
    Ok((top, bottom))
}
