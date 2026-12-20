use super::{Input, Key, keyboard};
pub(super) use super::{char_byte_offset, composition, key_input};
use eframe::egui;
use katana_chat_ui::kuc::ChatUiRuntimeCompositionPhase as Phase;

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

#[path = "tests/collect.rs"]
mod collect_tests;
#[path = "tests/input_cases.rs"]
mod input_cases;
#[path = "tests/legacy_ime.rs"]
mod legacy_ime;
#[path = "tests/pointer_cases.rs"]
mod pointer_cases;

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
