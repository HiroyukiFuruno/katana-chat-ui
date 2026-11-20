use super::{Input, Key, composition, keyboard};
use eframe::egui;

fn enter(command: bool, pressed: bool, repeat: bool) -> egui::Event {
    egui::Event::Key {
        key: egui::Key::Enter,
        physical_key: None,
        pressed,
        repeat,
        modifiers: egui::Modifiers {
            command,
            mac_cmd: command,
            ..Default::default()
        },
    }
}

#[test]
fn command_enter_repeat_cannot_dispatch_a_second_submission() {
    assert_eq!(
        keyboard(enter(true, true, false)),
        Some(Input::Key(Key::Enter {
            shift: false,
            command: true
        }))
    );
    assert_eq!(keyboard(enter(true, true, true)), None);
    assert_eq!(keyboard(enter(true, false, false)), None);
    assert_eq!(
        keyboard(enter(false, true, true)),
        Some(Input::Key(Key::Enter {
            shift: false,
            command: false
        }))
    );
}

#[test]
fn empty_preedit_cancels_composition() {
    assert_eq!(
        composition(egui::ImeEvent::Preedit {
            text: String::new(),
            active_range_chars: None,
        }),
        Some(Input::ImeCancel)
    );
}

#[test]
fn active_range_preserves_the_japanese_ime_caret() {
    assert_eq!(
        composition(egui::ImeEvent::Preedit {
            text: "日本語😀".to_string(),
            active_range_chars: Some(1..2),
        }),
        Some(Input::ImeComposition {
            phase: super::Phase::Update,
            preedit: "日本語😀".to_string(),
            caret: "日本".len(),
        })
    );
}

#[test]
fn active_range_preserves_the_emoji_ime_caret() {
    assert_eq!(
        composition(egui::ImeEvent::Preedit {
            text: "a😀b".to_string(),
            active_range_chars: Some(1..2),
        }),
        Some(Input::ImeComposition {
            phase: super::Phase::Update,
            preedit: "a😀b".to_string(),
            caret: "a😀".len(),
        })
    );
}

#[test]
fn ime_commit_preserves_japanese_text() {
    assert_eq!(
        composition(egui::ImeEvent::Commit("日本語".to_string())),
        Some(Input::ImeCommit("日本語".to_string()))
    );
}

#[test]
fn clipboard_os_event_payload_is_preserved() {
    assert_eq!(
        keyboard(egui::Event::Paste("本文\n続き".to_string())),
        Some(Input::ClipboardPaste("本文\n続き".to_string()))
    );
    assert_eq!(keyboard(egui::Event::Cut), Some(Input::ClipboardCut));
}

#[test]
fn navigation_and_editing_keys_preserve_runtime_semantics() {
    let cases = [
        (egui::Key::Backspace, Key::Backspace),
        (egui::Key::Delete, Key::Delete),
        (egui::Key::ArrowLeft, Key::ArrowLeft),
        (egui::Key::ArrowRight, Key::ArrowRight),
        (egui::Key::Home, Key::Home),
        (egui::Key::End, Key::End),
        (egui::Key::A, Key::CommandA),
    ];
    let command = egui::Modifiers {
        command: true,
        ..Default::default()
    };
    for (native, runtime) in cases {
        assert_eq!(super::key_input(native, command), Some(runtime));
    }
    assert_eq!(
        super::key_input(egui::Key::A, egui::Modifiers::default()),
        None
    );
    assert_eq!(super::key_input(egui::Key::Escape, command), None);
    assert_eq!(
        keyboard(egui::Event::Text("字😀".into())),
        Some(Input::Text("字😀".into()))
    );
    assert_eq!(keyboard(egui::Event::Copy), Some(Input::ClipboardCopy));
}

#[test]
fn preedit_without_a_selection_places_caret_at_the_end() {
    assert_eq!(
        composition(egui::ImeEvent::Preedit {
            text: "a😀".into(),
            active_range_chars: None,
        }),
        Some(Input::ImeComposition {
            phase: super::Phase::Update,
            preedit: "a😀".into(),
            caret: 5,
        })
    );
    assert_eq!(super::char_byte_offset("a😀", 99), 5);
    assert_eq!(
        composition(egui::ImeEvent::DeleteSurrounding {
            before_chars: 1,
            after_chars: 1
        }),
        None
    );
}

#[test]
fn pointer_mapping_uses_response_local_coordinates_and_rejects_other_buttons() {
    let context = egui::Context::default();
    let mut output = context.run_ui(egui::RawInput::default(), |ui| {
        let (_, response) =
            ui.allocate_exact_size(egui::vec2(100.0, 50.0), egui::Sense::click_and_drag());
        assert_response_pointer(&response);
    });
    output.textures_delta.clear();
}

mod collect;
mod legacy_ime;

fn pointer_event(pos: egui::Pos2, button: egui::PointerButton, pressed: bool) -> egui::Event {
    egui::Event::PointerButton {
        pos,
        button,
        pressed,
        modifiers: egui::Modifiers {
            shift: true,
            ..Default::default()
        },
    }
}

fn assert_response_pointer(response: &egui::Response) {
    let position = response.rect.min + egui::vec2(3.0, 4.0);
    assert_eq!(
        super::pointer(
            &pointer_event(position, egui::PointerButton::Primary, true),
            response
        ),
        Some(Input::PointerPress {
            x: 3.0,
            y: 4.0,
            extend_selection: true
        })
    );
    assert_eq!(
        super::pointer(
            &pointer_event(position, egui::PointerButton::Primary, false),
            response
        ),
        Some(Input::PointerRelease)
    );
    assert_eq!(
        super::pointer(
            &pointer_event(position, egui::PointerButton::Secondary, true),
            response
        ),
        None
    );
    assert_eq!(
        super::pointer(&egui::Event::PointerMoved(position), response),
        None
    );
}
