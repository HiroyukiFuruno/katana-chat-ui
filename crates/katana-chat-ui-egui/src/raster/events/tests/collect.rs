use super::super::{Input, collect};
use eframe::egui;

fn frame(context: &egui::Context, events: Vec<egui::Event>, focus: Option<bool>) -> Vec<Input> {
    let mut inputs = Vec::new();
    let mut output = context.run_ui(
        egui::RawInput {
            screen_rect: Some(egui::Rect::from_min_size(
                egui::Pos2::ZERO,
                egui::vec2(200.0, 100.0),
            )),
            events,
            ..Default::default()
        },
        |ui| {
            let (_, response) =
                ui.allocate_exact_size(egui::vec2(100.0, 50.0), egui::Sense::click_and_drag());
            match focus {
                Some(true) => response.request_focus(),
                Some(false) => response.surrender_focus(),
                None => {}
            }
            inputs = collect(ui, &response);
        },
    );
    output.textures_delta.clear();
    inputs
}

#[test]
fn focused_keyboard_and_focus_loss_are_collected_from_the_host_frame() {
    let context = egui::Context::default();
    frame(&context, Vec::new(), Some(true));
    assert_eq!(
        frame(&context, vec![egui::Event::Text("input".into())], None),
        vec![Input::Text("input".into())]
    );
    assert!(frame(&context, Vec::new(), Some(false)).contains(&Input::FocusLost));
    assert!(
        frame(&context, vec![egui::Event::Text("ignored".into())], None)
            .iter()
            .all(|input| !matches!(input, Input::Text(_)))
    );
}

#[test]
fn dragging_and_wheel_events_are_collected_in_widget_coordinates() {
    let context = egui::Context::default();
    frame(&context, Vec::new(), None);
    let button = |position, pressed| egui::Event::PointerButton {
        pos: position,
        button: egui::PointerButton::Primary,
        pressed,
        modifiers: egui::Modifiers::default(),
    };
    let start = egui::pos2(10.0, 10.0);
    frame(
        &context,
        vec![egui::Event::PointerMoved(start), button(start, true)],
        None,
    );
    let moved = egui::pos2(40.0, 20.0);
    let inputs = frame(&context, vec![egui::Event::PointerMoved(moved)], None);
    assert!(inputs.contains(&Input::PointerDrag { x: 40.0, y: 20.0 }));
    let end = egui::pos2(150.0, 60.0);
    assert!(frame(&context, vec![button(end, false)], None).contains(&Input::PointerRelease));
    frame(&context, vec![egui::Event::PointerMoved(moved)], None);
    let inputs = frame(&context, vec![wheel()], None);
    assert!(inputs.iter().any(
        |input| matches!(input, Input::Scroll { x: 40.0, y: 20.0, delta_y, .. } if *delta_y < 0)
    ));
}

fn wheel() -> egui::Event {
    egui::Event::MouseWheel {
        unit: egui::MouseWheelUnit::Point,
        phase: egui::TouchPhase::Move,
        source: egui::MouseWheelSource::Unknown,
        delta: egui::vec2(0.0, 20.0),
        modifiers: egui::Modifiers::default(),
    }
}
