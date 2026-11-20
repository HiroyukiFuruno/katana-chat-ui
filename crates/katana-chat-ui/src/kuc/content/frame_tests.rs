#[test]
fn empty_body_thinking_width_and_collapsed_height_follow_visible_entries()
-> Result<(), Box<dyn std::error::Error>> {
    let mut session = crate::ChatSession::new();
    session.set_provider_configured("fixture");
    assert!(
        session
            .start_assistant_stream_with_thinking(
                "",
                crate::ThinkingLog::running("Thinking", vec!["longer visible entry".into()]),
            )
            .is_ok()
    );
    let mut surface = crate::ChatUiSurface::from_render_model(&session.render_model());
    let message = surface
        .message_list
        .messages
        .first_mut()
        .ok_or("missing thinking message")?;
    let expanded = super::thinking_line_count(message, 200);
    let expanded_width = super::auxiliary_width(message, 200).ok_or("missing expanded width")?;
    let thinking = message.thinking.as_mut().ok_or("missing thinking")?;
    thinking.expanded = false;
    assert!(super::thinking_line_count(message, 200) < expanded);
    assert!(super::auxiliary_width(message, 200).is_some_and(|width| width < expanded_width));
    Ok(())
}
