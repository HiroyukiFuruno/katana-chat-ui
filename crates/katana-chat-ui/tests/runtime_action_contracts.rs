use katana_chat_ui::kuc::{
    ChatUiRuntime, ChatUiRuntimeError, ChatUiRuntimeFrame, ChatUiRuntimeInput,
    ChatUiRuntimeViewport,
};
use katana_chat_ui::{
    ChatSession, ChatUiActionError, ChatUiSurface, VendorUiOption, VendorUiPermissionRequest,
    VendorUiState,
};

const VIEWPORT: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(640, 480, 1.0);
const PERMISSION_ID: u64 = 7;
const OVERSIZED_PLACEHOLDER_LINES: usize = 1024;

fn permission_fixture()
-> Result<(ChatSession, ChatUiRuntime, ChatUiRuntimeFrame), Box<dyn std::error::Error>> {
    let mut session = ChatSession::new();
    session.set_provider_configured("fixture");
    let mut state = VendorUiState::for_vendor("claude-code");
    state.pending_permission = Some(VendorUiPermissionRequest {
        request_id: PERMISSION_ID,
        tool_call_id: None,
        title: Some("Approve action".into()),
        details: vec![],
        options: vec![VendorUiOption {
            id: "allow".into(),
            label: "Allow".into(),
        }],
    });
    session.set_vendor_ui_state(state);
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    Ok((session, runtime, frame))
}

#[test]
fn malformed_permission_action_payload_is_reported_without_resolving_request()
-> Result<(), Box<dyn std::error::Error>> {
    let (session, mut runtime, mut frame) = permission_fixture()?;
    let action = frame
        .action_hits
        .iter_mut()
        .find(|hit| hit.action.target.as_str() == "chat.permission.option.0")
        .ok_or("permission action missing")?;
    action.action.payload = "not-json".into();
    let x = action.rect.x as f32 + action.rect.width as f32 / 2.0;
    let y = action.rect.y as f32 + action.rect.height as f32 / 2.0;
    assert!(matches!(
        runtime.dispatch(
            &frame,
            ChatUiRuntimeInput::PointerPress {
                x,
                y,
                extend_selection: false
            }
        ),
        Err(ChatUiRuntimeError::Action(
            ChatUiActionError::InvalidPayload(_)
        ))
    ));
    assert!(session.vendor_ui_state().pending_permission.is_some());
    Ok(())
}

#[test]
fn disabled_permission_action_is_consumed_without_resolving_request()
-> Result<(), Box<dyn std::error::Error>> {
    let (session, mut runtime, mut frame) = permission_fixture()?;
    let action = frame
        .action_hits
        .iter_mut()
        .find(|hit| hit.action.target.as_str() == "chat.permission.option.0")
        .ok_or("permission action missing")?;
    action.action.enabled = false;
    let x = action.rect.x as f32 + action.rect.width as f32 / 2.0;
    let y = action.rect.y as f32 + action.rect.height as f32 / 2.0;
    let effects = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection: false,
        },
    )?;
    assert!(effects.is_empty());
    assert!(session.vendor_ui_state().pending_permission.is_some());
    Ok(())
}

#[test]
fn nonfinite_scale_is_reported_as_a_raster_error() -> Result<(), Box<dyn std::error::Error>> {
    let surface = ChatUiSurface::from_render_model(&ChatSession::new().render_model());
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let invalid = ChatUiRuntimeViewport {
        scale_factor: f32::NAN,
        ..VIEWPORT
    };
    assert!(matches!(
        runtime.render(&surface, invalid),
        Err(ChatUiRuntimeError::TextRaster(
            katana_ui_core::text_raster::PlatformTextRasterError::NonFiniteLayoutExtent
        ))
    ));
    Ok(())
}

#[test]
fn oversized_placeholder_propagates_raster_limit_error_after_empty_input_layout()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = ChatUiSurface::from_render_model(&ChatSession::new().render_model());
    surface.composer.placeholder = format!("{}visible", "\n".repeat(OVERSIZED_PLACEHOLDER_LINES));
    let mut runtime = ChatUiRuntime::light(&surface)?;
    assert!(matches!(
        runtime.render(&surface, VIEWPORT),
        Err(ChatUiRuntimeError::TextRaster(
            katana_ui_core::text_raster::PlatformTextRasterError::RasterTooLarge { .. }
        ))
    ));
    Ok(())
}
