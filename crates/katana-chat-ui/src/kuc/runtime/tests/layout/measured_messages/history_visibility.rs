use super::STORYBOOK_VIEWPORT;
use super::fixtures::{long_storybook_surface, surface_with_history};
use super::history_scroll::assert_history_viewport_is_bounded;
use super::pixel::{
    assert_history_row_visible, assert_history_viewport_pixels_match, history_scroll_rect,
};
use super::scroll::{open_storybook_history, scroll_thread_to_end, thread_scroll_offset};
use crate::kuc::runtime::tests::helpers::find_node;
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeFrame};
use katana_ui_core::theme::ThemeSnapshot;

#[test]
fn storybook_history_is_immediately_visible_below_the_header()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = long_storybook_surface()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let before = runtime.render(&surface, STORYBOOK_VIEWPORT)?;
    let thread_offset = scroll_thread_to_end(&mut runtime, &surface, &before)?;
    surface = open_storybook_history(&mut runtime, &surface, 1)?;
    let opened = runtime.render(&surface, STORYBOOK_VIEWPORT)?;
    assert_history_row_visible(&runtime, &opened, 0)?;
    assert_history_viewport_is_bounded(&opened)?;
    assert_eq!(thread_offset, thread_scroll_offset(&runtime, &opened)?);
    assert!(
        opened
            .action_hits
            .iter()
            .any(|hit| hit.action.payload.contains("ToggleHistory"))
    );
    assert_eq!(before.composer.bounds, opened.composer.bounds);
    Ok(())
}

#[test]
fn visible_history_hides_thread_pixels_and_background_actions()
-> Result<(), Box<dyn std::error::Error>> {
    let mut first_surface = long_storybook_surface()?;
    let mut first_runtime = ChatUiRuntime::light(&first_surface)?;
    first_surface = open_storybook_history(&mut first_runtime, &first_surface, 1)?;
    let first = first_runtime.render(&first_surface, STORYBOOK_VIEWPORT)?;

    let mut second_surface = long_storybook_surface()?;
    second_surface.message_list.messages[0].body =
        "# A different conversation\n\nThis body must never appear through the open history overlay."
            .to_string();
    second_surface = surface_with_history(&second_surface, 1);
    let mut second_runtime = ChatUiRuntime::light(&second_surface)?;
    let second = second_runtime.render(&second_surface, STORYBOOK_VIEWPORT)?;

    let viewport = history_scroll_rect(&first)?;
    assert_eq!(
        viewport,
        history_scroll_rect(&second)?,
        "history viewport geometry must not depend on conversation content"
    );
    assert_history_viewport_pixels_match(&first, &second, viewport);
    assert_history_hides_thread(&first);

    let mut dark_first_runtime = ChatUiRuntime::new(ThemeSnapshot::dark(), &first_surface)?;
    let mut dark_second_runtime = ChatUiRuntime::new(ThemeSnapshot::dark(), &second_surface)?;
    let dark_first = dark_first_runtime.render(&first_surface, STORYBOOK_VIEWPORT)?;
    let dark_second = dark_second_runtime.render(&second_surface, STORYBOOK_VIEWPORT)?;
    assert_history_viewport_pixels_match(
        &dark_first,
        &dark_second,
        history_scroll_rect(&dark_first)?,
    );
    assert_history_hides_thread(&dark_first);
    Ok(())
}

pub(super) fn assert_history_hides_thread(frame: &ChatUiRuntimeFrame) {
    assert!(
        frame
            .action_hits
            .iter()
            .all(|hit| { !hit.action.target.as_str().starts_with("chat.message.") })
    );
    assert!(find_node(frame.tree.root(), "chat.frame.thread").is_none());
    assert!(find_node(frame.tree.root(), "chat.history.empty-label").is_none());
}

#[test]
fn empty_history_label_is_only_rendered_without_sessions() -> Result<(), Box<dyn std::error::Error>>
{
    let mut empty_surface = long_storybook_surface()?;
    empty_surface.history_panel.visible = true;
    let mut empty_runtime = ChatUiRuntime::light(&empty_surface)?;
    let empty = empty_runtime.render(&empty_surface, STORYBOOK_VIEWPORT)?;
    assert!(find_node(empty.tree.root(), "chat.history.empty-label").is_some());

    let session_surface = surface_with_history(&empty_surface, 1);
    let mut session_runtime = ChatUiRuntime::light(&session_surface)?;
    let session = session_runtime.render(&session_surface, STORYBOOK_VIEWPORT)?;
    assert!(find_node(session.tree.root(), "chat.history.empty-label").is_none());
    Ok(())
}
