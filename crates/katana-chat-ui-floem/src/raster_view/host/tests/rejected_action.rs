use super::{
    RasterChatView,
    fixture::{callbacks, ready_surface, viewport},
};
use floem::reactive::{RwSignal, SignalGet, SignalUpdate};
use katana_chat_ui::{ChatUiAction, kuc::ChatUiRuntimeInput};
use std::{cell::RefCell, rc::Rc};

#[test]
fn malformed_serialized_action_does_not_escape_to_host_and_a_valid_retry_works()
-> Result<(), String> {
    let actions = Rc::new(RefCell::new(Vec::new()));
    let drafts = Rc::new(RefCell::new(Vec::new()));
    let draft = RwSignal::new("submit this".to_string());
    let mut view = RasterChatView::new(
        RwSignal::new(ready_surface()),
        draft,
        1.0,
        callbacks(actions.clone(), drafts.clone()),
    )
    .map_err(|error| error.to_string())?;
    view.render(viewport()).map_err(|error| error.to_string())?;
    let (valid_payload, input) = corrupt_submit(view.frame.as_mut().ok_or("missing frame")?)?;
    view.dispatch(input.clone());
    assert!(actions.borrow().is_empty());
    assert!(drafts.borrow().is_empty());
    assert_eq!(draft.get_untracked(), "submit this");
    restore_action(view.frame.as_mut().ok_or("discarded frame")?, valid_payload)?;
    view.dispatch(input);
    assert_eq!(actions.borrow().as_slice(), [ChatUiAction::Submit]);
    Ok(())
}

#[test]
fn malformed_surface_preserves_last_good_raster_and_valid_surface_recovers() -> Result<(), String> {
    let mut view = super::fixture::view_with_draft("draft")?;
    let surface = view.surface;
    view.render(viewport()).map_err(|error| error.to_string())?;
    let before = view.frame.clone();
    let original_hash = view.image_hash.clone();
    let invalid = invalid_surface()?;
    surface.set(invalid);
    assert!(view.render(viewport()).is_err());
    assert!(view.refresh(Some(viewport())).is_none());
    let mut submitted = Vec::new();
    view.paint_frame(Some(viewport()), true, &mut |image| {
        submitted.push(image.hash.to_vec())
    });
    assert!(submitted.is_empty());
    assert_eq!(view.image_hash, original_hash);
    assert_eq!(view.frame, before);
    surface.set(ready_surface());
    for focused in [true, false] {
        view.paint_frame(Some(viewport()), focused, &mut |image| {
            submitted.push(image.hash.to_vec())
        });
    }
    assert_eq!(submitted, [original_hash.clone(), original_hash]);
    assert!(view.refresh(Some(viewport())).is_some());
    assert!(view.image.is_some());
    Ok(())
}

fn invalid_surface() -> Result<katana_chat_ui::ChatUiSurface, String> {
    let mut session = katana_chat_ui::ChatSession::new();
    session.set_provider_configured("KatanAgent");
    session.draft_mut().set_text("message");
    session.submit_draft().map_err(|error| error.to_string())?;
    let mut invalid = katana_chat_ui::ChatUiSurface::from_render_model(&session.render_model());
    let duplicate = invalid
        .message_list
        .messages
        .first()
        .cloned()
        .ok_or("missing message")?;
    invalid.message_list.messages.push(duplicate);
    Ok(invalid)
}

fn corrupt_submit(
    frame: &mut katana_chat_ui::kuc::ChatUiRuntimeFrame,
) -> Result<(String, ChatUiRuntimeInput), String> {
    let hit = frame
        .action_hits
        .iter_mut()
        .find(|hit| hit.action.payload.contains("Submit"))
        .ok_or("missing submit action")?;
    let point = hit.center_point();
    let payload = std::mem::replace(&mut hit.action.payload, "{malformed".into());
    Ok((
        payload,
        ChatUiRuntimeInput::PointerPress {
            x: point.0,
            y: point.1,
            extend_selection: false,
        },
    ))
}

fn restore_action(
    frame: &mut katana_chat_ui::kuc::ChatUiRuntimeFrame,
    payload: String,
) -> Result<(), String> {
    let hit = frame
        .action_hits
        .iter_mut()
        .find(|hit| hit.action.payload == "{malformed")
        .ok_or("rejected action was removed")?;
    hit.action.payload = payload;
    Ok(())
}
