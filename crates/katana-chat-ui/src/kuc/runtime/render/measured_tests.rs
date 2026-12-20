use super::{ChatUiRuntime, ChatUiRuntimeError, ChatUiRuntimeViewport, ChatUiSurface, tree_raster};

#[test]
fn duplicate_message_blocks_normal_and_short_frame_before_paint()
-> Result<(), Box<dyn std::error::Error>> {
    let mut session = crate::ChatSession::new();
    session.set_provider_configured("KatanAgent");
    session.draft_mut().set_text("同じメッセージID");
    session.submit_draft()?;
    let mut surface = ChatUiSurface::from_render_model(&session.render_model());
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let message = surface
        .message_list
        .messages
        .first()
        .ok_or("missing message")?
        .clone();
    surface.message_list.messages.push(message);
    for height in [480, 32] {
        let viewport = ChatUiRuntimeViewport::new(640, height, 1.0);
        assert!(matches!(
            tree_raster(&mut runtime, &surface, viewport),
            Err(ChatUiRuntimeError::MissingMessageGeometry { .. })
        ));
    }
    surface.message_list.messages.pop();
    tree_raster(
        &mut runtime,
        &surface,
        ChatUiRuntimeViewport::new(640, 480, 1.0),
    )?;
    Ok(())
}
