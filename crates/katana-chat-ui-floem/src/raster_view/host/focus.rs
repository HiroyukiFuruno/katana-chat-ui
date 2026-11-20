use std::any::Any;

use floem::{
    ViewId,
    event::{EventListener, EventPropagation},
};
use katana_chat_ui::{ChatUiAction, kuc::ChatUiRuntimeInput};

use super::RasterChatView;

struct FocusLostUpdate;

pub(super) fn register(id: ViewId) {
    for event in [EventListener::FocusLost, EventListener::WindowLostFocus] {
        id.add_event_listener(
            event,
            Box::new(move |_| {
                id.update_state(FocusLostUpdate);
                EventPropagation::Continue
            }),
        );
    }
}

impl<OnAction, OnDraft> RasterChatView<OnAction, OnDraft>
where
    OnAction: Fn(ChatUiAction) + 'static,
    OnDraft: Fn(String) + 'static,
{
    pub(super) fn receive_focus_update(&mut self, state: &dyn Any) {
        if state.is::<FocusLostUpdate>() {
            self.lose_focus();
        }
    }

    pub(super) fn lose_focus(&mut self) {
        floem::action::set_ime_allowed(false);
        self.dispatch(ChatUiRuntimeInput::FocusLost);
    }
}
