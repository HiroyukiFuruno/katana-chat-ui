use super::super::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeInput};
use super::helpers::{NARROW_VIEWPORT, VIEWPORT, dropdown_surface, find_node, hit};
use crate::ChatUiAction;

#[test]
fn provider_dropdown_renders_option_and_dispatches_typed_vendor_action()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = dropdown_surface();
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let opened = open(
        &mut runtime,
        &surface,
        VIEWPORT,
        "chat.chrome.provider-selector",
    )?;
    let option = action_hit(&opened, "chat.chrome.provider-option.1")?;
    assert!(find_node(opened.tree.root(), "chat.dropdown.menu").is_some());
    let effects = press(&mut runtime, &opened, option)?;
    assert!(effects.iter().any(|effect| matches!(
        effect,
        ChatUiRuntimeEffect::Action(ChatUiAction::SelectVendor { vendor_id }) if vendor_id == "codex-cli"
    )));
    Ok(())
}

#[test]
fn composer_dropdown_option_in_its_panel_dispatches_its_typed_action()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = dropdown_surface();
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let opened = open(
        &mut runtime,
        &surface,
        NARROW_VIEWPORT,
        "chat.composer.control.0",
    )?;
    let option = action_hit(&opened, "chat.composer.control.0.option.3")?;
    assert_panel_option_hits(&opened, "chat.composer.control.0.option.")?;
    let effects = press(&mut runtime, &opened, option)?;
    assert!(effects.iter().any(|effect| matches!(
        effect,
        ChatUiRuntimeEffect::Action(ChatUiAction::SelectVendorControl { key, value })
            if key == "model" && value == "claude-instant"
    )));
    Ok(())
}

#[test]
fn outside_and_composer_presses_close_an_open_dropdown() -> Result<(), Box<dyn std::error::Error>> {
    let surface = dropdown_surface();
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let opened = open(
        &mut runtime,
        &surface,
        VIEWPORT,
        "chat.chrome.provider-selector",
    )?;
    close_after_press(&mut runtime, &surface, &opened, (0.0, 200.0))?;
    let opened = open(
        &mut runtime,
        &surface,
        VIEWPORT,
        "chat.chrome.provider-selector",
    )?;
    close_after_press(&mut runtime, &surface, &opened, composer_point(&opened))
}

fn close_after_press(
    runtime: &mut ChatUiRuntime,
    surface: &crate::ChatUiSurface,
    frame: &super::super::ChatUiRuntimeFrame,
    point: (f32, f32),
) -> Result<(), Box<dyn std::error::Error>> {
    let _ = press(runtime, frame, point)?;
    assert_dropdown_closed(runtime, surface, VIEWPORT)
}

fn composer_point(frame: &super::super::ChatUiRuntimeFrame) -> (f32, f32) {
    (
        frame.composer.bounds.x as f32 + 4.0,
        frame.composer.bounds.y as f32 + 4.0,
    )
}

fn assert_panel_option_hits(
    frame: &super::super::ChatUiRuntimeFrame,
    prefix: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let _ = find_node(frame.tree.root(), "chat.dropdown.menu")
        .ok_or_else(|| std::io::Error::other("missing dropdown menu"))?;
    let hits = frame
        .action_hits
        .iter()
        .filter(|hit| hit.action.target.as_str().starts_with(prefix))
        .collect::<Vec<_>>();
    assert!(!hits.is_empty());
    for hit in hits {
        assert!(hit.rect.x + hit.rect.width <= frame.viewport.width as usize);
        assert!(hit.rect.y + hit.rect.height <= frame.viewport.height as usize);
        let input = frame.composer.bounds;
        assert!(
            input.height == 0
                || hit.rect.y + hit.rect.height <= input.y as usize
                || hit.rect.y >= input.y.saturating_add_unsigned(input.height) as usize
        );
    }
    Ok(())
}

fn open(
    runtime: &mut ChatUiRuntime,
    surface: &crate::ChatUiSurface,
    viewport: super::super::ChatUiRuntimeViewport,
    node_id: &str,
) -> Result<super::super::ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let frame = if node_id.starts_with("chat.composer.control.") {
        open(runtime, surface, viewport, "chat.composer.settings")?
    } else {
        runtime.render(surface, viewport)?
    };
    let trigger = hit(&frame.node_hits, node_id)
        .ok_or_else(|| std::io::Error::other("missing dropdown trigger"))?;
    let _ = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x: trigger.rect.center_point().0,
            y: trigger.rect.center_point().1,
            extend_selection: false,
        },
    )?;
    runtime.render(surface, viewport).map_err(Into::into)
}

fn action_hit(
    frame: &super::super::ChatUiRuntimeFrame,
    target: &str,
) -> Result<(f32, f32), Box<dyn std::error::Error>> {
    frame
        .action_hits
        .iter()
        .find(|value| value.action.target.as_str() == target)
        .map(katana_ui_core::raster_host::UiTreeHostActionHit::center_point)
        .ok_or_else(|| std::io::Error::other("missing dropdown option").into())
}

fn press(
    runtime: &mut ChatUiRuntime,
    frame: &super::super::ChatUiRuntimeFrame,
    point: (f32, f32),
) -> Result<Vec<ChatUiRuntimeEffect>, Box<dyn std::error::Error>> {
    runtime
        .dispatch(
            frame,
            ChatUiRuntimeInput::PointerPress {
                x: point.0,
                y: point.1,
                extend_selection: false,
            },
        )
        .map_err(Into::into)
}

fn assert_dropdown_closed(
    runtime: &mut ChatUiRuntime,
    surface: &crate::ChatUiSurface,
    viewport: super::super::ChatUiRuntimeViewport,
) -> Result<(), Box<dyn std::error::Error>> {
    let frame = runtime.render(surface, viewport)?;
    if find_node(frame.tree.root(), "chat.dropdown.menu").is_some() {
        return Err(std::io::Error::other("dropdown must close").into());
    }
    Ok(())
}
