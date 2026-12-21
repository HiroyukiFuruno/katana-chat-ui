use std::any::Any;

use floem::{
    ViewId,
    event::{EventListener, EventPropagation},
};
use katana_chat_ui::{ChatUiAction, kuc::ChatUiRuntimeInput};

use super::RasterChatView;

struct FocusUpdate(EventListener);

#[cfg(test)]
#[test]
fn input_menu_round_trip_accepts_new_preedit_without_another_click() -> Result<(), String> {
    use super::tests::focus_loss::{composing_view, render_and_assert_marked};
    use std::{cell::RefCell, rc::Rc};
    let actions = Rc::new(RefCell::new(Vec::new()));
    let drafts = Rc::new(RefCell::new(Vec::new()));
    let mut view = composing_view(actions.clone(), drafts.clone())?;
    view.receive_focus_update(&FocusUpdate(EventListener::WindowLostFocus));
    render_and_assert_marked(&mut view, false)?;
    view.dispatch(ChatUiRuntimeInput::ImeCommit("late".into()));
    assert!(drafts.borrow().is_empty());
    view.receive_focus_update(&FocusUpdate(EventListener::WindowGotFocus));
    view.dispatch(ChatUiRuntimeInput::ImeComposition {
        phase: katana_chat_ui::kuc::ChatUiRuntimeCompositionPhase::Update,
        preedit: "てすと".into(),
        caret: "てすと".len(),
    });
    render_and_assert_marked(&mut view, true)?;
    view.dispatch(ChatUiRuntimeInput::ImeCommit("日本語".into()));
    render_and_assert_marked(&mut view, false)?;
    assert_eq!(drafts.borrow().as_slice(), ["日本語日本語"]);
    assert!(actions.borrow().is_empty());
    Ok(())
}

#[cfg(test)]
#[test]
fn returning_to_window_does_not_restore_a_blurred_view() -> Result<(), String> {
    use super::tests::focus_loss::{composing_view, render_and_assert_marked};
    use std::{cell::RefCell, rc::Rc};
    let actions = Rc::new(RefCell::new(Vec::new()));
    let drafts = Rc::new(RefCell::new(Vec::new()));
    let mut view = composing_view(actions.clone(), drafts.clone())?;
    for event in [
        EventListener::WindowLostFocus,
        EventListener::FocusLost,
        EventListener::WindowGotFocus,
    ] {
        view.receive_focus_update(&FocusUpdate(event));
    }
    view.dispatch(ChatUiRuntimeInput::ImeComposition {
        phase: katana_chat_ui::kuc::ChatUiRuntimeCompositionPhase::Update,
        preedit: "かな".into(),
        caret: "かな".len(),
    });
    render_and_assert_marked(&mut view, false)?;
    view.dispatch(ChatUiRuntimeInput::ImeCommit("仮名".into()));
    assert!(drafts.borrow().is_empty());
    assert!(actions.borrow().is_empty());
    Ok(())
}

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
    view.receive_focus_update(&FocusUpdate(EventListener::FocusLost));
    render_and_assert_marked(&mut view, false)?;
    assert!(actions.borrow().is_empty());
    assert!(drafts.borrow().is_empty());
    Ok(())
}

pub(super) fn register(id: ViewId) {
    for event in [
        EventListener::FocusLost,
        EventListener::WindowLostFocus,
        EventListener::WindowGotFocus,
    ] {
        id.add_event_listener(
            event,
            Box::new(move |_| {
                id.update_state(FocusUpdate(event));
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
        match state.downcast_ref::<FocusUpdate>() {
            Some(FocusUpdate(EventListener::FocusLost)) => self.lose_focus(),
            Some(FocusUpdate(EventListener::WindowLostFocus)) => {
                /* WHY: 入力メニューへの一時移動では、ビューのフォーカスを保持する。 */
                self.control.clear();
                self.window_inactive = true;
                floem::action::set_ime_allowed(false);
                self.dispatch(ChatUiRuntimeInput::ImeCancel);
            }
            Some(FocusUpdate(EventListener::WindowGotFocus)) => {
                self.window_inactive = false;
                self.id.request_paint();
            }
            _ => {}
        }
    }

    pub(super) fn lose_focus(&mut self) {
        self.control.clear();
        floem::action::set_ime_allowed(false);
        self.dispatch(ChatUiRuntimeInput::FocusLost);
    }
}
