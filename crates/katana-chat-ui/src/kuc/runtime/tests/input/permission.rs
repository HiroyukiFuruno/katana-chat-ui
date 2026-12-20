use super::super::super::{
    ChatUiRuntime, ChatUiRuntimeCompositionPhase, ChatUiRuntimeFrame, ChatUiRuntimeInput,
    ChatUiRuntimeKey,
};
use super::super::helpers::{VIEWPORT, focused_runtime, permission_surface, surface};

#[test]
fn permission_modal_blocks_keyboard_ime_clipboard_and_pointer_background_input()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = surface("draft");
    let mut runtime = focused_runtime(&surface)?;
    start_preedit(&mut runtime, &surface)?;
    surface.vendor_bar.permission_request = permission_surface().vendor_bar.permission_request;
    let modal_frame = runtime.render(&surface, VIEWPORT)?;
    let bounds = modal_frame.composer.bounds;
    let selection = (
        modal_frame.composer.text_surface.selection_start,
        modal_frame.composer.text_surface.selection_end,
    );
    for input in permission_blocked_inputs(bounds) {
        assert_modal_input_is_ignored(&mut runtime, &modal_frame, input)?;
    }
    assert_pending_composer_unchanged(&mut runtime, &surface, selection)?;
    cancel_preedit_and_lose_focus(&mut runtime, &surface)?;
    Ok(())
}

fn start_preedit(
    runtime: &mut ChatUiRuntime,
    surface: &crate::ChatUiSurface,
) -> Result<(), Box<dyn std::error::Error>> {
    let frame = runtime.render(surface, VIEWPORT)?;
    let _ = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::ImeComposition {
            phase: ChatUiRuntimeCompositionPhase::Start,
            preedit: "変換".to_string(),
            caret: "変".len(),
        },
    )?;
    Ok(())
}

fn permission_blocked_inputs(
    bounds: katana_ui_core::render_model::UiRect,
) -> Vec<ChatUiRuntimeInput> {
    let point = (bounds.x as f32 + 8.0, bounds.y as f32 + 8.0);
    vec![
        ChatUiRuntimeInput::Text("typed".to_string()),
        ChatUiRuntimeInput::ClipboardPaste("pasted".to_string()),
        ChatUiRuntimeInput::Key(ChatUiRuntimeKey::Backspace),
        ChatUiRuntimeInput::Key(ChatUiRuntimeKey::Enter {
            shift: false,
            command: false,
        }),
        ChatUiRuntimeInput::ImeComposition {
            phase: ChatUiRuntimeCompositionPhase::Update,
            preedit: "replacement".to_string(),
            caret: 4,
        },
        ChatUiRuntimeInput::ImeCommit("committed".to_string()),
        ChatUiRuntimeInput::ImeCommitRange {
            start_byte: 0,
            end_byte: 0,
            text: "range".to_string(),
        },
        ChatUiRuntimeInput::ClipboardCut,
        ChatUiRuntimeInput::ClipboardCopy,
        drag(point),
        ChatUiRuntimeInput::PointerRelease,
    ]
}

fn assert_modal_input_is_ignored(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    input: ChatUiRuntimeInput,
) -> Result<(), Box<dyn std::error::Error>> {
    assert!(runtime.dispatch(frame, input)?.is_empty());
    Ok(())
}

fn assert_pending_composer_unchanged(
    runtime: &mut ChatUiRuntime,
    surface: &crate::ChatUiSurface,
    selection: (usize, usize),
) -> Result<(), Box<dyn std::error::Error>> {
    let frame = runtime.render(surface, VIEWPORT)?;
    assert_eq!(runtime.composer.state().text_area.value, "draft");
    assert_eq!(
        (
            frame.composer.text_surface.selection_start,
            frame.composer.text_surface.selection_end
        ),
        selection
    );
    assert_eq!(
        frame
            .composer
            .text_surface
            .preedit
            .as_ref()
            .map(|preedit| preedit.text.as_str()),
        Some("変換")
    );
    Ok(())
}

fn cancel_preedit_and_lose_focus(
    runtime: &mut ChatUiRuntime,
    surface: &crate::ChatUiSurface,
) -> Result<(), Box<dyn std::error::Error>> {
    let frame = runtime.render(surface, VIEWPORT)?;
    let _ = runtime.dispatch(&frame, ChatUiRuntimeInput::ImeCancel)?;
    let frame = runtime.render(surface, VIEWPORT)?;
    assert!(frame.composer.text_surface.preedit.is_none());
    let _ = runtime.dispatch(&frame, ChatUiRuntimeInput::FocusLost)?;
    assert!(!runtime.composer.state().text_area.focused);
    Ok(())
}

fn drag((x, y): (f32, f32)) -> ChatUiRuntimeInput {
    ChatUiRuntimeInput::PointerDrag { x: x + 80.0, y }
}
