use super::StorybookApp;
use crate::scenario::seeded_session;
use eframe::egui;
use katana_chat_ui::{ChatSession, CommandLaunchKind, HostActionKind};
use katana_chat_ui_egui::EguiChatController;

#[test]
fn attachment_and_new_chat_actions_preserve_the_fixture_contract() -> Result<(), String> {
    let mut app = StorybookApp::new(seeded_session()?, false);
    app.attach();
    assert_eq!(app.session.draft().attachments.len(), 1);
    assert!(
        matches!(&app.session.draft().attachments[0], katana_chat_ui::Attachment::Text(text) if text.label == "storybook.md")
    );
    app.remove_attachment(0)?;
    assert!(app.session.draft().attachments.is_empty());
    assert!(app.remove_attachment(0).is_err());
    app.history();
    app.composer_text_mut().push_str("unsent draft");
    app.new_chat();
    assert!(!app.history_visible);
    assert!(app.session.draft().text.is_empty());
    assert!(app.error.is_none());
    Ok(())
}

#[test]
fn invalid_actions_report_errors_without_dispatching_provider_work() -> Result<(), String> {
    let mut app = StorybookApp::new(seeded_session()?, false);
    assert!(app.stop().is_err());
    assert!(app.select_history("missing".into()).is_err());
    assert!(
        app.select_slash_command("unknown".into(), CommandLaunchKind::Skill)
            .is_err()
    );
    assert!(app.output(42, HostActionKind::ApplyDiff).is_err());
    app.select_vendor("unsupported".into());
    assert_eq!(
        app.error.as_deref(),
        Some("unsupported Storybook vendor: unsupported")
    );
    app.select_vendor("github-copilot".into());
    assert!(app.error.is_none());
    assert_eq!(
        app.session.vendor_ui_state().active_vendor_id,
        "github-copilot"
    );
    Ok(())
}

#[test]
fn unconfigured_submit_keeps_the_unsent_message() {
    let mut unconfigured = StorybookApp::new(ChatSession::new(), false);
    unconfigured.session.draft_mut().set_text("未送信");
    assert_eq!(
        unconfigured.submit(),
        Err("provider is not configured".into())
    );
    assert_eq!(unconfigured.session.draft().text, "未送信");
}

#[test]
fn control_choices_validate_options_and_keep_previous_values_on_failure() -> Result<(), String> {
    let mut app = StorybookApp::new(seeded_session()?, false);
    let mut state = app.session.vendor_ui_state().clone();
    state.mode_options = vec!["plan".into()];
    state.thinking_options = vec!["high".into()];
    state.permission_options = vec!["ask".into()];
    app.session.set_vendor_ui_state(state);
    for (key, value) in [
        ("mode", "plan"),
        ("thinking", "high"),
        ("permission", "ask"),
    ] {
        app.select_control_value(key.into(), value.into())?;
    }
    let state = app.session.vendor_ui_state().clone();
    assert_eq!(state.selected_mode.as_deref(), Some("plan"));
    assert_eq!(state.selected_thinking.as_deref(), Some("high"));
    assert_eq!(state.selected_permission.as_deref(), Some("ask"));
    assert!(
        app.select_control_value("permission".into(), "unavailable".into())
            .is_err()
    );
    assert!(
        app.select_control_value("unknown".into(), "value".into())
            .is_err()
    );
    assert_eq!(app.session.vendor_ui_state(), &state);
    Ok(())
}

#[test]
fn stopping_an_active_fixture_response_finishes_the_stream() -> Result<(), String> {
    let mut app = StorybookApp::new(seeded_session()?, false);
    app.session
        .start_assistant_stream("partial reply")
        .map_err(|it| it.to_string())?;
    app.stop()?;
    assert!(app.stop().is_err());
    assert_eq!(
        app.surface().messages.last().map(|it| &it.status),
        Some(&katana_chat_ui::MessageStatus::Complete)
    );
    Ok(())
}

#[test]
fn headless_ui_renders_and_closes_smoke_after_two_frames() -> Result<(), String> {
    let context = egui::Context::default();
    let mut frame = eframe::Frame::_new_kittest();
    let mut app = StorybookApp::new(seeded_session()?, true);
    for expected in [1, 2] {
        let input = egui::RawInput {
            screen_rect: Some(egui::Rect::from_min_size(
                egui::Pos2::ZERO,
                egui::vec2(1280.0, 900.0),
            )),
            ..Default::default()
        };
        let mut output = context.run_ui(input, |ui| {
            eframe::App::ui(&mut app, ui, &mut frame);
        });
        assert_eq!(app.smoke_frames, Some(expected));
        let close = output
            .viewport_output
            .values()
            .flat_map(|it| &it.commands)
            .any(|it| matches!(it, egui::ViewportCommand::Close));
        assert_eq!(close, expected == 2);
        assert!(app.error.is_none());
        assert!(!output.shapes.is_empty());
        output.textures_delta.clear();
    }
    Ok(())
}

#[test]
fn headless_ui_reports_texture_limit_error_and_keeps_interactive_mode_open() -> Result<(), String> {
    let context = egui::Context::default();
    let mut frame = eframe::Frame::_new_kittest();
    let mut app = StorybookApp::new(seeded_session()?, false);
    let input = egui::RawInput {
        screen_rect: Some(egui::Rect::from_min_size(
            egui::Pos2::ZERO,
            egui::vec2(4096.0, 900.0),
        )),
        max_texture_side: Some(2048),
        ..Default::default()
    };
    let mut output = context.run_ui(input, |ui| {
        eframe::App::ui(&mut app, ui, &mut frame);
    });
    assert!(
        app.error
            .as_deref()
            .is_some_and(|it| it.contains("texture limit"))
    );
    assert!(app.smoke_frames.is_none());
    assert!(
        !output
            .viewport_output
            .values()
            .flat_map(|it| &it.commands)
            .any(|it| matches!(it, egui::ViewportCommand::Close))
    );
    output.textures_delta.clear();
    Ok(())
}
