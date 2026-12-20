use super::super::super::{ChatUiRuntime, ChatUiRuntimeInput};
use super::super::helpers::{VIEWPORT, dropdown_surface, hit, surface};
use super::{NARROW_VIEWPORT, header_geometry};
use super::{action_hit, assert_settings_controls, expected_composer_top, node_hit};

#[test]
fn composer_is_fixed_to_the_viewport_bottom() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("hello");
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    assert_eq!(
        usize::try_from(expected_composer_top(&surface, VIEWPORT.height))?,
        header_geometry::frame_top(&frame, "chat.frame.composer")?
    );
    header_geometry::assert_input_bounds_match(&runtime, &frame)?;
    header_geometry::assert_fixed_bottom(&frame)?;
    assert_eq!(560, frame.composer.bounds.width);
    assert!(
        frame
            .composer
            .bounds
            .y
            .saturating_add_unsigned(frame.composer.bounds.height)
            <= 480
    );
    Ok(())
}

#[test]
fn narrow_viewport_keeps_the_composer_input_visible() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("hello");
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, NARROW_VIEWPORT)?;
    assert_eq!(16, frame.composer.bounds.x);
    assert_eq!(88, frame.composer.bounds.width);
    assert!(frame.composer.bounds.y >= 0);
    assert!(
        frame
            .composer
            .bounds
            .y
            .saturating_add_unsigned(frame.composer.bounds.height)
            <= i32::try_from(NARROW_VIEWPORT.height)?
    );
    Ok(())
}

#[test]
fn context_information_is_above_and_separate_from_send() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("hello");
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let context = hit(&frame.node_hits, "chat.composer.usage")
        .ok_or_else(|| std::io::Error::other("missing context information"))?;
    let send = frame
        .action_hits
        .iter()
        .find(|hit| hit.action.payload.contains("Submit"))
        .ok_or_else(|| std::io::Error::other("missing send action"))?;
    assert!(context.rect.height > 0);
    assert!(context.rect.x + context.rect.width <= VIEWPORT.width as usize);
    assert!(action_hit(&frame, "Attach").is_err());
    assert_eq!((96, 44), (send.rect.width, send.rect.height));
    assert!(context.rect.y + context.rect.height <= send.rect.y);
    Ok(())
}

#[test]
fn header_and_composer_controls_have_separate_visible_bounds()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = dropdown_surface();
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let selector = node_hit(&frame, "chat.chrome.provider-selector")?;
    let title = node_hit(&frame, "chat.chrome.title")?;
    let settings = node_hit(&frame, "chat.composer.settings")?;
    let new_chat = action_hit(&frame, "NewChat")?;
    let history = action_hit(&frame, "ToggleHistory")?;

    assert_eq!((160, 44), (selector.rect.width, selector.rect.height));
    assert!(selector.rect.x.saturating_add(selector.rect.width) <= title.rect.x);
    assert_eq!((44, 44), (new_chat.rect.width, new_chat.rect.height));
    assert_eq!((44, 44), (history.rect.width, history.rect.height));
    assert_eq!(44, settings.rect.height);
    assert!(selector.rect.y + selector.rect.height < settings.rect.y);
    let (x, y) = settings.rect.center_point();
    let _ = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection: false,
        },
    )?;
    let opened = runtime.render(&surface, VIEWPORT)?;
    assert_settings_controls(&mut runtime, &surface, &opened)?;
    Ok(())
}
