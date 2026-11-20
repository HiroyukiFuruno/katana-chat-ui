use super::super::events::{event_input, is_paste, key_input_parts};
use floem::{
    event::Event,
    keyboard::{Key, Modifiers, NamedKey},
    kurbo::Point,
    pointer::{PointerButton, PointerInputEvent, PointerMoveEvent},
};
use katana_chat_ui::kuc::{ChatUiRuntimeInput as Input, ChatUiRuntimeKey as RuntimeKey};

#[test]
fn pointer_capture_only_drags_and_releases_the_active_primary_pointer() {
    let primary = PointerInputEvent {
        pos: Point::new(3.5, 4.5),
        button: PointerButton::Primary,
        modifiers: Modifiers::SHIFT,
        count: 1,
    };
    assert_eq!(
        event_input(&Event::PointerDown(primary.clone()), false),
        Some(Input::PointerPress {
            x: 3.5,
            y: 4.5,
            extend_selection: true
        })
    );
    assert_eq!(event_input(&Event::PointerUp(primary.clone()), false), None);
    assert_eq!(
        event_input(&Event::PointerUp(primary.clone()), true),
        Some(Input::PointerRelease)
    );
    let secondary = PointerInputEvent {
        button: PointerButton::Secondary,
        ..primary
    };
    assert_eq!(event_input(&Event::PointerDown(secondary), true), None);
}

#[test]
fn editing_keys_and_shortcuts_map_without_inserting_shortcut_text() {
    for (key, expected) in [
        ("C", Input::ClipboardCopy),
        ("X", Input::ClipboardCut),
        ("A", Input::Key(RuntimeKey::CommandA)),
    ] {
        assert_eq!(
            key_input_parts(&Key::Character(key.into()), Some(key), false, true, false),
            Some(expected)
        );
    }
    assert_eq!(
        key_input_parts(
            &Key::Character("字".into()),
            Some("字"),
            false,
            false,
            false
        ),
        Some(Input::Text("字".into()))
    );
    assert_eq!(
        key_input_parts(&Key::Character("x".into()), None, false, false, false),
        None
    );
    assert_eq!(
        key_input_parts(&Key::Named(NamedKey::Escape), None, false, false, false),
        None
    );
}

#[test]
fn enabling_native_ime_starts_an_empty_composition_before_preedit() {
    assert_eq!(
        event_input(&Event::ImeEnabled, false),
        Some(Input::ImeComposition {
            phase: katana_chat_ui::kuc::ChatUiRuntimeCompositionPhase::Start,
            preedit: String::new(),
            caret: 0,
        })
    );
}

#[test]
fn pointer_movement_requires_capture() {
    let movement = Event::PointerMove(PointerMoveEvent {
        pos: Point::new(3.5, 4.5),
        modifiers: Modifiers::empty(),
    });
    assert_eq!(event_input(&movement, false), None);
    assert_eq!(
        event_input(&movement, true),
        Some(Input::PointerDrag { x: 3.5, y: 4.5 })
    );
}

#[test]
fn disabling_ime_cancels_without_becoming_a_paste_shortcut() {
    assert_eq!(
        event_input(&Event::ImeDisabled, false),
        Some(Input::ImeCancel)
    );
    assert!(!is_paste(&Event::ImeDisabled));
}

#[test]
fn navigation_keys_keep_their_runtime_editing_semantics() {
    let cases = [
        (NamedKey::Backspace, RuntimeKey::Backspace),
        (NamedKey::Delete, RuntimeKey::Delete),
        (NamedKey::ArrowLeft, RuntimeKey::ArrowLeft),
        (NamedKey::ArrowRight, RuntimeKey::ArrowRight),
        (NamedKey::Home, RuntimeKey::Home),
        (NamedKey::End, RuntimeKey::End),
    ];
    for (key, expected) in cases {
        assert_eq!(
            key_input_parts(&Key::Named(key), None, false, false, false),
            Some(Input::Key(expected))
        );
    }
}
