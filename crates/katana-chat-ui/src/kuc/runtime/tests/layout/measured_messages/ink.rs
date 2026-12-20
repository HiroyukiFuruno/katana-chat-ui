use super::pixel::{document_hits, pixel};
use crate::kuc::runtime::tests::helpers::{find_node, hit};
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeFrame};
use katana_ui_core::raster_host::{Canvas, UiTreeRenderArea};

pub(super) fn assert_second_line_is_rendered(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    node_id: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let body = document_hits(runtime, frame)
        .into_iter()
        .find(|hit| hit.node_id.as_str() == node_id)
        .ok_or("missing Japanese body hit")?;
    if body.rect.height < 40 {
        return Ok(());
    }
    let y_start = body.rect.y.saturating_add(20);
    let y_end = y_start.saturating_add(20).min(frame.rgba.height as usize);
    let ink = (y_start..y_end).any(|y| {
        (body.rect.x
            ..body
                .rect
                .x
                .saturating_add(body.rect.width)
                .min(frame.rgba.width as usize))
            .any(|x| pixel(frame, x, y) != pixel(frame, 0, 0))
    });
    assert!(ink, "second Japanese text line has no rendered pixels");
    Ok(())
}

pub(super) fn assert_node_ink_is_visible(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    node_id: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let node = find_node(frame.tree.root(), node_id).ok_or("missing expanded thinking node")?;
    let hit = hit(&frame.node_hits, node_id).ok_or("missing expanded thinking hit")?;
    let expected = render_node_pixels(runtime, frame, node, hit);
    let glyph_pixels = assert_matching_ink(runtime, frame, &expected);
    assert!(glyph_pixels > 0, "expected rendered thinking text");
    assert!(hit.rect.height >= 40);
    Ok(())
}

fn render_node_pixels(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    node: &katana_ui_core::render_model::UiNode,
    hit: &katana_ui_core::raster_host::UiTreeNodeHit,
) -> Canvas {
    let mut expected = Canvas::new(
        frame.rgba.width as usize,
        frame.rgba.height as usize,
        runtime.canvas_background,
    );
    runtime.renderer.render(
        &mut expected,
        node,
        UiTreeRenderArea {
            x: hit.rect.x,
            y: hit.rect.y,
            width: hit.rect.width,
            height: hit.rect.height,
            scroll_y: 0.0,
        },
    );
    expected
}

fn assert_matching_ink(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    expected: &Canvas,
) -> usize {
    let mut glyph_pixels = 0;
    for (index, color) in expected.pixels().iter().enumerate() {
        if *color != runtime.canvas_background {
            glyph_pixels += 1;
            assert_eq!(
                *color, frame.rgba.pixels[index],
                "content ink clipped at pixel {index}"
            );
        }
    }
    glyph_pixels
}
