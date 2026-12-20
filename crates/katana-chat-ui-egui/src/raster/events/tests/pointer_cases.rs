use super::{Input, Key, assert_response_pointer, composition, keyboard};
use eframe::egui;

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
