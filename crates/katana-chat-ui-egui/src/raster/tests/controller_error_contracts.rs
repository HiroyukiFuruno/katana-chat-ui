// caller への Err 伝播を調べる単体契約であり、実SDKや統合・E2E受入を代替しない。
use crate::{EguiChatController, EguiKucView};
use eframe::egui;
use katana_chat_ui::kuc::{ChatUiRuntime, ChatUiRuntimeViewport};
use katana_chat_ui::{ChatSession, ChatUiSurface};

const WIDTH: u32 = 640;
const HEIGHT: u32 = 480;
const DRAFT: &str = "拒否された入力を保持";
const REJECTED: &str = "local submit rejected";

struct StubController {
    draft: String,
    reject: bool,
    submits: usize,
}
impl EguiChatController for StubController {
    fn composer_text_mut(&mut self) -> &mut String {
        &mut self.draft
    }
    fn attach(&mut self) {}
    fn submit(&mut self) -> Result<(), String> {
        self.submits += 1;
        if self.reject {
            Err(REJECTED.into())
        } else {
            Ok(())
        }
    }
    fn stop(&mut self) -> Result<(), String> {
        Ok(())
    }
}

#[test]
fn public_view_propagates_controller_submit_error_and_preserves_draft() -> Result<(), String> {
    for reject in [false, true] {
        let mut contract = SubmitContract::new(reject);
        let original_surface = contract.surface.clone();
        contract.focus()?;
        let (result, uploaded) = contract.render(vec![submit_key()]);
        assert_eq!(contract.controller.submits, 1);
        assert_eq!(contract.controller.draft, DRAFT);
        assert_eq!(contract.surface, original_surface);
        if reject {
            assert_eq!(result, Err(REJECTED.into()));
            assert!(!uploaded);
            contract.recover()?;
        } else {
            assert_eq!(result, Ok(()));
            assert!(uploaded);
        }
    }
    Ok(())
}

struct SubmitContract {
    context: egui::Context,
    view: EguiKucView,
    surface: ChatUiSurface,
    controller: StubController,
}

impl SubmitContract {
    fn new(reject: bool) -> Self {
        let mut session = ChatSession::new();
        session.set_provider_configured("local contract");
        session.draft_mut().set_text(DRAFT);
        Self {
            context: egui::Context::default(),
            view: EguiKucView::default(),
            surface: ChatUiSurface::from_render_model(&session.render_model()),
            controller: StubController {
                draft: DRAFT.into(),
                reject,
                submits: 0,
            },
        }
    }

    fn focus(&mut self) -> Result<(), String> {
        self.render(Vec::new()).0?;
        let pos = composer_point(&self.surface)?;
        let events = [true, false]
            .map(|pressed| egui::Event::PointerButton {
                pos,
                button: egui::PointerButton::Primary,
                pressed,
                modifiers: egui::Modifiers::default(),
            })
            .to_vec();
        self.render(events).0?;
        self.render(Vec::new()).0?;
        assert_eq!(self.controller.submits, 0);
        Ok(())
    }

    fn recover(&mut self) -> Result<(), String> {
        // key release を送らないと egui は次の key press を重複入力として除去する。
        let mut release = submit_key();
        if let egui::Event::Key { pressed, .. } = &mut release {
            *pressed = false;
        }
        let (recovered, uploaded) = self.render(vec![release]);
        recovered?;
        assert!(uploaded);
        assert_eq!(self.controller.submits, 1);
        self.controller.reject = false;
        let (retried, uploaded) = self.render(vec![submit_key()]);
        retried?;
        assert!(uploaded);
        assert_eq!(self.controller.submits, 2);
        assert_eq!(self.controller.draft, DRAFT);
        Ok(())
    }

    fn render(&mut self, events: Vec<egui::Event>) -> (Result<(), String>, bool) {
        let mut result = Ok(());
        let mut output = self.context.run_ui(raw_input(events), |ui| {
            result = self.view.render(ui, &self.surface, &mut self.controller);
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
}

fn composer_point(surface: &ChatUiSurface) -> Result<egui::Pos2, String> {
    let mut runtime = ChatUiRuntime::light(surface).map_err(|error| error.to_string())?;
    let reference = runtime
        .render(surface, ChatUiRuntimeViewport::new(WIDTH, HEIGHT, 1.0))
        .map_err(|error| error.to_string())?;
    Ok(egui::pos2(
        reference.composer.bounds.x as f32 + 1.0,
        reference.composer.bounds.y as f32 + 1.0,
    ))
}

fn submit_key() -> egui::Event {
    egui::Event::Key {
        key: egui::Key::Enter,
        physical_key: None,
        pressed: true,
        repeat: false,
        modifiers: egui::Modifiers {
            command: true,
            mac_cmd: true,
            ..egui::Modifiers::default()
        },
    }
}

fn raw_input(events: Vec<egui::Event>) -> egui::RawInput {
    egui::RawInput {
        screen_rect: Some(egui::Rect::from_min_size(
            egui::Pos2::ZERO,
            egui::vec2(WIDTH as f32, HEIGHT as f32),
        )),
        max_texture_side: Some(4096),
        events,
        ..egui::RawInput::default()
    }
}
