use super::super::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeInput};
use super::helpers::{VIEWPORT, dropdown_surface, find_node, hit};

#[test]
fn disabled_control_trigger_does_not_open_or_emit_an_action()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = dropdown_surface();
    surface.vendor_bar.controls[0].enabled = false;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let _ = press_node(&mut runtime, &frame, "chat.composer.settings")?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let trigger = hit(&frame.node_hits, "chat.composer.control.0")
        .ok_or("disabled control must retain its visible bounds")?;
    let (x, y) = trigger.rect.center_point();
    let effects = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection: false,
        },
    )?;
    assert!(
        !effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Action(_)))
    );
    let after = runtime.render(&surface, VIEWPORT)?;
    assert!(find_node(after.tree.root(), "chat.composer.control.0.field").is_some());
    assert!(find_node(after.tree.root(), "chat.composer.control.0.option.0").is_none());
    Ok(())
}

fn press_node(
    runtime: &mut ChatUiRuntime,
    frame: &super::super::ChatUiRuntimeFrame,
    id: &str,
) -> Result<Vec<ChatUiRuntimeEffect>, Box<dyn std::error::Error>> {
    let trigger = hit(&frame.node_hits, id).ok_or("trigger must be visible")?;
    let (x, y) = trigger.rect.center_point();
    runtime
        .dispatch(
            frame,
            ChatUiRuntimeInput::PointerPress {
                x,
                y,
                extend_selection: false,
            },
        )
        .map_err(Into::into)
}

#[test]
fn provider_without_choices_keeps_the_conversation_visible()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = dropdown_surface();
    surface.vendor_bar.vendor_options.clear();
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let trigger = hit(&frame.node_hits, "chat.chrome.provider-selector")
        .ok_or("disabled provider must retain visible bounds")?;
    let (x, y) = trigger.rect.center_point();
    let effects = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection: false,
        },
    )?;
    assert!(effects.is_empty());
    let after = runtime.render(&surface, VIEWPORT)?;
    assert!(find_node(after.tree.root(), "chat.thread").is_some());
    assert!(find_node(after.tree.root(), "chat.dropdown.scroll").is_none());
    Ok(())
}
