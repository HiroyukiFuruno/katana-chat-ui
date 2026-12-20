use super::super::super::helpers::VIEWPORT;
use super::super::node_hit;
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeInput};
use crate::{AgentActivityKind, ChatAgentEvent, ChatSession, ChatUiSurface, ThinkingLog};

pub(super) fn two_agent_response_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
    let mut session = configured_session();
    session.draft_mut().set_text("first request");
    session.submit_draft()?;
    session.start_assistant_stream("short reply")?;
    session.finish_assistant_message()?;
    session.draft_mut().set_text("second request");
    session.submit_draft()?;
    session
        .start_assistant_stream("a deliberately longer agent response for width verification")?;
    session.finish_assistant_message()?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

pub(super) fn processing_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
    let mut session = configured_session();
    session.start_assistant_stream("")?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

pub(super) fn executing_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
    let mut session = configured_session();
    session.start_assistant_stream("")?;
    session.apply_agent_event(ChatAgentEvent::Activity {
        kind: AgentActivityKind::Executing,
    })?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

pub(super) fn thinking_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
    let mut session = configured_session();
    session.start_assistant_stream_with_thinking(
        "",
        ThinkingLog::running("Thinking", vec!["Inspecting context".to_string()]),
    )?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

pub(super) fn configured_session() -> ChatSession {
    let mut session = ChatSession::new();
    session.set_provider_configured("Claude Code");
    session
}

pub(super) fn assert_auxiliary_width(
    surface: ChatUiSurface,
    node_id: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let node = node_hit(&frame, node_id)?;
    let composer_width = usize::try_from(frame.composer.bounds.width)?;
    assert!(
        node.rect.width < composer_width,
        "auxiliary node {node_id} width {} must be narrower than composer {composer_width}",
        node.rect.width
    );
    Ok(())
}

pub(super) fn assert_setting_selection(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    frame: &ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    super::super::scroll_settings(runtime, frame, -64)?;
    let restored = runtime.render(surface, VIEWPORT)?;
    let _ = press_setting_node(runtime, &restored, "chat.composer.control.0")?;
    let options = runtime.render(surface, VIEWPORT)?;
    let effects = press_setting_node(runtime, &options, "chat.composer.control.0.option.0")?;
    let control = surface
        .vendor_bar
        .controls
        .first()
        .ok_or("missing model control")?;
    let value = control.options.first().ok_or("missing option")?;
    assert_eq!(
        effects,
        vec![
            crate::kuc::ChatUiRuntimeEffect::Action(crate::ChatUiAction::SelectVendorControl {
                key: control.key.clone(),
                value: value.clone(),
            }),
            crate::kuc::ChatUiRuntimeEffect::Repaint
        ]
    );
    Ok(())
}

fn press_setting_node(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    id: &str,
) -> Result<Vec<crate::kuc::ChatUiRuntimeEffect>, Box<dyn std::error::Error>> {
    let (x, y) = node_hit(frame, id)?.rect.center_point();
    Ok(runtime.dispatch(
        frame,
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection: false,
        },
    )?)
}
