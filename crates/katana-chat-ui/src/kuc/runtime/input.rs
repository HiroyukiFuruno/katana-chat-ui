mod composer;
mod effects;
mod key;
mod pointer;
mod scroll;

use super::state::ChatUiRuntime;
use super::types::{
    ChatUiRuntimeEffect, ChatUiRuntimeError, ChatUiRuntimeFrame, ChatUiRuntimeInput,
    ChatUiRuntimeKey,
};

pub(super) fn dispatch(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    input: ChatUiRuntimeInput,
) -> Result<Vec<ChatUiRuntimeEffect>, ChatUiRuntimeError> {
    if matches!(&input, ChatUiRuntimeInput::ClipboardPaste(value) if value.is_empty()) {
        return Ok(Vec::new());
    }
    if !frame.composer.submit_enabled
        && matches!(
            input,
            ChatUiRuntimeInput::Key(ChatUiRuntimeKey::Enter { command: true, .. })
        )
    {
        return Ok(Vec::new());
    }
    if runtime.permission_open && blocks_input_behind_permission(&input) {
        return Ok(Vec::new());
    }
    let mut effects = Vec::new();
    reveal_input(runtime, &input, &mut effects);
    let input = pointer::dispatch(runtime, frame, input, &mut effects)?;
    let Some(input) = input else {
        return Ok(effects);
    };
    let input = scroll::dispatch(runtime, frame, input, &mut effects);
    if let Some(input) = input {
        composer::dispatch(runtime, input, &mut effects);
    }
    Ok(effects)
}

fn reveal_input(
    runtime: &mut ChatUiRuntime,
    input: &ChatUiRuntimeInput,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) {
    if reveal_only_inside_input(runtime, input)
        || runtime.permission_open
        || !runtime.composer.state().text_area.focused
    {
        return;
    }
    if matches!(
        input,
        ChatUiRuntimeInput::Text(_)
            | ChatUiRuntimeInput::Key(_)
            | ChatUiRuntimeInput::ClipboardPaste(_)
            | ChatUiRuntimeInput::ClipboardCut
            | ChatUiRuntimeInput::ImeComposition { .. }
            | ChatUiRuntimeInput::ImeCommit(_)
            | ChatUiRuntimeInput::ImeCommitRange { .. }
            | ChatUiRuntimeInput::ImeCancel
    ) {
        runtime.frame_scroll_y = None;
        runtime.reveal_composer = true;
        if runtime.open_dropdown.take().is_some() {
            runtime.dropdown_scroll_y = 0;
            effects.push(ChatUiRuntimeEffect::Repaint);
        }
    }
}

fn reveal_only_inside_input(runtime: &mut ChatUiRuntime, input: &ChatUiRuntimeInput) -> bool {
    let cancellation = matches!(
        input,
        ChatUiRuntimeInput::ImeCancel | ChatUiRuntimeInput::FocusLost
    );
    if cancellation {
        runtime.reveal_composer = true;
    }
    cancellation && (runtime.permission_open || matches!(input, ChatUiRuntimeInput::FocusLost))
}

fn blocks_input_behind_permission(input: &ChatUiRuntimeInput) -> bool {
    !matches!(
        input,
        ChatUiRuntimeInput::PointerPress { .. }
            | ChatUiRuntimeInput::Scroll { .. }
            | ChatUiRuntimeInput::ImeCancel
            | ChatUiRuntimeInput::FocusLost
    )
}

#[cfg(test)]
mod coverage_tests;
