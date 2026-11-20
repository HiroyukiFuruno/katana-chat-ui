use super::{composer, key};
use crate::kuc::runtime::{
    ChatUiRuntime, ChatUiRuntimeCompositionPhase, ChatUiRuntimeEffect, ChatUiRuntimeInput as Input,
    ChatUiRuntimeKey as Key,
};
use crate::{ChatSession, ChatUiSurface};
use katana_ui_core::text_surface::TextSurfaceAction;

fn runtime() -> Result<ChatUiRuntime, super::super::types::ChatUiRuntimeError> {
    let mut session = ChatSession::new();
    session.draft_mut().set_text("abc");
    ChatUiRuntime::light(&ChatUiSurface::from_render_model(&session.render_model()))
}

#[test]
fn unfocused_composer_rejects_native_text_ime_and_clipboard_edits()
-> Result<(), Box<dyn std::error::Error>> {
    let mut runtime = runtime()?;
    let inputs = [
        Input::Text("changed".into()),
        Input::ImeCommit("changed".into()),
        Input::ImeCommitRange {
            start_byte: 0,
            end_byte: 2,
            text: "changed".into(),
        },
        Input::ImeComposition {
            phase: ChatUiRuntimeCompositionPhase::Start,
            preedit: "変更".into(),
            caret: 6,
        },
        Input::ClipboardCopy,
        Input::ClipboardCut,
        Input::PointerRelease,
    ];
    for input in inputs {
        let mut effects = vec![];
        composer::dispatch(&mut runtime, input, &mut effects);
        assert!(effects.is_empty());
        assert_eq!(runtime.composer.state().text_area.value, "abc");
    }
    key::apply(&mut runtime, Key::Home, &mut vec![]);
    assert!(!runtime.composer.state().text_area.focused);
    Ok(())
}

#[test]
fn focused_native_text_and_navigation_preserve_grapheme_boundaries()
-> Result<(), Box<dyn std::error::Error>> {
    let mut runtime = runtime()?;
    let focus = runtime
        .composer
        .apply_action(TextSurfaceAction::SetFocus(true));
    assert!(focus.handled);
    let mut effects = vec![];
    key::apply(&mut runtime, Key::End, &mut effects);
    assert_eq!(runtime.composer.state().text_area.caret, 3);
    key::apply(&mut runtime, Key::ArrowLeft, &mut effects);
    assert_eq!(runtime.composer.state().text_area.caret, 2);
    key::apply(&mut runtime, Key::ArrowRight, &mut effects);
    assert_eq!(runtime.composer.state().text_area.caret, 3);
    key::apply(&mut runtime, Key::Home, &mut effects);
    composer::dispatch(&mut runtime, Input::Text("日".into()), &mut effects);
    assert_eq!(runtime.composer.state().text_area.value, "日abc");
    assert!(effects.iter().any(
        |effect| matches!(effect, ChatUiRuntimeEffect::DraftChanged(text) if text == "日abc")
    ));
    key::apply(&mut runtime, Key::ArrowLeft, &mut effects);
    assert_eq!(runtime.composer.state().text_area.caret, 0);
    key::apply(&mut runtime, Key::ArrowRight, &mut effects);
    assert_eq!(runtime.composer.state().text_area.caret, "日".len());
    Ok(())
}
