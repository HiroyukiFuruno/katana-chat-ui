use super::STORYBOOK_VIEWPORT;
use super::fixtures::{narrow_japanese_markdown_surface, storybook_surface};
use super::ink::assert_node_ink_is_visible;
use super::ink::assert_second_line_is_rendered;
use super::message_geometry::{assert_message_content_fits_row, assert_thread_content_covers_rows};
use super::pixel::px;
use super::scroll::{assert_last_message_text_is_visible, dispatch_scroll_to_end};
use crate::kuc::runtime::tests::helpers::{find_node, hit};
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeViewport};
use crate::{ChatSession, ChatUiSurface, ThinkingLog};

#[test]
fn one_line_body_uses_measured_role_and_body_height() -> Result<(), Box<dyn std::error::Error>> {
    let mut session = ChatSession::new();
    session.set_provider_configured("Storybook fixture");
    session.draft_mut().set_text("hello");
    session.submit_draft()?;
    session.start_assistant_stream("world")?;
    session.finish_assistant_message()?;
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let mut runtime = ChatUiRuntime::light(&surface)?;

    let frame = runtime.render(&surface, STORYBOOK_VIEWPORT)?;
    for message_id in [1, 2] {
        let row = find_node(frame.tree.root(), &format!("chat.message.{message_id}.row"))
            .ok_or("missing one-line message row")?;
        let role = hit(&frame.node_hits, &format!("chat.message.{message_id}.role"))
            .ok_or("missing visible message role")?;
        let body = hit(
            &frame.node_hits,
            &format!("chat.message.{message_id}.body.0"),
        )
        .ok_or("missing one-line message body")?;
        assert!(role.rect.y + role.rect.height <= body.rect.y);
        assert_eq!(
            44.max(role.rect.height + body.rect.height + 12 + 12),
            px(&row.props().common.height)?,
            "role and body add their measured heights; card padding is counted once"
        );
    }
    Ok(())
}

#[test]
fn completed_empty_assistant_messages_keep_their_minimum_row_height()
-> Result<(), Box<dyn std::error::Error>> {
    for content in ["", " \n "] {
        let mut session = ChatSession::new();
        session.set_provider_configured("Storybook fixture");
        session.start_assistant_stream(content)?;
        session.finish_assistant_message()?;
        let surface = ChatUiSurface::from_render_model(&session.render_model());
        assert!(surface.message_list.messages[0].body.trim().is_empty());
        assert!(
            surface.message_list.messages[0]
                .status_label
                .trim()
                .is_empty()
        );
        assert!(surface.message_list.messages[0].activity.is_none());
        assert!(surface.message_list.messages[0].thinking.is_none());
        assert!(surface.message_list.messages[0].attachments.is_empty());
        assert!(surface.message_list.messages[0].outputs.is_empty());

        let mut runtime = ChatUiRuntime::light(&surface)?;
        let frame = runtime.render(&surface, STORYBOOK_VIEWPORT)?;
        let row = find_node(frame.tree.root(), "chat.message.1.row")
            .ok_or("missing empty assistant message row")?;
        assert_eq!(44, px(&row.props().common.height)?);
    }
    Ok(())
}

#[test]
fn storybook_japanese_prompt_fits_its_measured_message_row()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = storybook_surface()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, STORYBOOK_VIEWPORT)?;

    assert_message_content_fits_row(&runtime, &frame, 1)?;
    assert_thread_content_covers_rows(&frame, &[1, 2])?;
    assert_second_line_is_rendered(&runtime, &frame, "chat.message.1.body.0")?;
    Ok(())
}

#[test]
fn narrow_japanese_and_multiple_markdown_headings_fit_their_rows()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = narrow_japanese_markdown_surface()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let viewport = ChatUiRuntimeViewport::new(240, 420, 1.0);
    let frame = runtime.render(&surface, viewport)?;

    assert_message_content_fits_row(&runtime, &frame, 1)?;
    assert_message_content_fits_row(&runtime, &frame, 2)?;
    assert_thread_content_covers_rows(&frame, &[1, 2])?;
    Ok(())
}

#[test]
fn measured_multiline_content_remains_reachable_at_conversation_scroll_max()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = narrow_japanese_markdown_surface()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let viewport = ChatUiRuntimeViewport::new(240, 320, 1.0);
    let before = runtime.render(&surface, viewport)?;
    let scroll_id = if find_node(before.tree.root(), "chat.frame.scroll").is_some() {
        "chat.frame.scroll"
    } else {
        "chat.thread"
    };
    let scroll = find_node(before.tree.root(), scroll_id).ok_or("missing conversation scroll")?;
    assert!(scroll.props().scroll_area.content_height > scroll.props().scroll_area.viewport_height);

    let (x, y) = conversation_scroll_point(&before, scroll_id)?;
    dispatch_scroll_to_end(&mut runtime, &before, x, y)?;
    let after = runtime.render(&surface, viewport)?;
    let scroll = find_node(after.tree.root(), scroll_id).ok_or("missing scrolled conversation")?;
    let maximum = scroll
        .props()
        .scroll_area
        .content_height
        .saturating_sub(scroll.props().scroll_area.viewport_height);

    assert_eq!(
        maximum,
        scroll.props().scroll_area.offset_y,
        "runtime tree offset is {} and composer begins at {}",
        runtime.tree_scroll_y,
        after.composer.bounds.y
    );
    assert_last_message_text_is_visible(&runtime, &after, 2)?;
    Ok(())
}

fn conversation_scroll_point(
    frame: &ChatUiRuntimeFrame,
    scroll_id: &str,
) -> Result<(f32, f32), Box<dyn std::error::Error>> {
    if scroll_id == "chat.frame.scroll" {
        return Ok((0.5, frame.viewport.height as f32 / 2.0));
    }
    let thread = find_node(frame.tree.root(), "chat.frame.thread")
        .ok_or("missing actual conversation viewport")?;
    Ok((
        (px(&thread.props().common.margin.left)? + px(&thread.props().common.width)? / 2) as f32,
        (px(&thread.props().common.margin.top)? + px(&thread.props().common.height)? / 2) as f32,
    ))
}

#[test]
fn expanded_thinking_content_fits_its_measured_row() -> Result<(), Box<dyn std::error::Error>> {
    let mut session = ChatSession::new();
    session.set_provider_configured("Storybook fixture");
    session.start_assistant_stream_with_thinking(
        "",
        ThinkingLog::running(
            "長い推論の状態を確認します",
            vec![
                "最初の項目は画面幅に合わせて複数行へ折り返されます。".into(),
                "最後の項目もスクロール末尾まで表示されます。".into(),
            ],
        ),
    )?;
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, STORYBOOK_VIEWPORT)?;

    assert_message_content_fits_row(&runtime, &frame, 1)?;
    assert_thread_content_covers_rows(&frame, &[1])?;
    assert_node_ink_is_visible(&runtime, &frame, "chat.message.1.thinking.entries")?;
    Ok(())
}
