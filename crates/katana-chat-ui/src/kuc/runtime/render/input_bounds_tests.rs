use super::{Canvas, ChatUiRuntimeError, UiRect, UiTreeNodeHit, composer_bounds};
use crate::kuc::ChatUiRuntime;
use crate::{ChatSession, ChatUiSurface};
use katana_ui_core::raster_host::UiTreeRenderArea;
use katana_ui_core::render_model::{UiDimension, UiNode, UiNodeKind};

const TEXT_AREA_WIDTH: u16 = 40;
const TEXT_AREA_HEIGHT: u16 = 32;
const DOCUMENT_WIDTH: usize = 64;

#[test]
fn a_real_unrelated_text_area_cannot_supply_composer_geometry()
-> Result<(), Box<dyn std::error::Error>> {
    let canvas = Canvas::new(64, 48, 0);
    let bounds = UiRect::new(8, -8, 40, 32);
    let mut hits = Vec::new();
    let unrelated = source_hit("contract.unrelated.textarea")?;
    assert!(matches!(
        composer_bounds(&mut hits, bounds, &canvas, Some(unrelated)),
        Err(ChatUiRuntimeError::MissingComposerBounds)
    ));
    let input = source_hit("chat.composer.input")?;
    assert_eq!(
        composer_bounds(&mut hits, bounds, &canvas, Some(input))?,
        bounds
    );
    assert_clipped_hit(&hits[1..]);
    Ok(())
}

#[test]
fn missing_source_hit_is_atomic_and_real_text_area_hit_recovers_with_visible_clip()
-> Result<(), Box<dyn std::error::Error>> {
    let canvas = Canvas::new(64, 48, 0);
    let bounds = UiRect::new(8, -8, 40, 32);
    let mut hits = vec![source_hit("contract.unrelated.textarea")?];
    let original = hits.clone();
    assert!(matches!(
        composer_bounds(&mut hits, bounds, &canvas, None),
        Err(ChatUiRuntimeError::MissingComposerBounds)
    ));
    assert_eq!(hits, original);
    let source = source_hit("chat.composer.input")?;
    assert_eq!(
        composer_bounds(&mut hits, bounds, &canvas, Some(source))?,
        bounds
    );
    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0], original[0]);
    assert_clipped_hit(&hits[1..]);
    assert_eq!(composer_bounds(&mut hits, bounds, &canvas, None)?, bounds);
    assert_eq!(hits[0], original[0]);
    assert_clipped_hit(&hits[1..]);
    Ok(())
}

#[test]
fn fully_clipped_input_has_no_hit_and_can_recover_to_a_visible_input()
-> Result<(), Box<dyn std::error::Error>> {
    let canvas = Canvas::new(64, 48, 0);
    let mut hits = Vec::new();
    for bounds in [
        UiRect::new(8, -40, 40, 32),
        UiRect::new(8, 48, 40, 32),
        UiRect::new(8, 8, 0, 32),
    ] {
        assert_eq!(composer_bounds(&mut hits, bounds, &canvas, None)?, bounds);
        assert!(hits.is_empty());
    }
    let bounds = UiRect::new(8, -8, 40, 32);
    assert_eq!(
        composer_bounds(
            &mut hits,
            bounds,
            &canvas,
            Some(source_hit("chat.composer.input")?)
        )?,
        bounds
    );
    assert_clipped_hit(&hits);
    Ok(())
}

fn assert_clipped_hit(hits: &[UiTreeNodeHit]) {
    assert_eq!(hits.len(), 1);
    assert_eq!(hits[0].node_id.as_str(), "chat.composer.input");
    let rect = hits[0].rect;
    assert_eq!((rect.x, rect.y, rect.width, rect.height), (8, 0, 40, 24));
}

fn source_hit(id: &str) -> Result<UiTreeNodeHit, Box<dyn std::error::Error>> {
    let mut session = ChatSession::new();
    session.set_provider_configured("unit-contract");
    let source = ChatUiSurface::from_render_model(&session.render_model());
    let runtime = ChatUiRuntime::light(&source)?;
    let input = UiNode::new(UiNodeKind::TextArea, "保持する raw draft")
        .stable_node_id(id)
        .width(UiDimension::px(TEXT_AREA_WIDTH))
        .height(UiDimension::px(TEXT_AREA_HEIGHT));
    runtime
        .renderer
        .document_node_hit_rects(
            &input,
            UiTreeRenderArea {
                x: 0,
                y: 0,
                width: DOCUMENT_WIDTH,
                height: usize::MAX,
                scroll_y: 0.0,
            },
        )
        .into_iter()
        .find(|hit| hit.node_id == *input.id())
        .ok_or_else(|| "real TextArea produced no document hit".into())
}
