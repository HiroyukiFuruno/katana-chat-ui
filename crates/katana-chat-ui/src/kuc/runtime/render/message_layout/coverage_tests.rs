use super::{ChatUiRuntimeError, MessageLayoutIndex, message_node_indexes};
use crate::{ChatSession, ChatUiSurface};
use katana_ui_core::render_model::{
    UiCommonProps, UiDimension, UiEdgeInsets, UiNode, UiNodeKind, UiPosition,
};
use std::collections::HashMap;

const ROW_HEIGHT: u32 = 20;
const THREAD_TOP: u32 = 10;

fn surface() -> Result<ChatUiSurface, crate::ChatSessionError> {
    let mut session = ChatSession::new();
    session.set_provider_configured("fixture");
    session.start_assistant_stream("content")?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

fn index() -> MessageLayoutIndex {
    MessageLayoutIndex {
        rows: HashMap::new(),
        row_heights: vec![Some(ROW_HEIGHT)],
        flow_nodes: HashMap::new(),
        bottom_padding: vec![Some(2)],
        empty_cards: vec![false],
        thread_top: Some(THREAD_TOP),
    }
}

fn assert_component(result: Result<(), ChatUiRuntimeError>, expected: &str) {
    assert!(
        matches!(result, Err(ChatUiRuntimeError::MissingMessageGeometry { component, .. }) if component == expected)
    );
}

#[test]
fn missing_assigned_row_card_or_thread_geometry_is_rejected()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = surface()?;
    let mut geometry = index();
    geometry.row_heights[0] = None;
    assert_component(geometry.validate_geometry(&surface), "assigned row height");
    assert!(
        matches!(geometry.row_tops(&surface), Err(ChatUiRuntimeError::MissingMessageGeometry { component, .. }) if component == "assigned row height")
    );
    geometry.row_heights[0] = Some(ROW_HEIGHT);
    geometry.bottom_padding[0] = None;
    assert_component(geometry.validate_geometry(&surface), "card node");
    geometry.bottom_padding[0] = Some(2);
    geometry.thread_top = None;
    assert_component(geometry.validate_geometry(&surface), "assigned thread top");
    assert!(geometry.row_tops(&surface).is_err());
    Ok(())
}

#[test]
fn content_bounds_are_required_except_for_empty_cards() {
    let mut geometry = index();
    assert!(
        matches!(geometry.measured_row_height(1, 0, 10, None, 18), Err(ChatUiRuntimeError::MissingMessageGeometry { component, .. }) if component == "rendered content bounds")
    );
    geometry.empty_cards[0] = true;
    assert_eq!(
        geometry.measured_row_height(1, 0, 10, None, 18).ok(),
        Some(18)
    );
    geometry.bottom_padding[0] = None;
    assert!(
        matches!(geometry.measured_row_height(1, 0, 10, Some(30), 18), Err(ChatUiRuntimeError::MissingMessageGeometry { component, .. }) if component == "card bottom padding")
    );
}

#[test]
fn row_measurement_saturates_and_never_shrinks_below_minimum() {
    let geometry = index();
    assert_eq!(
        geometry.measured_row_height(1, 0, 10, Some(11), 18).ok(),
        Some(18)
    );
    assert_eq!(
        geometry
            .measured_row_height(1, 0, 0, Some(u32::MAX), 18)
            .ok(),
        Some(u16::MAX)
    );
}

fn card(id: u64, bottom_padding: UiDimension) -> UiNode {
    UiNode::new(UiNodeKind::Card, "")
        .stable_node_id(format!("chat.message.{id}"))
        .common(UiCommonProps::default().padding(UiEdgeInsets {
            bottom: bottom_padding,
            ..UiEdgeInsets::default()
        }))
}

#[test]
fn nonfixed_card_padding_reports_the_missing_geometry_component()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = surface()?;
    let (_, cards) = message_node_indexes(&surface);
    let id = surface.message_list.messages[0].id;
    let mut geometry = index();
    assert!(
        matches!(geometry.visit(&card(id, UiDimension::Auto), &cards, None), Err(ChatUiRuntimeError::MissingMessageGeometry { component, .. }) if component == "fixed card padding")
    );
    Ok(())
}

#[test]
fn geometry_traversal_skips_out_of_flow_children_and_unassigned_rows()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = surface()?;
    let (rows, cards) = message_node_indexes(&surface);
    let id = surface.message_list.messages[0].id;
    let mut geometry = index();
    geometry.rows = rows;
    let child = UiNode::new(UiNodeKind::Text, "floating")
        .stable_node_id("floating")
        .common(UiCommonProps::default().position(UiPosition::Absolute))
        .child(UiNode::new(UiNodeKind::Text, "excluded").stable_node_id("excluded"));
    let card = card(id, UiDimension::px(2)).child(child);
    geometry.visit(&card, &cards, None)?;
    assert!(!geometry.flow_nodes.contains_key("floating"));
    assert!(!geometry.flow_nodes.contains_key("excluded"));
    let row = UiNode::new(UiNodeKind::Row, "")
        .stable_node_id(format!("chat.message.{id}.row"))
        .common(UiCommonProps::default().height(UiDimension::Auto));
    geometry.row_heights[0] = None;
    geometry.visit(&row, &cards, None)?;
    assert_eq!(geometry.row_heights[0], None);
    Ok(())
}
