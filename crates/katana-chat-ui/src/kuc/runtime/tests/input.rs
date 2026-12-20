#[path = "input/deletion.rs"]
mod deletion;
#[path = "input/ime.rs"]
mod ime;
#[path = "input/permission.rs"]
mod permission;

use super::super::{ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeInput, ChatUiRuntimeKey};
use super::helpers::{
    VIEWPORT, busy_composer_surface, focus, focused_runtime, has_clipboard, has_draft,
    submit_count, surface,
};

#[test]
fn enter_inserts_newline_and_command_enter_submits_once() -> Result<(), Box<dyn std::error::Error>>
{
    let surface = surface("hello");
    let mut runtime = focused_runtime(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let newline = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::Key(ChatUiRuntimeKey::Enter {
            shift: false,
            command: false,
        }),
    )?;

    assert!(has_draft(&newline, "hello\n"));
    assert_eq!(0, submit_count(&newline));
    let submit = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::Key(ChatUiRuntimeKey::Enter {
            shift: false,
            command: true,
        }),
    )?;
    assert_eq!(1, submit_count(&submit));
    Ok(())
}

#[test]
fn command_enter_does_not_submit_while_assistant_streams() -> Result<(), Box<dyn std::error::Error>>
{
    let surface = busy_composer_surface()?;
    let mut runtime = focused_runtime(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    for shift in [false, true] {
        let effects = runtime.dispatch(
            &frame,
            ChatUiRuntimeInput::Key(ChatUiRuntimeKey::Enter {
                shift,
                command: true,
            }),
        )?;
        assert_eq!(0, submit_count(&effects));
        assert!(effects.is_empty());
        assert_eq!(runtime.composer.state().text_area.value, "keep this draft");
    }
    Ok(())
}

#[test]
fn composer_scroll_crops_rasterized_multiline_draft() -> Result<(), Box<dyn std::error::Error>> {
    let draft = (0..32)
        .map(|line| format!("line {line:02}: visible text"))
        .collect::<Vec<_>>()
        .join("\n");
    let surface = surface(&draft);
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let before = runtime.render(&surface, VIEWPORT)?;
    let bounds = before.composer.bounds;
    let _ = runtime.dispatch(
        &before,
        ChatUiRuntimeInput::Scroll {
            x: bounds.x as f32 + 8.0,
            y: bounds.y as f32 + 8.0,
            delta_x: 0,
            delta_y: 40,
        },
    )?;
    let after = runtime.render(&surface, VIEWPORT)?;

    assert_eq!(40, after.composer.text_surface.viewport.scroll_y);
    assert!(composer_pixel_differences(&before, &after)? > 128);
    Ok(())
}

#[test]
fn unfocused_and_focus_lost_text_input_is_ignored() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("hello");
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;

    assert!(
        runtime
            .dispatch(&frame, ChatUiRuntimeInput::Text("!".to_string()))?
            .is_empty()
    );
    let _ = focus(&mut runtime, &surface)?;
    let focused_frame = runtime.render(&surface, VIEWPORT)?;
    let _ = runtime.dispatch(&focused_frame, ChatUiRuntimeInput::FocusLost)?;
    assert!(
        runtime
            .dispatch(
                &focused_frame,
                ChatUiRuntimeInput::Key(ChatUiRuntimeKey::Backspace)
            )?
            .is_empty()
    );
    Ok(())
}

fn composer_pixel_differences(
    before: &ChatUiRuntimeFrame,
    after: &ChatUiRuntimeFrame,
) -> Result<usize, Box<dyn std::error::Error>> {
    let bounds = before.composer.bounds;
    let left = usize::try_from(bounds.x.max(0))?;
    let top = usize::try_from(bounds.y.max(0))?;
    let width = bounds.width as usize;
    let height = bounds.height as usize;
    Ok((top..top.saturating_add(height))
        .flat_map(|y| (left..left.saturating_add(width)).map(move |x| (x, y)))
        .filter(|(x, y)| {
            let index = y
                .saturating_mul(before.rgba.width as usize)
                .saturating_add(*x);
            before.rgba.pixels.get(index) != after.rgba.pixels.get(index)
        })
        .count())
}

#[test]
fn selection_copy_and_cut_require_focus_and_selection() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("hello");
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;

    assert!(
        runtime
            .dispatch(&frame, ChatUiRuntimeInput::ClipboardCut)?
            .is_empty()
    );
    let _ = focus(&mut runtime, &surface)?;
    let focused_frame = runtime.render(&surface, VIEWPORT)?;
    assert!(
        runtime
            .dispatch(&focused_frame, ChatUiRuntimeInput::ClipboardCut)?
            .is_empty()
    );
    let _ = runtime.dispatch(
        &focused_frame,
        ChatUiRuntimeInput::Key(ChatUiRuntimeKey::CommandA),
    )?;
    let copy = runtime.dispatch(&focused_frame, ChatUiRuntimeInput::ClipboardCopy)?;

    assert!(has_clipboard(&copy, "hello"));
    let cut = runtime.dispatch(&focused_frame, ChatUiRuntimeInput::ClipboardCut)?;
    assert!(has_clipboard(&cut, "hello"));
    assert!(has_draft(&cut, ""));
    Ok(())
}
