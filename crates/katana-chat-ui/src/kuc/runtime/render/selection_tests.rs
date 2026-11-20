use super::{ChatUiRuntime, ChatUiRuntimeError, measure_row};
use crate::{ChatSession, ChatUiSurface};
use katana_ui_core::render_model::{UiDimension, UiNode, UiNodeKind, UiVariant};

#[test]
fn empty_column_is_rejected_and_a_real_button_row_recovers_without_mutation()
-> Result<(), Box<dyn std::error::Error>> {
    let runtime = runtime()?;
    let empty = UiNode::new(UiNodeKind::Column, "").stable_node_id("contract.selection.row");
    let row = empty.clone().child(
        UiNode::new(UiNodeKind::Button, "選択 日本語")
            .stable_node_id("contract.selection.button")
            .variant(UiVariant::Outline)
            .width(UiDimension::px(44))
            .height(UiDimension::px(44)),
    );
    let original = row.clone();
    assert_eq!(measure_row(&runtime, &row, 120)?, 44);
    assert!(matches!(measure_row(&runtime, &empty, 120),
        Err(ChatUiRuntimeError::MissingMessageGeometry { message_id, component })
        if message_id == "contract.selection.row" && component == "selection row"));
    assert_eq!(measure_row(&runtime, &row, 120)?, 44);
    assert_eq!(measure_row(&runtime, &row, 0)?, 44);
    assert_eq!(row, original);
    Ok(())
}

fn runtime() -> Result<ChatUiRuntime, ChatUiRuntimeError> {
    let mut session = ChatSession::new();
    session.set_provider_configured("unit-contract");
    ChatUiRuntime::light(&ChatUiSurface::from_render_model(&session.render_model()))
}
