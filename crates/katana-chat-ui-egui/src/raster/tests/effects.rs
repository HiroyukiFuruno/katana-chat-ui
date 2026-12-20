use super::{super::apply_effects, Controller};
use eframe::egui;
use katana_chat_ui::{
    ChatUiAction,
    kuc::{ChatUiRuntimeClipboard as Clipboard, ChatUiRuntimeEffect as Effect},
};

#[test]
fn effects_update_draft_and_emit_clipboard_requests_without_accessing_the_os() {
    let context = egui::Context::default();
    let mut controller = Controller::default();
    let mut result = Ok(());
    let mut output = context.run_ui(egui::RawInput::default(), |ui| {
        let (_, response) = ui.allocate_exact_size(egui::vec2(100.0, 50.0), egui::Sense::click());
        result = apply_effects(
            ui,
            &response,
            &mut controller,
            vec![
                Effect::DraftChanged("draft".into()),
                Effect::Clipboard(Clipboard::Write("copied".into())),
                Effect::Clipboard(Clipboard::Read),
                Effect::FocusComposer,
                Effect::Repaint,
            ],
        );
    });
    assert_eq!(result, Ok(()));
    assert_eq!(controller.text, "draft");
    assert_clipboard_commands(&output);
    output.textures_delta.clear();
}

#[test]
fn callback_failure_stops_later_effects() {
    let context = egui::Context::default();
    let mut controller = Controller::default();
    let mut result = Ok(());
    let mut output = context.run_ui(egui::RawInput::default(), |ui| {
        let (_, response) = ui.allocate_exact_size(egui::vec2(100.0, 50.0), egui::Sense::click());
        result = apply_effects(
            ui,
            &response,
            &mut controller,
            vec![
                Effect::Action(ChatUiAction::RemoveAttachment { index: 0 }),
                Effect::DraftChanged("ignored".into()),
            ],
        );
    });
    assert_eq!(
        result,
        Err("host does not support removing attachments".into())
    );
    assert_eq!(controller.text, "");
    output.textures_delta.clear();
}

fn assert_clipboard_commands(output: &egui::FullOutput) {
    assert!(
        output.platform_output.commands.iter().any(
            |command| matches!(command, egui::OutputCommand::CopyText(text) if text == "copied")
        )
    );
    assert!(output.viewport_output.values().any(|viewport| {
        viewport
            .commands
            .iter()
            .any(|command| matches!(command, egui::ViewportCommand::RequestPaste))
    }));
}
