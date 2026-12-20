use super::residual_helpers::{self as h, SHORT, TestResult};
use katana_chat_ui::ChatUiSurface;
use katana_chat_ui::kuc::{
    ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeInput, ChatUiRuntimeKey,
};

#[test]
fn wheel_on_or_beyond_exclusive_edges_keeps_the_current_short_frame() -> TestResult {
    let surface = h::attached_surface();
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, SHORT)?;
    let before = h::scroll(&frame)?.offset_y;
    for (x, y) in [
        (SHORT.width as f32, 0.0),
        (0.0, SHORT.height as f32),
        (-1.0, 0.0),
    ] {
        let effects = runtime.dispatch(
            &frame,
            ChatUiRuntimeInput::Scroll {
                x,
                y,
                delta_x: 0,
                delta_y: if before > 0 { -32 } else { 32 },
            },
        )?;
        assert!(effects.is_empty());
    }
    assert_eq!(
        h::scroll(&runtime.render(&surface, SHORT)?)?.offset_y,
        before
    );
    Ok(())
}

#[test]
fn short_input_wheel_scrolls_inside_without_moving_the_outer_frame() -> TestResult {
    let mut source = h::attached_surface();
    source.composer.text = (0..20)
        .map(|n| format!("raw line {n} 日本語"))
        .collect::<Vec<_>>()
        .join("\n");
    let mut runtime = ChatUiRuntime::light(&source)?;
    let first = h::focused(&mut runtime, &source, SHORT)?;
    let before = h::scroll(&first)?.offset_y;
    let bounds = first.composer.bounds;
    h::wheel(
        &mut runtime,
        &first,
        ((bounds.x + 10) as f32, (bounds.y + 10) as f32),
        20,
    )?;
    let after = runtime.render(&source, SHORT)?;
    assert_eq!(h::scroll(&after)?.offset_y, before);
    assert!(
        after.composer.text_surface.viewport.scroll_y
            > first.composer.text_surface.viewport.scroll_y
    );
    assert_eq!(after.composer.layout.text(), source.composer.text);
    h::clipped(&after);
    Ok(())
}

#[test]
fn edits_follow_the_caret_after_wheel_events_on_the_previous_frame() -> TestResult {
    for delta in [-100_000, 100_000] {
        edited_frame(delta)?;
    }
    Ok(())
}

fn edited_frame(delta: i32) -> TestResult {
    let mut source = h::attached_surface();
    source.chrome.title = "公開操作の検証\n編集状態\nスクロール\n履歴の表示\n入力の表示".into();
    let mut runtime = ChatUiRuntime::light(&source)?;
    let focused = h::focused(&mut runtime, &source, SHORT)?;
    h::no_actions(&runtime.dispatch(&focused, ChatUiRuntimeInput::Key(ChatUiRuntimeKey::End))?);
    let previous = runtime.render(&source, SHORT)?;
    let props = h::scroll(&previous)?;
    let maximum = props.content_height.saturating_sub(props.viewport_height);
    let caret = previous.composer.text_surface.selection.caret;
    assert!(
        i64::from(caret.y) + i64::from(caret.height) + i64::from(props.offset_y)
            > i64::from(SHORT.height)
    );
    let expected = format!("{}追加", source.composer.text);
    h::changed(
        &runtime.dispatch(&previous, ChatUiRuntimeInput::Text("追加".into()))?,
        &expected,
    );
    source.composer.text = expected.clone();
    h::wheel(&mut runtime, &previous, (0.0, 0.0), delta)?;
    let after = runtime.render(&source, SHORT)?;
    assert_followed(&after, delta, maximum, &expected)
}

fn assert_followed(
    after: &ChatUiRuntimeFrame,
    delta: i32,
    maximum: u32,
    expected: &str,
) -> TestResult {
    let offset = h::scroll(after)?.offset_y;
    assert!(
        if delta < 0 {
            offset > 0
        } else {
            offset < maximum
        },
        "caret must be revealed after old-frame wheel delta={delta}, offset={offset}, maximum={maximum}"
    );
    assert_eq!(after.composer.layout.text(), expected);
    h::caret_visible(after);
    h::clipped(after);
    Ok(())
}

#[test]
fn partly_visible_input_retains_the_actual_public_hit_and_pointer_focus() -> TestResult {
    let mut source = h::attached_surface();
    let mut runtime = ChatUiRuntime::light(&source)?;
    let clipped = partial_frame(&mut runtime, &source)?;
    assert_partial_hit(&clipped)?;
    type_after_partial_focus(&mut runtime, &clipped, &mut source)?;
    let focused = runtime.render(&source, SHORT)?;
    assert_eq!(focused.composer.layout.text(), source.composer.text);
    h::caret_visible(&focused);
    h::clipped(&focused);
    Ok(())
}

fn partial_frame(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
) -> TestResult<ChatUiRuntimeFrame> {
    let initial = runtime.render(source, SHORT)?;
    h::no_actions(&runtime.dispatch(&initial, ChatUiRuntimeInput::FocusLost)?);
    let first = runtime.render(source, SHORT)?;
    assert_eq!(first.composer.bounds.y, 16);
    h::wheel(runtime, &first, (0.0, 0.0), 48)?;
    runtime.render(source, SHORT).map_err(Into::into)
}

fn assert_partial_hit(clipped: &ChatUiRuntimeFrame) -> TestResult {
    let record = &clipped.composer.text_surface;
    assert_eq!(record.surface_bounds.y, -32);
    assert_eq!(clipped.composer.bounds.height, 56);
    assert_eq!(record.viewport_bounds, clipped.composer.bounds);
    let hit = clipped
        .node_hits
        .iter()
        .find(|hit| hit.node_id.as_str() == "chat.composer.input")
        .ok_or("partial input public hit missing")?;
    assert_eq!(
        (hit.rect.x, hit.rect.y, hit.rect.width, hit.rect.height),
        (16, 0, 208, 56)
    );
    Ok(())
}

fn type_after_partial_focus(
    runtime: &mut ChatUiRuntime,
    clipped: &ChatUiRuntimeFrame,
    source: &mut ChatUiSurface,
) -> TestResult {
    h::no_actions(&runtime.dispatch(
        clipped,
        ChatUiRuntimeInput::PointerPress {
            x: 24.0,
            y: 20.0,
            extend_selection: false,
        },
    )?);
    h::no_actions(&runtime.dispatch(clipped, ChatUiRuntimeInput::Key(ChatUiRuntimeKey::End))?);
    let expected = format!("{}X", source.composer.text);
    h::changed(
        &runtime.dispatch(clipped, ChatUiRuntimeInput::Text("X".into()))?,
        &expected,
    );
    source.composer.text = expected;
    Ok(())
}
