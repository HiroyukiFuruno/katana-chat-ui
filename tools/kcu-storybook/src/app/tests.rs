use super::StorybookApp;
use crate::scenario::{STORYBOOK_HISTORY_ID, seeded_session};
use katana_chat_ui::{MessageRole, MessageStatus};
use katana_chat_ui_egui::EguiChatController;

#[test]
fn submit_clears_draft_and_adds_completed_fixture_response() -> Result<(), String> {
    let mut app = StorybookApp::new(seeded_session()?, false);
    app.composer_text_mut().push_str(" 日本語入力");
    app.submit()?;

    let surface = app.surface();
    let latest = surface
        .messages
        .last()
        .ok_or("Storybook fixture response is missing")?;
    assert!(surface.composer.text.is_empty());
    assert_eq!(latest.role, MessageRole::Assistant);
    assert_eq!(latest.status, MessageStatus::Complete);
    Ok(())
}

#[test]
fn vendor_selection_includes_local_katanagent() -> Result<(), String> {
    let mut app = StorybookApp::new(seeded_session()?, false);
    app.select_vendor("katanagent".to_string());
    assert_eq!(app.surface().vendor_bar.active_vendor_id, "katanagent");
    Ok(())
}

#[test]
fn model_selection_updates_the_rendered_control() -> Result<(), String> {
    let mut app = StorybookApp::new(seeded_session()?, false);
    app.select_vendor("codex-cli".to_string());
    app.select_control("model".to_string(), "gpt-5.5".to_string());

    let surface = app.surface();
    let control = surface
        .vendor_bar
        .controls
        .iter()
        .find(|control| control.key == "model")
        .ok_or("Storybook model control is missing")?;
    assert_eq!(control.value, "gpt-5.5");
    Ok(())
}

#[test]
fn selecting_storybook_history_resets_the_fixture_and_closes_history() -> Result<(), String> {
    let mut app = StorybookApp::new(seeded_session()?, false);
    app.history();
    assert!(app.surface().history_panel.visible);

    app.select_history(STORYBOOK_HISTORY_ID.to_string())?;

    let surface = app.surface();
    assert!(!surface.history_panel.visible);
    assert!(surface.composer.text.is_empty());
    assert_eq!(surface.messages.len(), 2);
    Ok(())
}
