use katana_chat_ui::kuc::{
    ChatUiRuntimeCompositionPhase, ChatUiRuntimeInput as Input, ChatUiRuntimeViewport,
};

#[path = "empty_clipboard_paste_contracts/support.rs"]
mod support;
use support::{
    assert_copied_draft, assert_editor_preserved, assert_no_draft_or_action,
    assert_one_draft_and_no_action, assert_raw_empty_paste, focused, preedit, selection,
};

type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;
const RAW: &str = "日本語🦀";
const PREEDIT: &str = "変換";
const VIEWPORT: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(640, 480, 1.0);

#[test]
fn empty_paste_preserves_selected_and_unselected_draft_without_notification() -> TestResult {
    for selected in [false, true] {
        let (surface, mut runtime, before) = focused(selected)?;
        let original = surface.clone();
        let expected_start = if selected { 0 } else { RAW.len() };
        assert_eq!(selection(&before), (expected_start, RAW.len()));
        assert!(
            runtime
                .dispatch(&before, Input::ClipboardPaste(String::new()))?
                .is_empty()
        );
        let after = runtime.render(&surface, VIEWPORT)?;
        assert_editor_preserved(&before, &after);
        assert_eq!(surface, original);
        assert_raw_empty_paste(selected)?;
    }
    Ok(())
}

#[test]
fn empty_paste_preserves_active_preedit_selection_and_cancelled_draft() -> TestResult {
    let (surface, mut runtime, frame) = focused(true)?;
    let original = surface.clone();
    let effects = runtime.dispatch(
        &frame,
        Input::ImeComposition {
            phase: ChatUiRuntimeCompositionPhase::Start,
            preedit: PREEDIT.into(),
            caret: PREEDIT.len(),
        },
    )?;
    assert_no_draft_or_action(&effects);
    let before = runtime.render(&surface, VIEWPORT)?;
    assert_eq!(preedit(&before), Some(PREEDIT));
    assert!(
        runtime
            .dispatch(&before, Input::ClipboardPaste(String::new()))?
            .is_empty()
    );
    let after = runtime.render(&surface, VIEWPORT)?;
    assert_editor_preserved(&before, &after);
    assert_no_draft_or_action(&runtime.dispatch(&after, Input::ImeCancel)?);
    let cancelled = runtime.render(&surface, VIEWPORT)?;
    assert_eq!(preedit(&cancelled), None);
    assert_copied_draft(&mut runtime, &cancelled, RAW)?;
    assert_eq!(surface, original);
    Ok(())
}

#[test]
fn nonempty_paste_and_text_replace_selection_with_one_notification_no_submit() -> TestResult {
    for (input, expected) in [
        (Input::ClipboardPaste("貼付🦀".into()), "貼付🦀"),
        (Input::Text("通常入力".into()), "通常入力"),
    ] {
        let (mut surface, mut runtime, before) = focused(true)?;
        let effects = runtime.dispatch(&before, input)?;
        assert_one_draft_and_no_action(&effects, expected);
        surface.composer.text = expected.into();
        let after = runtime.render(&surface, VIEWPORT)?;
        assert_eq!(selection(&after), (expected.len(), expected.len()));
        assert_eq!(preedit(&after), None);
        assert_copied_draft(&mut runtime, &after, expected)?;
    }
    Ok(())
}
