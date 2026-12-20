use super::super::helpers::{find_node, hit, long_markdown_surface, surface};
use super::{HEIGHT, INPUT_HEIGHT, LARGE_SCROLL, RECOVERY_HEIGHT, VERY_SHORT_HEIGHT, WIDTH};
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeInput, ChatUiRuntimeViewport};
use crate::{ChatSession, ChatUiSurface};
use katana_ui_core::render_model::UiNodeKind;

#[test]
fn very_short_document_flow_clips_composer_and_recovers_at_tall_height()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = finite_document_surface()?;
    let message_id = surface
        .message_list
        .messages
        .first()
        .ok_or("finite document must retain an assistant message")?
        .id;
    let message_node_id = format!("chat.message.{message_id}");
    let document_node_id = format!("{message_node_id}.body.0");
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let short = ChatUiRuntimeViewport::new(WIDTH, VERY_SHORT_HEIGHT, 1.0);
    let frame = runtime.render(&surface, short)?;

    assert!(find_node(frame.tree.root(), "chat.frame.scroll").is_some());
    assert!(find_node(frame.tree.root(), &message_node_id).is_some());
    assert!(find_node(frame.tree.root(), &document_node_id).is_some());
    assert_clipped_composer(&frame);

    let recovered = runtime.render(
        &surface,
        ChatUiRuntimeViewport::new(WIDTH, RECOVERY_HEIGHT, 1.0),
    )?;
    assert!(find_node(recovered.tree.root(), "chat.frame.scroll").is_none());
    assert!(find_node(recovered.tree.root(), "chat.frame.thread").is_some());
    assert!(find_node(recovered.tree.root(), &message_node_id).is_some());
    assert!(find_node(recovered.tree.root(), &document_node_id).is_some());
    assert_input(&recovered)?;
    assert_eq!(surface.composer.text, "retain this document draft");
    let input = find_node(recovered.tree.root(), "chat.composer.input")
        .ok_or("recovered composer input missing")?;
    assert_eq!(input.props().interaction.value, surface.composer.text);
    Ok(())
}

#[test]
fn very_short_history_flow_closes_without_leaking_its_panel_or_scroll_state()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = history_surface();
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let short = ChatUiRuntimeViewport::new(WIDTH, VERY_SHORT_HEIGHT, 1.0);
    let history = runtime.render(&surface, short)?;

    assert!(find_node(history.tree.root(), "chat.frame.scroll").is_some());
    assert!(find_node(history.tree.root(), "chat.history").is_some());
    assert!(find_node(history.tree.root(), "chat.frame.thread").is_none());
    assert_clipped_composer(&history);

    surface.history_panel.visible = false;
    let recovered = runtime.render(
        &surface,
        ChatUiRuntimeViewport::new(WIDTH, RECOVERY_HEIGHT, 1.0),
    )?;
    assert!(find_node(recovered.tree.root(), "chat.history").is_none());
    assert!(find_node(recovered.tree.root(), "chat.frame.scroll").is_none());
    assert!(find_node(recovered.tree.root(), "chat.frame.thread").is_some());
    assert_input(&recovered)?;
    Ok(())
}

#[test]
fn short_frame_keeps_input_visible_and_scrolls_back_to_the_header()
-> Result<(), Box<dyn std::error::Error>> {
    for scale in [1.0, 2.0] {
        let surface = long_markdown_surface()?;
        let mut runtime = ChatUiRuntime::light(&surface)?;
        let viewport = ChatUiRuntimeViewport::new(WIDTH, HEIGHT, scale);
        let frame = runtime.render(&surface, viewport)?;
        assert_input(&frame)?;
        let thread = find_node(frame.tree.root(), "chat.thread").ok_or("missing conversation")?;
        assert_eq!(thread.kind(), UiNodeKind::Column);
        assert!(find_node(frame.tree.root(), "chat.frame.scroll").is_some());
        let _ = runtime.dispatch(
            &frame,
            ChatUiRuntimeInput::Scroll {
                x: 0.0,
                y: 0.0,
                delta_x: 0,
                delta_y: -LARGE_SCROLL,
            },
        )?;
        let top = runtime.render(&surface, viewport)?;
        assert!(
            top.action_hits
                .iter()
                .any(|hit| hit.action.target.as_str() == "chat.chrome.new-chat")
        );
        assert_eq!(runtime.frame_scroll_y, Some(0));
    }
    Ok(())
}

fn assert_input(frame: &ChatUiRuntimeFrame) -> Result<(), Box<dyn std::error::Error>> {
    assert_input_hit(frame)?;
    let bounds = frame.composer.bounds;
    assert!(bounds.y >= 0);
    assert!(bounds.y.saturating_add_unsigned(bounds.height) <= frame.viewport.height as i32);
    Ok(())
}

fn assert_input_hit(frame: &ChatUiRuntimeFrame) -> Result<(), Box<dyn std::error::Error>> {
    let bounds = frame.composer.bounds;
    assert_eq!(bounds.height, INPUT_HEIGHT);
    let node = hit(&frame.node_hits, "chat.composer.input").ok_or("visible input hit missing")?;
    assert_eq!(node.rect.x as i32, bounds.x);
    assert_eq!(node.rect.y as i32, bounds.y);
    assert_eq!(node.rect.width as u32, bounds.width);
    assert_eq!(node.rect.height as u32, bounds.height);
    Ok(())
}

fn assert_clipped_composer(frame: &ChatUiRuntimeFrame) {
    let bounds = frame.composer.bounds;
    assert!(bounds.height <= INPUT_HEIGHT);
    assert!(bounds.y >= 0);
    assert!(bounds.y.saturating_add_unsigned(bounds.height) <= frame.viewport.height as i32);
}

fn history_surface() -> crate::ChatUiSurface {
    let mut surface = surface("history");
    surface.history_panel.visible = true;
    surface.history_panel.sessions = vec![crate::ChatUiHistorySessionSurface {
        session_id: "short-flow-history".to_string(),
        title: "Short flow history".to_string(),
        provider_id: surface.vendor_bar.active_vendor_id.clone(),
        provider_label: surface.vendor_bar.active_vendor_label.clone(),
        updated_at_label: "fixture".to_string(),
        preview: "A finite history entry for the real KUC flow tree.".to_string(),
    }];
    surface
}

fn finite_document_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
    let mut session = ChatSession::new();
    session.set_provider_configured("fixture");
    session.start_assistant_stream("## Finite document\n\nA short body.")?;
    session.finish_assistant_message()?;
    session.draft_mut().set_text("retain this document draft");
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}
