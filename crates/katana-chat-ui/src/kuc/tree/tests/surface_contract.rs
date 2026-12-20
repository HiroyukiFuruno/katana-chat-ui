use super::super::ChatUiTreeBuilder;
use super::control_contract::{
    assert_input_contract, assert_message_alignment, find_node, sample_surface,
};
use crate::{
    ChatOutputKind, ChatSession, ChatSessionError, ChatUiAction, ChatUiActionMapper,
    ChatUiOutputSurface, ChatUiSurface, FileCandidateOutput, HostActionKind, OutputStatus,
};
use katana_ui_core::render_model::{UiHostActionPlan, UiLayoutAxis, UiNode, UiNodeKind};

#[test]
fn tree_preserves_surface_and_projects_input_contract() -> Result<(), Box<dyn std::error::Error>> {
    let mut surface = sample_surface()?;
    surface.composer.send_available = false;
    surface.composer.send_enabled = false;
    surface.composer.stop_enabled = true;
    assert!(surface.composer.slash_launcher.visible);
    let tree = ChatUiTreeBuilder::build(&surface)?;

    assert_eq!(&surface, tree.source());
    assert_eq!("chat.root", tree.tree().root().id().as_str());
    assert_eq!(
        UiLayoutAxis::Vertical,
        tree.tree().root().props().common.layout_axis
    );
    assert_input_contract(&tree, &surface)?;
    assert_message_alignment(&tree, &surface)?;
    assert_message_card_contract(&tree, &surface)?;
    Ok(())
}

fn assert_message_card_contract(
    tree: &super::super::ChatUiTree,
    surface: &ChatUiSurface,
) -> Result<(), Box<dyn std::error::Error>> {
    for message in &surface.messages {
        let node_id = format!("chat.message.{}", message.id);
        let message = find_node(tree.tree().root(), &node_id)
            .ok_or_else(|| format!("message root must be rendered: {node_id}"))?;
        assert_eq!(UiNodeKind::Card, message.kind());
        assert_eq!(Some(16), message.props().common.child_indent);
    }
    Ok(())
}

#[test]
fn standard_tree_keeps_handoff_bound_to_session_output() -> Result<(), Box<dyn std::error::Error>> {
    let surface = output_handoff_surface()?;
    let tree = ChatUiTreeBuilder::build(&surface)?;
    let message_id = surface
        .message_list
        .messages
        .first()
        .ok_or("session output must retain its source message")?
        .id;
    let output = surface
        .output_handoff
        .outputs
        .first()
        .ok_or("session output must reach the handoff surface")?;
    let handoff_output_id = "chat.output-handoff.output.0";

    assert_eq!(surface.output_handoff.outputs.len(), 1);
    assert_eq!(output.source_message_id, message_id);
    assert_eq!(output.status, OutputStatus::Applied);
    assert!(find_node(tree.tree().root(), "chat.output-handoff").is_some());
    assert!(find_node(tree.tree().root(), handoff_output_id).is_some());
    assert_output_contract(tree.tree().root(), handoff_output_id, output)?;
    Ok(())
}

fn output_handoff_surface() -> Result<ChatUiSurface, ChatSessionError> {
    let mut session = ChatSession::new();
    session.set_provider_configured("unit-contract");
    let message_id = session.start_assistant_stream("Generated document")?;
    session.finish_assistant_message()?;
    let output_id = session.add_output(
        message_id,
        ChatOutputKind::FileCandidate(FileCandidateOutput::new(
            "generated.md",
            "text/markdown",
            "# Generated document",
        )),
    )?;
    session.set_output_status(output_id, OutputStatus::Applied)?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

fn assert_output_contract(
    root: &UiNode,
    output_node_id: &str,
    output: &ChatUiOutputSurface,
) -> Result<(), Box<dyn std::error::Error>> {
    let output_node = find_node(root, output_node_id)
        .ok_or_else(|| format!("output node must be rendered: {output_node_id}"))?;
    let status_node = find_node(output_node, &format!("{output_node_id}.status"))
        .ok_or_else(|| format!("output status must be rendered: {output_node_id}"))?;
    assert_eq!(status_node.props().label, "適用済み");
    let expected = ChatUiAction::Output {
        output_id: output.id,
        kind: HostActionKind::UndoChange,
    };
    assert!(output.actions.iter().any(|action| {
        action.output_id == output.id && action.kind == HostActionKind::UndoChange
    }));
    let has_expected_action = UiHostActionPlan::collect_from_root(output_node)
        .iter()
        .map(ChatUiActionMapper::from_host_action)
        .collect::<Result<Vec<_>, _>>()?
        .contains(&expected);
    assert!(has_expected_action);
    Ok(())
}
