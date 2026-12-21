use super::{Controller, EguiKucView};
use eframe::egui;
use katana_chat_ui::{ChatSession, ChatUiSurface, kuc::ChatUiRuntimeViewport};

#[test]
fn invalid_message_tree_does_not_poison_the_next_render() -> Result<(), String> {
    let mut session = ChatSession::new();
    session.set_provider_configured("KatanAgent");
    session.draft_mut().set_text("message");
    session.submit_draft().map_err(|error| error.to_string())?;
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let mut invalid = surface.clone();
    let first = surface
        .message_list
        .messages
        .first()
        .ok_or("missing message")?;
    invalid.message_list.messages.push(first.clone());
    let context = egui::Context::default();
    let mut view = EguiKucView::default();
    let mut controller = Controller::default();
    let result = render(&context, &mut view, &invalid, &mut controller, Vec::new());
    assert!(result.is_err_and(|error| !error.is_empty()));
    assert!(view.texture.is_none());
    render(&context, &mut view, &surface, &mut controller, Vec::new())?;
    assert!(view.texture.is_some());
    Ok(())
}

#[test]
fn focused_empty_composer_exposes_ime_caret_inside_editor() -> Result<(), String> {
    let surface = ChatUiSurface::from_render_model(&ChatSession::new().render_model());
    let context = egui::Context::default();
    let mut view = EguiKucView::default();
    let mut controller = Controller::default();
    render(&context, &mut view, &surface, &mut controller, Vec::new())?;
    let events = composer_click_events(&mut view, &surface)?;
    render(&context, &mut view, &surface, &mut controller, events)?;
    let output = render(&context, &mut view, &surface, &mut controller, Vec::new())?;
    assert_ime_caret_is_inside_editor(&output)?;
    assert!(controller.text.is_empty());
    Ok(())
}

#[test]
fn preedit_moves_ime_anchor_and_cancel_restores_it_without_committing() -> Result<(), String> {
    let surface = ChatUiSurface::from_render_model(&ChatSession::new().render_model());
    let context = egui::Context::default();
    let mut view = EguiKucView::default();
    let mut controller = Controller::default();
    render(&context, &mut view, &surface, &mut controller, Vec::new())?;
    let events = composer_click_events(&mut view, &surface)?;
    render(&context, &mut view, &surface, &mut controller, events)?;
    let mut anchor = |text: &str| -> Result<egui::Rect, String> {
        let events = vec![egui::Event::Ime(egui::ImeEvent::Preedit {
            text: text.into(),
            active_range_chars: None,
        })];
        let output = render(&context, &mut view, &surface, &mut controller, events)?;
        assert_ime_caret_is_inside_editor(&output)?;
        Ok(output.platform_output.ime.ok_or("missing IME")?.cursor_rect)
    };
    let origin = anchor("")?;
    assert!(anchor("にほんご")?.left() > origin.left());
    assert_eq!(anchor("")?, origin);
    assert!(controller.text.is_empty());
    Ok(())
}

#[test]
fn return_during_marked_text_neither_inserts_newline_nor_submits() -> Result<(), String> {
    let surface = ChatUiSurface::from_render_model(&ChatSession::new().render_model());
    let context = egui::Context::default();
    let mut view = EguiKucView::default();
    let mut controller = Controller::default();
    render(&context, &mut view, &surface, &mut controller, Vec::new())?;
    let click = composer_click_events(&mut view, &surface)?;
    render(&context, &mut view, &surface, &mut controller, click)?;
    let preedit = egui::Event::Ime(egui::ImeEvent::Preedit {
        text: "日本語".into(),
        active_range_chars: None,
    });
    for event in [preedit, return_key()] {
        let events = vec![event];
        render(&context, &mut view, &surface, &mut controller, events)?;
    }
    assert_eq!(controller.text, "");
    let commit = egui::Event::Ime(egui::ImeEvent::Commit("日本語".into()));
    render(&context, &mut view, &surface, &mut controller, vec![commit])?;
    assert_eq!(controller.text, "日本語");
    let events = vec![return_key()];
    render(&context, &mut view, &surface, &mut controller, events)?;
    assert_eq!(controller.text, "日本語\n");
    assert_eq!(controller.submissions, 0);
    Ok(())
}

fn return_key() -> egui::Event {
    egui::Event::Key {
        key: egui::Key::Enter,
        physical_key: None,
        pressed: true,
        repeat: false,
        modifiers: egui::Modifiers::default(),
    }
}

fn composer_click_events(
    view: &mut EguiKucView,
    surface: &ChatUiSurface,
) -> Result<Vec<egui::Event>, String> {
    let frame = view
        .runtime
        .as_mut()
        .ok_or("KUC runtime not initialized")?
        .render(surface, ChatUiRuntimeViewport::new(640, 480, 1.0))
        .map_err(|error| error.to_string())?;
    let point = egui::pos2(
        frame.composer.bounds.x as f32 + 12.0,
        frame.composer.bounds.y as f32 + 12.0,
    );
    Ok([true, false]
        .into_iter()
        .map(|pressed| egui::Event::PointerButton {
            pos: point,
            button: egui::PointerButton::Primary,
            pressed,
            modifiers: egui::Modifiers::default(),
        })
        .collect())
}

fn assert_ime_caret_is_inside_editor(output: &egui::FullOutput) -> Result<(), String> {
    let ime = output
        .platform_output
        .ime
        .ok_or("focused composer has no IME output")?;
    assert!(
        ime.rect.contains_rect(ime.cursor_rect),
        "IME cursor outside editor: {ime:?}"
    );
    assert!(ime.cursor_rect.left() > ime.rect.left());
    assert!(ime.cursor_rect.top() > ime.rect.top());
    assert!(ime.cursor_rect.height() > 1.0);
    Ok(())
}

fn render(
    context: &egui::Context,
    view: &mut EguiKucView,
    surface: &ChatUiSurface,
    controller: &mut Controller,
    events: Vec<egui::Event>,
) -> Result<egui::FullOutput, String> {
    let mut result = Ok(());
    let mut output = context.run_ui(
        egui::RawInput {
            screen_rect: Some(egui::Rect::from_min_size(
                egui::Pos2::ZERO,
                egui::vec2(640.0, 480.0),
            )),
            max_texture_side: Some(4096),
            events,
            ..Default::default()
        },
        |ui| result = view.render(ui, surface, controller),
    );
    output.textures_delta.clear();
    result?;
    Ok(output)
}
