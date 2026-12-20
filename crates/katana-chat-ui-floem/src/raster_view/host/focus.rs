use std::any::Any;

use floem::{
    ViewId,
    event::{EventListener, EventPropagation},
};
use katana_chat_ui::{ChatUiAction, kuc::ChatUiRuntimeInput};

use super::RasterChatView;

struct FocusLostUpdate;

#[cfg(test)]
#[test]
fn queued_focus_update_clears_preedit_only_for_the_registered_type() -> Result<(), String> {
    use super::tests::focus_loss::{composing_view, render_and_assert_marked};
    use std::{cell::RefCell, rc::Rc};

    let actions = Rc::new(RefCell::new(Vec::new()));
    let drafts = Rc::new(RefCell::new(Vec::new()));
    let mut view = composing_view(actions.clone(), drafts.clone())?;
    view.receive_focus_update(&0_u32);
    render_and_assert_marked(&mut view, true)?;
    view.receive_focus_update(&FocusLostUpdate);
    render_and_assert_marked(&mut view, false)?;
    assert!(actions.borrow().is_empty());
    assert!(drafts.borrow().is_empty());
    Ok(())
}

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
        self.control.clear();
        floem::action::set_ime_allowed(false);
        self.dispatch(ChatUiRuntimeInput::FocusLost);
    }
}
