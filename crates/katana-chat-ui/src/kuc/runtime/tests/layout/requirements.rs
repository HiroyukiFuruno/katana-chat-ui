use super::super::super::{ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeInput};
use super::super::helpers::{VIEWPORT, find_node, surface};
use super::{action_hit, node_hit};
use crate::{AgentActivityKind, ChatAgentEvent, ChatSession, ChatUiSurface, ThinkingLog};
use katana_ui_core::raster_host::{Canvas, UiTreeRenderArea};
use katana_ui_core::render_model::UiDimension;

#[test]
fn context_usage_text_paints_complete_information_above_send()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = surface("hello");
    surface.usage.context_percentage = 50;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let usage = node_hit(&frame, "chat.composer.usage")?;
    let text = find_node(frame.tree.root(), "chat.composer.usage").ok_or("missing usage Text")?;
    let expected = format!(
        "{} / {} ({}%) {} {}",
        surface.usage.used_tokens,
        surface.usage.max_tokens,
        surface.usage.context_percentage,
        surface.usage.context_status,
        surface.usage.account_label
    );
    assert_eq!(text.kind(), katana_ui_core::render_model::UiNodeKind::Text);
    assert_eq!(text.props().label, expected);
    assert_eq!(text.props().accessibility_label, expected);
    assert_eq!(
        text.props()
            .text
            .spans
            .iter()
            .map(|span| span.text.as_str())
            .collect::<String>(),
        expected
    );
    assert!(usage.rect.x + usage.rect.width <= frame.viewport.width as usize);
    assert!(usage.rect.y + usage.rect.height <= action_hit(&frame, "Submit")?.rect.y);
    assert_node_glyphs_visible(&runtime, &frame, "chat.composer.usage")
}

#[test]
fn agent_response_width_is_independent_of_body_length() -> Result<(), Box<dyn std::error::Error>> {
    let surface = two_agent_response_surface()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let short_width = node_hit(&frame, "chat.message.2.body.0")?.rect.width;
    let composer_width = usize::try_from(frame.composer.bounds.width)?;
    assert_eq!(composer_width, short_width);
    scroll_conversation_to_end(&mut runtime, &frame)?;
    let scrolled = runtime.render(&surface, VIEWPORT)?;
    let long = node_hit(&scrolled, "chat.message.4.body.0")?;
    assert_eq!(short_width, long.rect.width);
    let scroll = find_node(scrolled.tree.root(), "chat.thread").ok_or("missing thread scroll")?;
    let props = &scroll.props().scroll_area;
    assert!(props.content_height > props.viewport_height);
    assert_eq!(props.content_height - props.viewport_height, props.offset_y);
    Ok(())
}

fn scroll_conversation_to_end(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    let thread =
        find_node(frame.tree.root(), "chat.frame.thread").ok_or("missing thread viewport")?;
    let common = &thread.props().common;
    let (
        UiDimension::Px(left),
        UiDimension::Px(top),
        UiDimension::Px(width),
        UiDimension::Px(height),
    ) = (
        &common.margin.left,
        &common.margin.top,
        &common.width,
        &common.height,
    )
    else {
        return Err("thread viewport requires actual pixel bounds".into());
    };
    let _ = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::Scroll {
            x: f32::from(*left) + f32::from(*width) / 2.0,
            y: f32::from(*top) + f32::from(*height) / 2.0,
            delta_x: 0,
            delta_y: i32::MAX,
        },
    )?;
    Ok(())
}

#[test]
fn thinking_execution_and_processing_stay_outside_response_width()
-> Result<(), Box<dyn std::error::Error>> {
    assert_auxiliary_width(processing_surface()?, "chat.message.1.activity")?;
    assert_auxiliary_width(executing_surface()?, "chat.message.1.activity")?;
    assert_auxiliary_width(thinking_surface()?, "chat.message.1.thinking")
}

#[test]
fn expanded_thinking_entries_remain_fully_visible() -> Result<(), Box<dyn std::error::Error>> {
    let mut session = configured_session();
    session.start_assistant_stream_with_thinking(
        "",
        ThinkingLog::running(
            "Thinking",
            vec!["Inspect context".into(), "Plan response".into()],
        ),
    )?;
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let entries = node_hit(&frame, "chat.message.1.thinking.entries")?;
    assert!(
        entries.rect.height >= 40,
        "two thinking lines must remain visible: {:?}",
        entries.rect
    );
    assert_node_glyphs_visible(&runtime, &frame, "chat.message.1.thinking.entries")
}

fn assert_node_glyphs_visible(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    node_id: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let entries = node_hit(frame, node_id)?;
    let node = find_node(frame.tree.root(), node_id).ok_or("missing thinking entries node")?;
    let mut expected = Canvas::new(640, 480, runtime.canvas_background);
    runtime.renderer.render(
        &mut expected,
        node,
        UiTreeRenderArea {
            x: entries.rect.x,
            y: entries.rect.y,
            width: entries.rect.width,
            height: entries.rect.height,
            scroll_y: 0.0,
        },
    );
    assert_glyph_pixels_visible(frame, &expected, runtime.canvas_background);
    Ok(())
}

fn assert_glyph_pixels_visible(frame: &ChatUiRuntimeFrame, expected: &Canvas, background: u32) {
    let mut glyph_pixels = 0;
    for (index, color) in expected.pixels().iter().enumerate() {
        if *color != background {
            glyph_pixels += 1;
            assert_eq!(
                *color, frame.rgba.pixels[index],
                "thinking glyph clipped at pixel {index}"
            );
        }
    }
    assert!(glyph_pixels > 0);
}

fn two_agent_response_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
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

fn processing_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
    let mut session = configured_session();
    session.start_assistant_stream("")?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

fn executing_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
    let mut session = configured_session();
    session.start_assistant_stream("")?;
    session.apply_agent_event(ChatAgentEvent::Activity {
        kind: AgentActivityKind::Executing,
    })?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

fn thinking_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
    let mut session = configured_session();
    session.start_assistant_stream_with_thinking(
        "",
        ThinkingLog::running("Thinking", vec!["Inspecting context".to_string()]),
    )?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

fn configured_session() -> ChatSession {
    let mut session = ChatSession::new();
    session.set_provider_configured("Claude Code");
    session
}

fn assert_auxiliary_width(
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
    super::scroll_settings(runtime, frame, -64)?;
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
