use std::{cell::RefCell, rc::Rc};

use floem::{
    event::Event,
    reactive::{RwSignal, SignalGet},
};
use katana_chat_ui::ChatUiAction;

use super::{
    super::RasterChatView,
    dispatch_event,
    fixture::{callbacks, ready_surface, viewport},
    focus,
};

#[test]
fn focus_loss_clears_preedit_without_changing_committed_draft_or_actions() -> Result<(), String> {
    let actions = Rc::new(RefCell::new(Vec::new()));
    let drafts = Rc::new(RefCell::new(Vec::new()));
    let mut view = composing_view(actions.clone(), drafts.clone())?;

    view.lose_focus();
    render_and_assert_marked(&mut view, false)?;

    assert_eq!(view.draft.get_untracked(), "日本語");
    assert!(drafts.borrow().is_empty());
    assert!(actions.borrow().is_empty());
    Ok(())
}

#[test]
fn repeated_focus_loss_and_late_ime_events_do_not_commit_or_submit() -> Result<(), String> {
    let actions = Rc::new(RefCell::new(Vec::new()));
    let drafts = Rc::new(RefCell::new(Vec::new()));
    let mut view = composing_view(actions.clone(), drafts.clone())?;

    view.lose_focus();
    view.lose_focus();
    dispatch_event(&mut view, Event::ImeDisabled)?;
    dispatch_event(&mut view, preedit("late"))?;
    dispatch_event(&mut view, Event::ImeCommit("stale".into()))?;
    render_and_assert_marked(&mut view, false)?;

    assert_eq!(view.draft.get_untracked(), "日本語");
    assert!(drafts.borrow().is_empty());
    assert!(actions.borrow().is_empty());
    Ok(())
}

#[test]
fn refocus_after_loss_accepts_new_preedit_and_commits_exactly_once() -> Result<(), String> {
    let actions = Rc::new(RefCell::new(Vec::new()));
    let drafts = Rc::new(RefCell::new(Vec::new()));
    let mut view = composing_view(actions.clone(), drafts.clone())?;
    view.lose_focus();
    render_and_assert_marked(&mut view, false)?;

    focus(&mut view)?;
    dispatch_event(&mut view, Event::ImeEnabled)?;
    dispatch_event(&mut view, preedit("日本語"))?;
    render_and_assert_marked(&mut view, true)?;
    dispatch_event(&mut view, Event::ImeCommit("日本語".into()))?;
    render_and_assert_marked(&mut view, false)?;

    assert_eq!(view.draft.get_untracked(), "日本語日本語");
    assert_eq!(drafts.borrow().as_slice(), ["日本語日本語"]);
    assert!(actions.borrow().is_empty());
    Ok(())
}

pub(in crate::raster_view::host) fn composing_view(
    actions: Rc<RefCell<Vec<ChatUiAction>>>,
    drafts: Rc<RefCell<Vec<String>>>,
) -> Result<RasterChatView<impl Fn(ChatUiAction) + 'static, impl Fn(String) + 'static>, String> {
    let mut view = RasterChatView::new(
        RwSignal::new(ready_surface()),
        RwSignal::new("日本語".to_string()),
        1.0,
        callbacks(actions, drafts),
    )
    .map_err(|error| error.to_string())?;
    view.render(viewport()).map_err(|error| error.to_string())?;
    focus(&mut view)?;
    dispatch_event(&mut view, Event::ImeEnabled)?;
    dispatch_event(&mut view, preedit("てすと"))?;
    render_and_assert_marked(&mut view, true)?;
    Ok(view)
}

fn preedit(text: &str) -> Event {
    Event::ImePreedit {
        text: text.to_string(),
        cursor: Some((0, text.len())),
    }
}

pub(in crate::raster_view::host) fn render_and_assert_marked(
    view: &mut RasterChatView<impl Fn(ChatUiAction) + 'static, impl Fn(String) + 'static>,
    marked: bool,
) -> Result<(), String> {
    view.render(viewport()).map_err(|error| error.to_string())?;
    let frame = view.frame.as_ref().ok_or("missing KUC frame")?;
    assert_eq!(frame.composer.text_surface.preedit.is_some(), marked);
    Ok(())
}
