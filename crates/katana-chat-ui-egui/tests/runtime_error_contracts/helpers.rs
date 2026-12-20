use eframe::egui;
use katana_chat_ui::kuc::{ChatUiRuntime, ChatUiRuntimeError, ChatUiRuntimeViewport};
use katana_chat_ui::{ChatSession, ChatUiAction, ChatUiSurface};
use katana_chat_ui_egui::{EguiChatController, EguiKucView};

const WIDTH: u32 = 640;
const HEIGHT: u32 = 480;

#[derive(Default)]
pub(super) struct Controller {
    pub(super) draft: String,
    pub(super) actions: Vec<ChatUiAction>,
}

impl EguiChatController for Controller {
    fn composer_text_mut(&mut self) -> &mut String {
        &mut self.draft
    }
    fn attach(&mut self) {}
    fn submit(&mut self) -> Result<(), String> {
        Ok(())
    }
    fn stop(&mut self) -> Result<(), String> {
        Ok(())
    }
    fn handle_action(&mut self, action: ChatUiAction) -> Result<(), String> {
        self.actions.push(action);
        Ok(())
    }
}

pub(super) struct Harness {
    context: egui::Context,
    view: EguiKucView,
    pub(super) controller: Controller,
}

impl Harness {
    pub(super) fn new(draft: &str) -> Self {
        Self {
            context: egui::Context::default(),
            view: EguiKucView::default(),
            controller: Controller {
                draft: draft.into(),
                ..Controller::default()
            },
        }
    }

    pub(super) fn frame(
        &mut self,
        surface: &ChatUiSurface,
        events: Vec<egui::Event>,
    ) -> (Result<(), String>, bool) {
        let mut result = Ok(());
        let mut output = self.context.run_ui(raw_input(events), |ui| {
            result = self.view.render(ui, surface, &mut self.controller);
        });
        let uploaded = output
            .textures_delta
            .set
            .values()
            .flatten()
            .any(|delta| delta.image.resolution() == [WIDTH as usize, HEIGHT as usize]);
        output.textures_delta.clear();
        (result, uploaded)
    }

    pub(super) fn focus_composer(
        &mut self,
        surface: &ChatUiSurface,
    ) -> Result<(), Box<dyn std::error::Error>> {
        let mut runtime = ChatUiRuntime::light(surface)?;
        let frame = runtime.render(surface, ChatUiRuntimeViewport::new(WIDTH, HEIGHT, 1.0))?;
        let pos = egui::pos2(
            frame.composer.bounds.x as f32 + 1.0,
            frame.composer.bounds.y as f32 + 1.0,
        );
        let events = [true, false]
            .map(|pressed| egui::Event::PointerButton {
                pos,
                button: egui::PointerButton::Primary,
                pressed,
                modifiers: egui::Modifiers::default(),
            })
            .to_vec();
        self.frame(surface, events).0?;
        self.frame(surface, Vec::new()).0?;
        Ok(())
    }
}

pub(super) fn surface(draft: &str) -> ChatUiSurface {
    let mut session = ChatSession::new();
    session.set_provider_configured("fixture");
    session.draft_mut().set_text(draft);
    ChatUiSurface::from_render_model(&session.render_model())
}

fn raw_input(events: Vec<egui::Event>) -> egui::RawInput {
    egui::RawInput {
        screen_rect: Some(egui::Rect::from_min_size(
            egui::Pos2::ZERO,
            egui::vec2(WIDTH as f32, HEIGHT as f32),
        )),
        max_texture_side: Some(4096),
        events,
        ..Default::default()
    }
}

pub(super) fn key(key: egui::Key, command: bool) -> egui::Event {
    egui::Event::Key {
        key,
        physical_key: None,
        pressed: true,
        repeat: false,
        modifiers: egui::Modifiers {
            command,
            mac_cmd: command,
            ..Default::default()
        },
    }
}

pub(super) fn assert_no_frame_upload(uploaded: bool) {
    assert!(!uploaded);
}

pub(super) fn placeholder_error(
    surface: &ChatUiSurface,
) -> Result<String, Box<dyn std::error::Error>> {
    let mut empty = surface.clone();
    empty.composer.text.clear();
    let mut runtime = ChatUiRuntime::light(&empty)?;
    let error = runtime
        .render(&empty, ChatUiRuntimeViewport::new(WIDTH, HEIGHT, 1.0))
        .err()
        .ok_or("expected public runtime raster error")?;
    assert!(matches!(&error, ChatUiRuntimeError::TextRaster(_)));
    Ok(error.to_string())
}
