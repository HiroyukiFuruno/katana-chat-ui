use std::any::Any;

use floem::{
    View, ViewId,
    context::{EventCx, PaintCx, UpdateCx},
    event::{Event, EventPropagation},
};
use floem_renderer::{Img, Renderer};
use katana_chat_ui::{ChatUiAction, kuc::ChatUiRuntimeInput};

use super::{
    super::events::{event_input, is_paste},
    RasterChatView,
};

impl<OnAction, OnDraft> View for RasterChatView<OnAction, OnDraft>
where
    OnAction: Fn(ChatUiAction) + 'static,
    OnDraft: Fn(String) + 'static,
{
    fn id(&self) -> ViewId {
        self.id
    }

    fn update(&mut self, _cx: &mut UpdateCx, state: Box<dyn Any>) {
        self.receive_focus_update(state.as_ref());
    }

    fn event_before_children(&mut self, cx: &mut EventCx, event: &Event) -> EventPropagation {
        if matches!(event, Event::FocusLost) {
            return EventPropagation::Continue;
        }
        if let Some(input) = event_input(event, cx.is_active(self.id)) {
            if matches!(input, ChatUiRuntimeInput::PointerPress { .. }) {
                self.id.request_active();
            }
            if matches!(input, ChatUiRuntimeInput::PointerRelease) {
                self.id.clear_active();
            }
            self.dispatch(input);
            return EventPropagation::Stop;
        }
        if is_paste(event) {
            self.paste();
            return EventPropagation::Stop;
        }
        EventPropagation::Continue
    }

    fn paint(&mut self, cx: &mut PaintCx) {
        match self.refresh() {
            Ok(true) => {}
            Ok(false) => return,
            Err(error) => {
                self.report_runtime_error(error);
                return;
            }
        }
        if cx.is_focused(self.id) {
            self.set_ime_cursor();
        }
        if let Some(image) = &self.image {
            cx.draw_img(
                Img {
                    img: image.clone(),
                    hash: &self.image_hash,
                },
                self.id.get_content_rect(),
            );
        }
    }
}
