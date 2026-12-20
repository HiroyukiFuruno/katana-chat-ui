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
    kuc::{ChatUiRuntimeClipboard, ChatUiRuntimeEffect, ChatUiRuntimeInput},
};
use std::{cell::RefCell, rc::Rc};

#[test]
fn paste_before_platform_initialization_preserves_draft_and_selection() -> Result<(), String> {
    let actions = Rc::new(RefCell::new(Vec::new()));
    let drafts = Rc::new(RefCell::new(Vec::new()));
    let mut view = RasterChatView::new(
        RwSignal::new(ready_surface()),
        RwSignal::new("未送信".to_string()),
        1.0,
        callbacks(actions.clone(), drafts.clone()),
    )
    .map_err(|error| error.to_string())?;
    view.render(viewport()).map_err(|error| error.to_string())?;
    super::focus(&mut view)?;
    view.render(viewport()).map_err(|error| error.to_string())?;
    let before = view.frame.clone().ok_or("missing initial frame")?;
    /* WHY: この単体テストではアプリ未初期化のため、Floem 0.2 は OS に接続せず NotAvailable を返す。 */
    view.apply_effect(ChatUiRuntimeEffect::Clipboard(ChatUiRuntimeClipboard::Read));
    view.paste(Some(String::new()));
    view.render(viewport()).map_err(|error| error.to_string())?;
    assert_eq!(view.draft.get_untracked(), "未送信");
    assert!(drafts.borrow().is_empty());
    assert!(actions.borrow().is_empty());
    let after = view.frame.as_ref().ok_or("missing final frame")?;
    assert_eq!(after.composer, before.composer);
    assert!(after.rgba == before.rgba);
    view.paste(Some("貼付".into()));
    assert_eq!(view.draft.get_untracked(), "貼付未送信");
    assert_eq!(&*drafts.borrow(), &["貼付未送信"]);
    assert!(actions.borrow().is_empty());
    Ok(())
}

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
    assert!(view.refresh(view.viewport()).is_none());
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
