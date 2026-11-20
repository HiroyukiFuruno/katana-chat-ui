use eframe::egui;
use katana_chat_ui::ChatUiAction;

#[path = "runtime_error_contracts/helpers.rs"]
mod helpers;
use helpers::{Harness, assert_no_frame_upload, key, placeholder_error, surface};

const DRAFT: &str = "保持する draft";
const OVERSIZED_TITLE_LINES: usize = 4096;
const OVERSIZED_PLACEHOLDER_LINES: usize = 1024;

#[test]
fn initial_surface_measurement_error_reaches_host_without_actions_or_draft_loss()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = surface(DRAFT);
    surface.chrome.title = "長い日本語の会話\n".repeat(OVERSIZED_TITLE_LINES);
    let original = surface.clone();
    let mut harness = Harness::new(DRAFT);
    let (result, output) = harness.frame(&surface, Vec::new());
    let error = result
        .err()
        .ok_or("oversized title unexpectedly rendered")?;
    assert_eq!(
        error,
        "KUC tree did not produce measured header bounds for message header"
    );
    assert_no_frame_upload(output);
    assert_eq!(harness.controller.draft, DRAFT);
    assert!(harness.controller.actions.is_empty());
    assert_eq!(surface, original);
    let (recovered, _) = harness.frame(&surface_with_normal_title(surface), Vec::new());
    recovered?;
    assert_eq!(harness.controller.draft, DRAFT);
    Ok(())
}

fn surface_with_normal_title(
    mut surface: katana_chat_ui::ChatUiSurface,
) -> katana_chat_ui::ChatUiSurface {
    surface.chrome.title = "通常の会話".into();
    surface
}

#[test]
fn clearing_draft_propagates_post_input_placeholder_error_without_dispatching_actions()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = surface(DRAFT);
    surface.composer.placeholder = format!("{}visible", "\n".repeat(OVERSIZED_PLACEHOLDER_LINES));
    let original = surface.clone();
    let mut harness = Harness::new(DRAFT);
    harness.frame(&surface, Vec::new()).0?;
    harness.focus_composer(&surface)?;
    harness.frame(&surface, vec![key(egui::Key::A, true)]).0?;
    let (result, output) = harness.frame(&surface, vec![key(egui::Key::Backspace, false)]);
    let error = result
        .err()
        .ok_or("oversized placeholder unexpectedly rendered")?;
    assert_eq!(error, placeholder_error(&surface)?);
    assert_no_frame_upload(output);
    assert_eq!(harness.controller.draft, "");
    assert_eq!(surface, original);
    assert_eq!(harness.controller.actions, Vec::<ChatUiAction>::new());
    surface.composer.placeholder = "通常の入力".into();
    harness.frame(&surface, Vec::new()).0?;
    assert_eq!(harness.controller.draft, "");
    Ok(())
}
