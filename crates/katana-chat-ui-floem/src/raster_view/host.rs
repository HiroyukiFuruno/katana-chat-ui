use floem::{
    ViewId,
    reactive::{RwSignal, SignalGet, SignalUpdate},
};
use katana_chat_ui::{
    ChatUiAction, ChatUiSurface,
    kuc::{
        ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeError, ChatUiRuntimeFrame,
        ChatUiRuntimeInput, ChatUiRuntimeViewport,
    },
};

use super::{FloemKucCallbacks, image::image};

mod chord;
mod focus;
mod ime_trace;
mod platform;
mod view;

pub(super) struct RasterChatView<OnAction, OnDraft> {
    id: ViewId,
    runtime: ChatUiRuntime,
    surface: RwSignal<ChatUiSurface>,
    draft: RwSignal<String>,
    scale_factor: f32,
    callbacks: FloemKucCallbacks<OnAction, OnDraft>,
    frame: Option<ChatUiRuntimeFrame>,
    image: Option<floem::peniko::Image>,
    image_hash: Vec<u8>,
    ime_trace_seq: u64,
    control: chord::ControlPress,
    window_inactive: bool,
}

impl<OnAction, OnDraft> RasterChatView<OnAction, OnDraft>
where
    OnAction: Fn(ChatUiAction) + 'static,
    OnDraft: Fn(String) + 'static,
{
    pub(super) fn new(
        surface: RwSignal<ChatUiSurface>,
        draft: RwSignal<String>,
        scale_factor: f32,
        callbacks: FloemKucCallbacks<OnAction, OnDraft>,
    ) -> Result<Self, ChatUiRuntimeError> {
        let runtime = ChatUiRuntime::light(&surface.get_untracked())?;
        let id = ViewId::new();
        id.keyboard_navigable();
        focus::register(id);
        Ok(Self {
            id,
            runtime,
            surface,
            draft,
            scale_factor: if scale_factor > 0.0 {
                scale_factor
            } else {
                1.0
            },
            callbacks,
            frame: None,
            image: None,
            image_hash: Vec::new(),
            ime_trace_seq: 0,
            control: chord::ControlPress::default(),
            window_inactive: false,
        })
    }

    fn refresh(
        &mut self,
        viewport: Option<ChatUiRuntimeViewport>,
    ) -> Option<&floem::peniko::Image> {
        if let Err(error) = self.render(viewport?) {
            self.report_runtime_error(error);
            return None;
        }
        self.image.as_ref()
    }

    fn render(&mut self, viewport: ChatUiRuntimeViewport) -> Result<(), ChatUiRuntimeError> {
        let mut surface = self.surface.get_untracked();
        surface
            .composer
            .text
            .clone_from(&self.draft.get_untracked());
        let frame = self.runtime.render(&surface, viewport)?;
        let (image, image_hash) = image(&frame.rgba);
        self.trace_ime_state(frame.composer.text_surface.preedit.is_some());
        self.frame = Some(frame);
        self.image = Some(image);
        self.image_hash = image_hash;
        Ok(())
    }

    fn viewport(&self) -> Option<ChatUiRuntimeViewport> {
        let rect = self.id.get_content_rect();
        (rect.width() > 0.0 && rect.height() > 0.0).then(|| {
            ChatUiRuntimeViewport::new(
                rect.width().ceil() as u32,
                rect.height().ceil() as u32,
                self.scale_factor,
            )
        })
    }

    fn report_runtime_error(&self, error: ChatUiRuntimeError) {
        eprintln!("katana-chat-ui-floem: KUC runtime failed: {error}");
    }

    fn dispatch(&mut self, input: ChatUiRuntimeInput) {
        if self.window_inactive
            && !matches!(
                input,
                ChatUiRuntimeInput::FocusLost | ChatUiRuntimeInput::ImeCancel
            )
        {
            return;
        }
        if self.frame.is_none() {
            self.refresh(self.viewport());
        }
        if let Some(frame) = &self.frame {
            match self.runtime.dispatch(frame, input) {
                Ok(effects) => self.apply_effects(effects),
                Err(error) => self.report_runtime_error(error),
            }
        }
    }

    fn apply_effects(&mut self, effects: Vec<ChatUiRuntimeEffect>) {
        for effect in effects {
            self.apply_effect(effect);
        }
    }

    fn apply_effect(&mut self, effect: ChatUiRuntimeEffect) {
        match effect {
            ChatUiRuntimeEffect::Action(action) => (self.callbacks.on_action)(action),
            ChatUiRuntimeEffect::DraftChanged(text) => self.update_draft(text),
            ChatUiRuntimeEffect::Clipboard(effect) => self.apply_clipboard(effect),
            ChatUiRuntimeEffect::FocusComposer => self.id.request_focus(),
            ChatUiRuntimeEffect::Repaint => self.id.request_paint(),
        }
    }

    fn update_draft(&self, text: String) {
        self.draft.set(text.clone());
        (self.callbacks.on_draft)(text);
    }
}

#[cfg(test)]
mod tests;
