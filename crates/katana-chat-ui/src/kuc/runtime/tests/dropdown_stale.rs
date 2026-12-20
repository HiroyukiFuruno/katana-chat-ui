use super::super::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, ChatUiRuntimeInput};
use super::helpers::{VIEWPORT, dropdown_surface, hit};
use crate::{ChatUiAction, ChatUiSurface};

#[test]
fn outdated_control_options_are_rejected_after_the_surface_changes()
-> Result<(), Box<dyn std::error::Error>> {
    for remove_options in [false, true] {
        let mut surface = dropdown_surface();
        let mut runtime = ChatUiRuntime::light(&surface)?;
        let old = open_control(&mut runtime, &surface)?;
        let option = old
            .action_hits
            .iter()
            .find(|hit| hit.action.target.as_str() == "chat.composer.control.0.option.0")
            .ok_or("first control option must be visible")?;
        if remove_options {
            surface.vendor_bar.controls[0].options.clear();
        } else {
            surface.vendor_bar.controls[0].enabled = false;
        }
        let _ = runtime.render(&surface, VIEWPORT)?;
        let effects = press(&mut runtime, &old, option.center_point())?;
        assert!(!effects.iter().any(|effect| matches!(
            effect,
            ChatUiRuntimeEffect::Action(ChatUiAction::SelectVendorControl { .. })
        )));
    }
    Ok(())
}

fn open_control(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let mut frame = runtime.render(surface, VIEWPORT)?;
    for id in ["chat.composer.settings", "chat.composer.control.0"] {
        let point = hit(&frame.node_hits, id)
            .ok_or("control trigger missing")?
            .rect
            .center_point();
        let _ = press(runtime, &frame, point)?;
        frame = runtime.render(surface, VIEWPORT)?;
    }
    Ok(frame)
}

fn press(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    (x, y): (f32, f32),
) -> Result<Vec<ChatUiRuntimeEffect>, Box<dyn std::error::Error>> {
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
