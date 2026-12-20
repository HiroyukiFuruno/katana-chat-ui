use super::{
    BACKGROUND, Content, HEIGHT, PLACEHOLDER, WIDTH, bounds, canvas, frame, legacy_paint, runtime,
};
use crate::kuc::runtime::types::ChatUiRuntimeViewport;

const DOCUMENT_HEIGHT: u32 = 600;
const POSITIONS: [i32; 6] = [-120, -20, 0, 200, 240, 300];

#[test]
fn signed_input_geometry_clips_paint_and_keeps_global_caret_coordinates()
-> Result<(), Box<dyn std::error::Error>> {
    for scale in [1.0, 2.0] {
        for content in [
            Content::Placeholder,
            Content::Plain,
            Content::Selection,
            Content::Preedit,
        ] {
            assert_positions(content, scale)?;
        }
    }
    Ok(())
}

fn assert_positions(content: Content, scale: f32) -> Result<(), Box<dyn std::error::Error>> {
    let mut runtime = runtime(content)?;
    let (reference, reference_record) = reference(content, scale)?;
    for y in POSITIONS {
        assert_position(&mut runtime, &reference, &reference_record, y, scale)?;
    }
    Ok(())
}

fn assert_position(
    runtime: &mut crate::kuc::runtime::state::ChatUiRuntime,
    reference: &katana_ui_core::raster_host::Canvas,
    reference_record: &katana_ui_core::text_surface::TextSurfaceFrameRecord,
    y: i32,
    scale: f32,
) -> Result<(), Box<dyn std::error::Error>> {
    let viewport = ChatUiRuntimeViewport::new(WIDTH, HEIGHT, scale);
    let mut actual = canvas(viewport);
    let record = frame(runtime, &mut actual, bounds(y), viewport, PLACEHOLDER, true)?;
    assert_pixels(&actual, reference, y, scale);
    assert_record(&record, reference_record, &actual, y)?;
    Ok(())
}

fn reference(
    content: Content,
    scale: f32,
) -> Result<
    (
        katana_ui_core::raster_host::Canvas,
        katana_ui_core::text_surface::TextSurfaceFrameRecord,
    ),
    Box<dyn std::error::Error>,
> {
    let reference_viewport = ChatUiRuntimeViewport::new(WIDTH, DOCUMENT_HEIGHT, scale);
    let mut reference_runtime = super::runtime(content)?;
    let mut reference = canvas(reference_viewport);
    let reference_record = legacy_paint(
        &mut reference_runtime,
        &mut reference,
        bounds(100),
        reference_viewport,
    )?;
    Ok((reference, reference_record))
}

fn assert_record(
    record: &crate::kuc::runtime::types::ChatUiRuntimeComposerFrame,
    reference_record: &katana_ui_core::text_surface::TextSurfaceFrameRecord,
    actual: &katana_ui_core::raster_host::Canvas,
    y: i32,
) -> Result<(), Box<dyn std::error::Error>> {
    assert_eq!(
        record.text_surface.selection.caret.y,
        reference_record.selection.caret.y + y - 100
    );
    if let Some(preedit) = &record.text_surface.preedit {
        let expected = reference_record
            .preedit
            .as_ref()
            .ok_or("reference preedit missing")?;
        assert_eq!(preedit.caret.y, expected.caret.y + y - 100);
    }
    assert_eq!(record.text_surface.surface_bounds, bounds(y));
    assert_eq!(
        record.bounds,
        super::super::visible_bounds(bounds(y), actual)
    );
    assert_eq!(record.text_surface.viewport_bounds, record.bounds);
    let first = record.layout.graphemes.first();
    if let Some(first) = first {
        let hit = record.layout.hit_test(first.bounds.x, first.bounds.y);
        assert_eq!(hit.anchor, 0);
    }
    Ok(())
}

fn assert_pixels(
    actual: &katana_ui_core::raster_host::Canvas,
    reference: &katana_ui_core::raster_host::Canvas,
    y: i32,
    scale: f32,
) {
    let offset = ((100 - y) as f32 * scale).round() as i64;
    for (index, pixel) in actual.pixels().iter().enumerate() {
        let row = index / actual.width();
        let column = index % actual.width();
        let source_y = row as i64 + offset;
        let expected = if source_y < 0 || source_y >= reference.height() as i64 {
            BACKGROUND
        } else {
            reference.pixels()[source_y as usize * reference.width() + column]
        };
        assert_eq!(*pixel, expected, "y={y} scale={scale} x={column} row={row}");
    }
}
