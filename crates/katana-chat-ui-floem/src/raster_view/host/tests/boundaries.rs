use super::{
    RasterChatView,
    fixture::{callbacks, ready_surface, viewport},
};
use floem::{
    View,
    reactive::{RwSignal, SignalGet},
};
use katana_chat_ui::{
    ChatUiAction,
    kuc::{ChatUiRuntimeEffect, ChatUiRuntimeInput},
};
use std::{cell::RefCell, rc::Rc};

#[test]
fn zero_scale_and_unlaid_out_input_do_not_create_an_invalid_raster() -> Result<(), String> {
    let actions = Rc::new(RefCell::new(Vec::new()));
    let drafts = Rc::new(RefCell::new(Vec::new()));
    let draft = RwSignal::new("preserve".to_string());
    let mut view = RasterChatView::new(
        RwSignal::new(ready_surface()),
        draft,
        0.0,
        callbacks(actions.clone(), drafts.clone()),
    )
    .map_err(|error| error.to_string())?;
    assert_eq!(view.scale_factor, 1.0);
    assert_eq!(view.id(), view.id);
    assert!(view.viewport().is_none());
    assert!(!view.refresh().map_err(|error| error.to_string())?);
    view.dispatch(ChatUiRuntimeInput::Text("ignored before layout".into()));
    assert!(view.frame.is_none());
    assert_eq!(draft.get_untracked(), "preserve");
    assert!(actions.borrow().is_empty());
    assert!(drafts.borrow().is_empty());
    Ok(())
}

#[test]
fn effect_batch_preserves_callback_order_and_retains_the_new_draft() -> Result<(), String> {
    let actions = Rc::new(RefCell::new(Vec::new()));
    let drafts = Rc::new(RefCell::new(Vec::new()));
    let draft = RwSignal::new("before".to_string());
    let mut view = RasterChatView::new(
        RwSignal::new(ready_surface()),
        draft,
        2.0,
        callbacks(actions.clone(), drafts.clone()),
    )
    .map_err(|error| error.to_string())?;
    view.set_ime_cursor();
    view.apply_effects(vec![
        ChatUiRuntimeEffect::DraftChanged("first".into()),
        ChatUiRuntimeEffect::DraftChanged("second".into()),
        ChatUiRuntimeEffect::Action(ChatUiAction::Submit),
        ChatUiRuntimeEffect::FocusComposer,
        ChatUiRuntimeEffect::Repaint,
    ]);
    assert_eq!(drafts.borrow().as_slice(), ["first", "second"]);
    assert_eq!(draft.get_untracked(), "second");
    assert_eq!(actions.borrow().as_slice(), [ChatUiAction::Submit]);
    view.render(viewport()).map_err(|error| error.to_string())?;
    view.set_ime_cursor();
    assert!(
        view.frame
            .as_ref()
            .is_some_and(|frame| frame.composer.text_surface.preedit.is_none())
    );
    Ok(())
}
