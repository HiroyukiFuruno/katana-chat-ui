use super::{DRAFT, INSERT, VIEWPORT};
use katana_chat_ui::kuc::{
    ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeError, ChatUiRuntimeFrame, ChatUiRuntimeInput,
};
use katana_chat_ui::{ChatSession, ChatUiSurface, VendorUiState};

pub(super) fn surface() -> ChatUiSurface {
    let mut session = ChatSession::new();
    session.set_provider_configured("fixture");
    session.draft_mut().set_text(DRAFT);
    session.set_vendor_ui_state(
        VendorUiState::for_vendor("claude-code")
            .with_available_vendors(vec!["claude-code".into(), "codex-cli".into()])
            .with_models(vec!["model-a".into(), "model-b".into()], "model-a"),
    );
    ChatUiSurface::from_render_model(&session.render_model())
}

pub(super) fn press(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    id: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let hit = frame
        .node_hits
        .iter()
        .find(|hit| hit.node_id.as_str() == id)
        .ok_or_else(|| format!("missing target {id}"))?;
    let effects = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::PointerPress {
            x: hit.rect.x as f32 + hit.rect.width as f32 / 2.0,
            y: hit.rect.y as f32 + hit.rect.height as f32 / 2.0,
            extend_selection: false,
        },
    )?;
    assert!(
        !effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Action(_)))
    );
    Ok(())
}

pub(super) fn assert_geometry_error(
    result: Result<ChatUiRuntimeFrame, ChatUiRuntimeError>,
    expected_id: &str,
    expected_component: &str,
) {
    let error = result.err();
    assert!(
        matches!(&error,
            Some(ChatUiRuntimeError::MissingMessageGeometry { message_id, component })
            if message_id == expected_id && component == expected_component
        ),
        "expected bounded geometry error, got {error:?}"
    );
}

pub(super) fn assert_edit_closes_panel(
    trigger: &str,
    input: ChatUiRuntimeInput,
) -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface();
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let initial = runtime.render(&surface, VIEWPORT)?;
    press(&mut runtime, &initial, "chat.composer.input")?;
    let focused = runtime.render(&surface, VIEWPORT)?;
    press(&mut runtime, &focused, trigger)?;
    let open = runtime.render(&surface, VIEWPORT)?;
    assert!(panel_visible(&open));
    assert_draft_effects(&runtime.dispatch(&open, input)?)?;
    let closed = runtime.render(&surface, VIEWPORT)?;
    assert!(!panel_visible(&closed));
    assert_eq!(surface.composer.text, DRAFT);
    Ok(())
}

fn panel_visible(frame: &ChatUiRuntimeFrame) -> bool {
    frame.node_hits.iter().any(|hit| {
        hit.node_id.as_str().contains("provider-option.")
            || hit.node_id.as_str() == "chat.composer.control.0.label"
    })
}

fn assert_draft_effects(effects: &[ChatUiRuntimeEffect]) -> Result<(), Box<dyn std::error::Error>> {
    assert!(effects.iter().all(|effect| matches!(
        effect,
        ChatUiRuntimeEffect::DraftChanged(_) | ChatUiRuntimeEffect::Repaint
    )));
    let changed = effects
        .iter()
        .find_map(|effect| match effect {
            ChatUiRuntimeEffect::DraftChanged(value) => Some(value),
            _ => None,
        })
        .ok_or("missing draft change")?;
    assert_eq!(changed, &format!("{DRAFT}{INSERT}"));
    assert_eq!(
        effects
            .iter()
            .filter(|effect| matches!(effect, ChatUiRuntimeEffect::DraftChanged(_)))
            .count(),
        1
    );
    Ok(())
}
