use super::{RAW, TestResult, VIEWPORT};
use katana_chat_ui::kuc::{
    ChatUiRuntime, ChatUiRuntimeClipboard, ChatUiRuntimeEffect, ChatUiRuntimeFrame,
    ChatUiRuntimeInput as Input, ChatUiRuntimeKey as Key,
};
use katana_chat_ui::{ChatSession, ChatUiSurface};

pub(super) fn focused(
    selected: bool,
) -> TestResult<(ChatUiSurface, ChatUiRuntime, ChatUiRuntimeFrame)> {
    let mut session = ChatSession::new();
    session.set_provider_configured("empty-clipboard-contract");
    session.draft_mut().set_text(RAW);
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let first = runtime.render(&surface, VIEWPORT)?;
    focus_actual_input(&mut runtime, &first)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let _ = runtime.dispatch(&frame, Input::Key(Key::End))?;
    if selected {
        let _ = runtime.dispatch(&frame, Input::Key(Key::CommandA))?;
    }
    let frame = runtime.render(&surface, VIEWPORT)?;
    Ok((surface, runtime, frame))
}

fn focus_actual_input(runtime: &mut ChatUiRuntime, frame: &ChatUiRuntimeFrame) -> TestResult {
    let hit = frame
        .node_hits
        .iter()
        .find(|hit| hit.node_id.as_str() == "chat.composer.input")
        .ok_or("actual composer input hit missing")?
        .rect;
    let effects = runtime.dispatch(
        frame,
        Input::PointerPress {
            x: hit.x as f32 + hit.width as f32 / 2.0,
            y: hit.y as f32 + hit.height as f32 / 2.0,
            extend_selection: false,
        },
    )?;
    assert_no_draft_or_action(&effects);
    Ok(())
}

pub(super) fn assert_raw_empty_paste(selected: bool) -> TestResult {
    let (_, mut runtime, before) = focused(selected)?;
    assert!(
        runtime
            .dispatch(&before, Input::ClipboardPaste(String::new()))?
            .is_empty()
    );
    assert_copied_draft(&mut runtime, &before, RAW)
}

pub(super) fn selection(frame: &ChatUiRuntimeFrame) -> (usize, usize) {
    (
        frame.composer.text_surface.selection_start,
        frame.composer.text_surface.selection_end,
    )
}

pub(super) fn preedit(frame: &ChatUiRuntimeFrame) -> Option<&str> {
    frame
        .composer
        .text_surface
        .preedit
        .as_ref()
        .map(|value| value.text.as_str())
}

pub(super) fn assert_editor_preserved(before: &ChatUiRuntimeFrame, after: &ChatUiRuntimeFrame) {
    assert_eq!(selection(after), selection(before));
    assert_eq!(
        after.composer.text_surface.caret,
        before.composer.text_surface.caret
    );
    assert_eq!(preedit(after), preedit(before));
    assert_eq!(after.composer.bounds, before.composer.bounds);
    assert_eq!(
        after.composer.submit_enabled,
        before.composer.submit_enabled
    );
    assert_eq!(
        after
            .composer
            .text_surface
            .preedit
            .as_ref()
            .map(|value| value.caret),
        before
            .composer
            .text_surface
            .preedit
            .as_ref()
            .map(|value| value.caret)
    );
}

pub(super) fn assert_copied_draft(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    expected: &str,
) -> TestResult {
    assert_no_draft_or_action(&runtime.dispatch(frame, Input::Key(Key::CommandA))?);
    let effects = runtime.dispatch(frame, Input::ClipboardCopy)?;
    assert_no_draft_or_action(&effects);
    let writes: Vec<&str> = effects
        .iter()
        .filter_map(|effect| match effect {
            ChatUiRuntimeEffect::Clipboard(ChatUiRuntimeClipboard::Write(value)) => {
                Some(value.as_str())
            }
            _ => None,
        })
        .collect();
    assert_eq!(writes, [expected]);
    Ok(())
}

pub(super) fn assert_no_draft_or_action(effects: &[ChatUiRuntimeEffect]) {
    assert!(!effects.iter().any(|effect| matches!(
        effect,
        ChatUiRuntimeEffect::DraftChanged(_) | ChatUiRuntimeEffect::Action(_)
    )));
}

pub(super) fn assert_one_draft_and_no_action(effects: &[ChatUiRuntimeEffect], expected: &str) {
    let drafts: Vec<&str> = effects
        .iter()
        .filter_map(|effect| match effect {
            ChatUiRuntimeEffect::DraftChanged(value) => Some(value.as_str()),
            _ => None,
        })
        .collect();
    assert_eq!(drafts, [expected]);
    assert!(
        !effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Action(_)))
    );
}
