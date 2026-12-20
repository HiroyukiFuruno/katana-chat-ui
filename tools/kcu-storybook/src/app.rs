use crate::{
    args::StorybookArgs,
    error::{StorybookResult, capture_error, session_step},
    scenario::{STORYBOOK_HISTORY_ID, seeded_session},
};
use eframe::egui;
use katana_chat_ui::{ChatSession, ChatUiHistorySessionSurface, ChatUiSurface};
use katana_chat_ui_egui::EguiChatView;

mod controller;

const WINDOW_WIDTH: f32 = 1280.0;
const WINDOW_HEIGHT: f32 = 900.0;
const STORYBOOK_ATTACHMENT: &str = "storybook.md";

#[cfg(test)]
mod coverage_tests;

pub(crate) fn run(args: StorybookArgs) -> eframe::Result<()> {
    let options = eframe::NativeOptions {
        viewport: eframe::egui::ViewportBuilder::default()
            .with_inner_size([WINDOW_WIDTH, WINDOW_HEIGHT])
            .with_active(!args.smoke),
        ..Default::default()
    };
    eframe::run_native(
        "KCU Storybook",
        options,
        Box::new(move |_| {
            let initial = seeded_session().map_err(std::io::Error::other)?;
            Ok(Box::new(StorybookApp::new(initial, args.smoke)))
        }),
    )
}

struct StorybookApp {
    session: ChatSession,
    view: EguiChatView,
    history_visible: bool,
    smoke_frames: Option<u8>,
    error: Option<String>,
}

impl StorybookApp {
    fn new(session: ChatSession, smoke: bool) -> Self {
        Self {
            session,
            view: EguiChatView::default(),
            history_visible: false,
            smoke_frames: smoke.then_some(0),
            error: None,
        }
    }

    fn surface(&self) -> ChatUiSurface {
        let mut surface = ChatUiSurface::from_render_model(&self.session.render_model());
        surface.history_panel.visible = self.history_visible;
        if self.history_visible {
            surface.history_panel.sessions = vec![ChatUiHistorySessionSurface {
                session_id: STORYBOOK_HISTORY_ID.to_string(),
                title: "KCU Storybook reference".to_string(),
                provider_id: surface.vendor_bar.active_vendor_id.clone(),
                provider_label: surface.vendor_bar.active_vendor_label.clone(),
                updated_at_label: "fixture".to_string(),
                preview: "KUC 共通 runtime の基準会話".to_string(),
            }];
        }
        surface
    }

    fn reset(&mut self) -> StorybookResult<()> {
        self.session = seeded_session()?;
        self.history_visible = false;
        Ok(())
    }

    fn submit_fixture_reply(&mut self) -> StorybookResult<()> {
        session_step(self.session.submit_draft())?;
        session_step(
            self.session
                .start_assistant_stream("Storybook の固定応答です。"),
        )?;
        session_step(self.session.append_assistant_chunk(
            "\n\n実 provider へ送信せず、KUC の入力・送信・表示経路だけを確認できます。",
        ))?;
        session_step(self.session.finish_assistant_message())
    }

    fn select_control_value(&mut self, key: String, value: String) -> StorybookResult<()> {
        let mut state = self.session.vendor_ui_state().clone();
        let selected = match key.as_str() {
            "model" => (&state.model_options, &mut state.selected_model),
            "mode" => (&state.mode_options, &mut state.selected_mode),
            "thinking" => (&state.thinking_options, &mut state.selected_thinking),
            "permission" => (&state.permission_options, &mut state.selected_permission),
            _ => return Err(format!("unsupported Storybook control: {key}")),
        };
        if !selected.0.iter().any(|option| option == &value) {
            return Err(format!("unavailable Storybook {key} value: {value}"));
        }
        *selected.1 = Some(value);
        self.session.set_vendor_ui_state(state);
        Ok(())
    }

    fn advance_smoke(&mut self, context: &egui::Context) {
        let Some(frames) = self.smoke_frames.as_mut() else {
            return;
        };
        *frames += 1;
        if *frames >= 2 {
            context.send_viewport_cmd(egui::ViewportCommand::Close);
        } else {
            context.request_repaint();
        }
    }
}

impl eframe::App for StorybookApp {
    fn ui(&mut self, ui: &mut egui::Ui, _: &mut eframe::Frame) {
        let surface = self.surface();
        let mut view = std::mem::take(&mut self.view);
        let result = view.render(ui, &surface, self);
        capture_error(&mut self.error, result);
        self.view = view;
        if let Some(error) = &self.error {
            ui.label(error);
        }
        self.advance_smoke(ui.ctx());
    }
}

#[cfg(test)]
mod tests;
