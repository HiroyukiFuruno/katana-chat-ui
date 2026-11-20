use super::{
    residual_fixtures as f,
    residual_helpers::{self as h, NORMAL, SHORT, TestResult},
};
use katana_chat_ui::kuc::{ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeViewport};
use katana_chat_ui::{ChatUiAction, ChatUiActionMapper, ChatUiSurface, HostActionKind};
use katana_ui_core::render_model::UiNode;

#[test]
fn valid_history_uses_the_short_flow_and_keeps_empty_and_typed_session_contracts() -> TestResult {
    for viewport in [NORMAL, SHORT] {
        for empty in [false, true] {
            history_case(viewport, empty)?;
        }
    }
    Ok(())
}

fn history_case(viewport: ChatUiRuntimeViewport, empty: bool) -> TestResult {
    let mut source = f::history()?;
    if empty {
        source.history_panel.sessions.clear();
    }
    let mut runtime = ChatUiRuntime::light(&source)?;
    let first = runtime.render(&source, viewport)?;
    assert_history(&first, viewport, empty);
    if !empty {
        visit_sessions(&mut runtime, &source, viewport, &first)?;
    }
    assert!(source.history_panel.visible);
    Ok(())
}

fn assert_history(first: &ChatUiRuntimeFrame, viewport: ChatUiRuntimeViewport, empty: bool) {
    assert_eq!(h::scroll(first).is_ok(), viewport.height == SHORT.height);
    assert!(h::node(first.tree.root(), "chat.history").is_some());
    assert_eq!(
        h::node(first.tree.root(), "chat.history.empty-label").is_some(),
        empty
    );
    assert!(
        first.action_hits.iter().all(|hit| !hit
            .action
            .target
            .as_str()
            .starts_with("chat.message."))
    );
    h::clipped(first);
}

fn visit_sessions(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    first: &ChatUiRuntimeFrame,
) -> TestResult {
    h::action(
        runtime,
        first,
        ChatUiAction::SelectHistory {
            session_id: "raw-session/0 日本語".into(),
        },
    )?;
    let last = seek(
        runtime,
        source,
        viewport,
        ChatUiAction::SelectHistory {
            session_id: "raw-session/2 日本語".into(),
        },
    )?;
    h::action(
        runtime,
        &last,
        ChatUiAction::SelectHistory {
            session_id: "raw-session/2 日本語".into(),
        },
    )?;
    h::clipped(&last);
    Ok(())
}

#[test]
fn valid_output_handoff_keeps_raw_status_owner_and_action_in_normal_and_short_flow() -> TestResult {
    for viewport in [NORMAL, SHORT] {
        let mut source = f::thinking()?;
        source.output_handoff.outputs = vec![f::output()];
        let mut runtime = ChatUiRuntime::light(&source)?;
        let expected = ChatUiAction::Output {
            output_id: 9,
            kind: HostActionKind::Copy,
        };
        let visible = seek(&mut runtime, &source, viewport, expected.clone())?;
        let handoff =
            h::node(visible.tree.root(), "chat.output-handoff").ok_or("handoff lost in flow")?;
        assert!(has_label(handoff, "handoff raw 日本語🦀"));
        assert!(has_label(handoff, "適用待ち"));
        assert_eq!(source.output_handoff.outputs[0].source_message_id, 1);
        h::action(&mut runtime, &visible, expected)?;
        h::clipped(&visible);
    }
    Ok(())
}

fn seek(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    expected: ChatUiAction,
) -> TestResult<ChatUiRuntimeFrame> {
    let first = runtime.render(source, viewport)?;
    if let Ok(props) = h::scroll(&first) {
        let steps = props.content_height / 40 + 2;
        h::wheel(runtime, &first, (0.0, 0.0), -100_000)?;
        for _ in 0..steps {
            let frame = runtime.render(source, viewport)?;
            if full_action(&frame, &expected) {
                return Ok(frame);
            }
            h::wheel(runtime, &frame, (0.0, 0.0), 40)?;
        }
        return Err(format!("unreachable public action {expected:?}").into());
    }
    assert!(
        full_action(&first, &expected),
        "normal action missing: {expected:?}"
    );
    Ok(first)
}

fn full_action(frame: &ChatUiRuntimeFrame, expected: &ChatUiAction) -> bool {
    frame.action_hits.iter().any(|hit| {
        ChatUiActionMapper::from_host_action(&hit.action).is_ok_and(|action| &action == expected)
            && hit.rect.height >= 44
            && hit.rect.y + hit.rect.height <= frame.viewport.height as usize
    })
}

fn has_label(root: &UiNode, label: &str) -> bool {
    root.props().label == label || root.children().iter().any(|child| has_label(child, label))
}
