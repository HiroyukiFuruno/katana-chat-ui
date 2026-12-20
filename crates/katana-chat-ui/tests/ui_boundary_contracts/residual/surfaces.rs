use super::{
    residual_fixtures as f,
    residual_helpers::{self as h, NORMAL, TestResult},
};
use katana_chat_ui::kuc::ChatUiRuntime;
use katana_chat_ui::{
    AgentActivityKind, ChatUiAction, ChatUiActionMapper, ChatUiActivitySurface, ChatUiSurface,
    ChatUiTreeBuilder,
};
use katana_ui_core::render_model::{UiDimension, UiHostActionPlan};

#[test]
fn empty_auxiliary_labels_keep_a_bounded_card_and_preserve_the_raw_surface() -> TestResult {
    let mut source = f::thinking()?;
    let message = source
        .message_list
        .messages
        .first_mut()
        .ok_or("message missing")?;
    message.body.clear();
    message.blocks.clear();
    message.activity = Some(ChatUiActivitySurface {
        kind: AgentActivityKind::Processing,
        label: String::new(),
    });
    let thinking = message.thinking.as_mut().ok_or("thinking missing")?;
    thinking.label.clear();
    thinking.entries.clear();
    let mut runtime = ChatUiRuntime::light(&source)?;
    let frame = runtime.render(&source, NORMAL)?;
    let card = h::node(frame.tree.root(), "chat.message.1").ok_or("empty card missing")?;
    let row = h::node(frame.tree.root(), "chat.message.1.row").ok_or("message row missing")?;
    assert!(
        matches!((&card.props().common.width, &row.props().common.width),
        (UiDimension::Px(card), UiDimension::Px(lane)) if *card > 0 && card <= lane)
    );
    assert_eq!(ChatUiTreeBuilder::build(&source)?.source(), &source);
    assert!(h::node(card, "chat.message.1.role").is_some());
    h::clipped(&frame);
    Ok(())
}

#[test]
fn thinking_completion_transitions_keep_the_same_builder_contract() -> TestResult {
    let mut source = f::thinking()?;
    for completed in [false, true, false] {
        source.message_list.messages[0]
            .thinking
            .as_mut()
            .ok_or("thinking missing")?
            .completed = completed;
        let tree = ChatUiTreeBuilder::build(&source)?;
        let thinking = h::node(tree.tree().root(), "chat.message.1.thinking")
            .ok_or("thinking node missing")?;
        let class = if completed {
            "message-thinking-completed"
        } else {
            "message-thinking-streaming"
        };
        assert_eq!(thinking.props().style_classes, [class]);
        assert_eq!(thinking.props().label, "思考 raw");
        let entries = h::node(tree.tree().root(), "chat.message.1.thinking.entries")
            .ok_or("entries missing")?;
        assert_eq!(entries.props().label, "entry 日本語🦀");
        assert_eq!(tree.source(), &source);
    }
    Ok(())
}

#[test]
fn optional_root_surfaces_transition_off_on_off_in_one_builder() -> TestResult {
    let mut source = f::history()?;
    for visible in [false, true, false] {
        set_optional(&mut source, visible);
        let tree = ChatUiTreeBuilder::build(&source)?;
        for id in ["chat.history", "chat.output-handoff", "chat.permission"] {
            assert_eq!(
                h::node(tree.tree().root(), id).is_some(),
                visible,
                "visibility mismatch for {id}"
            );
        }
        let actions = UiHostActionPlan::collect_from_root(tree.tree().root())
            .iter()
            .map(ChatUiActionMapper::from_host_action)
            .collect::<Result<Vec<_>, _>>()?;
        assert_optional_actions(&actions, visible);
        assert_eq!(tree.source(), &source);
    }
    Ok(())
}

fn set_optional(source: &mut ChatUiSurface, visible: bool) {
    source.history_panel.visible = visible;
    source.output_handoff.outputs = if visible { vec![f::output()] } else { vec![] };
    source.vendor_bar.permission_request = visible.then(f::permission);
}

fn assert_optional_actions(actions: &[ChatUiAction], visible: bool) {
    for expected in [
        ChatUiAction::SelectHistory {
            session_id: "raw-session/0 日本語".into(),
        },
        ChatUiAction::Output {
            output_id: 9,
            kind: katana_chat_ui::HostActionKind::Copy,
        },
        ChatUiAction::RespondPermission {
            request_id: 7,
            option_id: Some("allow/raw".into()),
        },
    ] {
        assert_eq!(
            actions.contains(&expected),
            visible,
            "typed visibility {expected:?}"
        );
    }
}
