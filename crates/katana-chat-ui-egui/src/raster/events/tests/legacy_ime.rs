use super::super::{Input, Phase, keyboard};
use eframe::egui;

#[test]
fn obsolete_ime_lifecycle_notifications_are_not_editing_input() {
    for wire in [r#""Enabled""#, r#""Disabled""#] {
        let actual = serde_json::from_str::<egui::ImeEvent>(wire)
            .map(|event| {
                let encoded = serde_json::to_string(&event).ok();
                (encoded, keyboard(egui::Event::Ime(event)))
            })
            .ok();
        assert_eq!(actual, Some((Some(wire.to_string()), None)));
    }
}

#[test]
fn legacy_lifecycle_preserves_japanese_composition_and_regular_text() {
    let wires = [
        r#""Enabled""#,
        r#"{"Preedit":{"text":"日本語","active_range_chars":{"start":1,"end":2}}}"#,
        r#"{"Commit":"日本語"}"#,
        r#""Disabled""#,
    ];
    let actual = wires.map(|wire| {
        serde_json::from_str::<egui::ImeEvent>(wire)
            .map(|event| keyboard(egui::Event::Ime(event)))
            .ok()
    });
    assert_eq!(actual, expected_composition());
    assert_eq!(
        keyboard(egui::Event::Text("a😀".to_string())),
        Some(Input::Text("a😀".to_string()))
    );
}

fn expected_composition() -> [Option<Option<Input>>; 4] {
    [
        Some(None),
        Some(Some(Input::ImeComposition {
            phase: Phase::Update,
            preedit: "日本語".to_string(),
            caret: "日本".len(),
        })),
        Some(Some(Input::ImeCommit("日本語".to_string()))),
        Some(None),
    ]
}
