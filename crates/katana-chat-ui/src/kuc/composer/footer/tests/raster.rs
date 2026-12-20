use crate::{ChatSession, ChatUiSurface};
use katana_ui_core::raster_host::{Canvas, UiTreeCanvasRenderer, UiTreeRenderArea};
use katana_ui_core::theme::ThemeSnapshot;

const HEIGHT: usize = 100;

#[test]
fn small_footer_actions_paint_and_hits_stay_inside_viewport()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = ChatUiSurface::from_render_model(&ChatSession::new().render_model());
    surface.composer.send_available = true;
    surface.composer.send_enabled = true;
    surface.composer.send.enabled = true;
    surface.composer.send.label = "送信 Send 日本語 long localized action label".into();
    for width in [1, 16, 44, 60, 96, 132, 320, 560] {
        for stopping in [false, true] {
            surface.composer.stop_enabled = stopping;
            surface.composer.stop.enabled = true;
            let row = super::super::action_row(&surface.composer, width)?;
            let renderer = UiTreeCanvasRenderer::new(ThemeSnapshot::light());
            let area = UiTreeRenderArea {
                x: 0,
                y: 0,
                width: usize::from(width),
                height: HEIGHT,
                scroll_y: 0.0,
            };
            let mut canvas = Canvas::new(usize::from(width) + 16, HEIGHT, 0);
            renderer.render(&mut canvas, &row, area);
            let (hits, _) = renderer.viewport_interaction_hit_rects(&row, area);
            assert!(!hits.is_empty(), "missing enabled action at width {width}");
            for hit in hits {
                assert!(hit.rect.x + hit.rect.width <= usize::from(width));
                assert!(hit.rect.y + hit.rect.height <= usize::from(super::super::ACTION_HEIGHT));
            }
            assert_canvas_clipped(&canvas, usize::from(width));
        }
    }
    Ok(())
}

#[test]
fn disabled_submit_retains_disabled_node_for_runtime_filter()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = ChatUiSurface::from_render_model(&ChatSession::new().render_model());
    let row = super::super::action_row(&surface.composer, 320)?;
    let renderer = UiTreeCanvasRenderer::new(ThemeSnapshot::light());
    let area = UiTreeRenderArea {
        x: 0,
        y: 0,
        width: 320,
        height: HEIGHT,
        scroll_y: 0.0,
    };
    let (hits, _) = renderer.viewport_interaction_hit_rects(&row, area);
    let button = super::find_node(&row, "chat.composer.submit").ok_or("disabled submit missing")?;
    assert!(button.props().disabled);
    assert!(hits.iter().any(|hit| hit.action.payload.contains("Submit")));
    Ok(())
}

fn assert_canvas_clipped(canvas: &Canvas, width: usize) {
    for y in 0..HEIGHT {
        for x in width..canvas.width() {
            assert_eq!(canvas.pixels()[y * canvas.width() + x], 0);
        }
    }
}
