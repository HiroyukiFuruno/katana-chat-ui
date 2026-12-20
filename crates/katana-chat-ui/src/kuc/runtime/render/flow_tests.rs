use super::{ChatUiRuntime, ChatUiRuntimeError, ChatUiRuntimeViewport, FrameGeometry};
use crate::{ChatSession, ChatUiSurface};
use katana_ui_core::raster_host::{UiTreeNodeHit, UiTreeRenderArea};
use katana_ui_core::render_model::{UiDimension, UiEdgeInsets, UiNode, UiNodeKind, UiPosition};

const CONTROL_SIDE: u16 = 1024;
const FRAME_SIDE: u16 = 2048;
const OVERFLOW_MARGIN: usize = 4096;
const RIGHT_MARGIN: u16 = 1;

#[test]
fn real_document_input_x_overflow_is_atomic_and_normal_area_recovers()
-> Result<(), Box<dyn std::error::Error>> {
    let (surface, mut runtime) = fixture()?;
    let tree = composer_tree();
    let width = usize::try_from(i32::MAX)? + OVERFLOW_MARGIN;
    let hits = document_hits(&runtime, &tree, area(width, 0));
    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0].rect.x, width - usize::from(CONTROL_SIDE) - 1);
    assert!(hits[0].rect.x > usize::try_from(i32::MAX)?);
    assert_eq!(hits[0].node_id.as_str(), "chat.composer.input");
    println!(
        "negative input x={} width={}",
        hits[0].rect.x, hits[0].rect.width
    );
    assert_missing(measure(&mut runtime, &surface, &hits));
    assert_eq!(runtime.frame_scroll_y, None);
    assert_eq!(runtime.flow_panel, None);
    let normal = document_hits(&runtime, &tree, area(usize::from(FRAME_SIDE), 0));
    assert_eq!(normal[0].rect.x, usize::from(CONTROL_SIDE) - 1);
    let layout = measure(&mut runtime, &surface, &normal)?;
    assert_recovered(&layout);
    Ok(())
}

#[test]
fn real_document_input_y_overflow_is_atomic_and_normal_area_recovers()
-> Result<(), Box<dyn std::error::Error>> {
    let (surface, mut runtime) = fixture()?;
    let tree = composer_tree();
    let origin = usize::try_from(i64::from(i32::MAX) + 1)?;
    let hits = document_hits(&runtime, &tree, area(usize::from(FRAME_SIDE), origin));
    let input = hits
        .iter()
        .find(|hit| hit.node_id.as_str() == "chat.composer.input")
        .ok_or("composer input hit missing")?;
    assert_eq!(input.rect.y, origin);
    assert_missing(measure(&mut runtime, &surface, &hits));
    assert_eq!(runtime.frame_scroll_y, None);
    assert_eq!(runtime.flow_panel, None);
    let normal = document_hits(&runtime, &tree, area(usize::from(FRAME_SIDE), 0));
    let layout = measure(&mut runtime, &surface, &normal)?;
    assert_recovered(&layout);
    Ok(())
}

#[test]
fn real_document_submit_bottom_overflow_recovers_at_normal_origin()
-> Result<(), Box<dyn std::error::Error>> {
    let (_, runtime) = fixture()?;
    let tree = control(UiNodeKind::Button, "chat.composer.submit");
    let origin = usize::try_from(u64::from(u32::MAX) + 1)?;
    let hits = document_hits(&runtime, &tree, area(usize::from(CONTROL_SIDE), origin));
    assert_eq!(hits.len(), 1);
    assert_eq!(
        (hits[0].rect.y, hits[0].rect.height),
        (origin, usize::from(CONTROL_SIDE))
    );
    assert_eq!(
        hits[0].rect.y + hits[0].rect.height,
        origin + usize::from(CONTROL_SIDE)
    );
    println!(
        "negative submit y={} height={} bottom={}",
        hits[0].rect.y,
        hits[0].rect.height,
        hits[0].rect.y + hits[0].rect.height
    );
    assert_missing(super::content_height(&hits));
    let normal = document_hits(&runtime, &tree, area(usize::from(CONTROL_SIDE), 0));
    assert_eq!(normal.len(), 1);
    assert_eq!(normal[0].rect.y, 0);
    assert_eq!(
        super::content_height(&normal)?,
        u32::from(CONTROL_SIDE) + super::GUTTER
    );
    Ok(())
}

fn fixture() -> Result<(ChatUiSurface, ChatUiRuntime), Box<dyn std::error::Error>> {
    let mut session = ChatSession::new();
    session.set_provider_configured("unit-contract");
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let runtime = ChatUiRuntime::light(&surface)?;
    Ok((surface, runtime))
}

fn composer_tree() -> UiNode {
    UiNode::new(UiNodeKind::Stack, "")
        .height(UiDimension::px(FRAME_SIDE))
        .child(
            control(UiNodeKind::TextArea, "chat.composer.input")
                .position(UiPosition::Absolute)
                .margin(margins(0)),
        )
        .child(
            control(UiNodeKind::Button, "chat.composer.submit")
                .position(UiPosition::Absolute)
                .margin(margins(RIGHT_MARGIN)),
        )
}

fn control(kind: UiNodeKind, id: &str) -> UiNode {
    UiNode::new(kind, "")
        .stable_node_id(id)
        .width(UiDimension::px(CONTROL_SIDE))
        .height(UiDimension::px(CONTROL_SIDE))
}

fn margins(bottom: u16) -> UiEdgeInsets {
    UiEdgeInsets {
        top: UiDimension::px(0),
        right: UiDimension::px(RIGHT_MARGIN),
        bottom: UiDimension::px(bottom),
        left: UiDimension::px(0),
    }
}

fn area(width: usize, y: usize) -> UiTreeRenderArea {
    UiTreeRenderArea {
        x: 0,
        y,
        width,
        height: usize::from(FRAME_SIDE),
        scroll_y: 0.0,
    }
}

fn document_hits(
    runtime: &ChatUiRuntime,
    tree: &UiNode,
    area: UiTreeRenderArea,
) -> Vec<UiTreeNodeHit> {
    runtime.renderer.document_node_hit_rects(tree, area)
}

fn assert_missing<T>(result: Result<T, ChatUiRuntimeError>) {
    assert!(
        matches!(result, Err(ChatUiRuntimeError::MissingMessageGeometry { message_id, component }) if message_id == "chat.root" && component == "flow layout")
    );
}

fn measure(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    hits: &[UiTreeNodeHit],
) -> Result<super::FlowLayout, ChatUiRuntimeError> {
    let viewport = ChatUiRuntimeViewport::new(u32::from(FRAME_SIDE), u32::from(FRAME_SIDE), 1.0);
    let geometry = FrameGeometry::from_viewport(viewport.width, viewport.height, 1, 0);
    super::measured(runtime, surface, viewport, hits, geometry)
}

fn assert_recovered(layout: &super::FlowLayout) {
    assert_eq!(layout.composer_bounds.x, i32::from(CONTROL_SIDE) - 1);
    assert_eq!(
        layout.input_hit.as_ref().map(|hit| hit.node_id.as_str()),
        Some("chat.composer.input")
    );
    assert_eq!(
        layout.content_height,
        u32::from(FRAME_SIDE - RIGHT_MARGIN) + super::GUTTER
    );
}
