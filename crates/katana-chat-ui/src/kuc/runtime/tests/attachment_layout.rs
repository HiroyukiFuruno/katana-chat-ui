use super::super::{
    ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, ChatUiRuntimeInput,
    ChatUiRuntimeViewport,
};
use super::helpers::{find_node, responsive_surface};
use crate::{Attachment, ChatUiAction};
use katana_ui_core::raster_host::UiTreeHostActionHit;

const ATTACHMENTS: usize = 3;
const ACTION_HEIGHT: usize = 44;
const INPUT_HEIGHT: u32 = 88;
const LARGE_SCROLL: i32 = 100_000;

#[path = "attachment_layout/public_control.rs"]
mod public_control;

#[test]
fn attachments_keep_send_stop_and_remove_reachable_at_normal_height()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(640, 900, 1.0))
}

#[test]
fn attachments_keep_send_stop_and_remove_reachable_at_short_height()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(240, 201, 1.0))
}

#[test]
fn attachments_keep_send_stop_and_remove_reachable_at_normal_height_retina()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(640, 900, 2.0))
}

#[test]
fn attachments_keep_send_stop_and_remove_reachable_at_short_height_retina()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(240, 201, 2.0))
}

fn exercise(viewport: ChatUiRuntimeViewport) -> Result<(), Box<dyn std::error::Error>> {
    for stopping in [false, true] {
        let source = source(stopping);
        let mut runtime = ChatUiRuntime::light(&source)?;
        let first = runtime.render(&source, viewport)?;
        assert_eq!(first.composer.bounds.height, INPUT_HEIGHT);
        assert!(first.composer.bounds.y >= 0);
        assert!(
            first
                .composer
                .bounds
                .y
                .saturating_add_unsigned(INPUT_HEIGHT)
                <= viewport.height as i32
        );
        let frame = reveal_footer(&mut runtime, &source, viewport, first)?;
        let primary = primary(&frame, stopping)?;
        assert_eq!(
            primary.rect.height, ACTION_HEIGHT,
            "primary must retain its full visible target"
        );
        assert!(primary.rect.y + primary.rect.height <= viewport.height as usize);
        assert_paint(&frame, primary, runtime.canvas_background)?;
        assert_dispatch(&mut runtime, &frame, stopping)?;
        assert_outside(&mut runtime, &frame)?;
    }
    Ok(())
}

fn assert_outside(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    for (x, y) in [
        (frame.viewport.width as f32, 180.0),
        (-1.0, 180.0),
        (200.0, frame.viewport.height as f32),
    ] {
        let effects = runtime.dispatch(
            frame,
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
    }
    Ok(())
}

fn source(stopping: bool) -> crate::ChatUiSurface {
    let mut source = responsive_surface();
    source.composer.attachments = (0..ATTACHMENTS)
        .map(|index| Attachment::text(format!("attachment-{index}"), format!("payload-{index}")))
        .collect();
    source.composer.send_available = true;
    source.composer.send_enabled = true;
    source.composer.send.enabled = true;
    source.composer.stop_enabled = stopping;
    source.composer.stop.enabled = true;
    source
}

fn reveal_footer(
    runtime: &mut ChatUiRuntime,
    source: &crate::ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    first: ChatUiRuntimeFrame,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    if find_node(first.tree.root(), "chat.frame.scroll").is_none() {
        return Ok(first);
    }
    let _ = runtime.dispatch(
        &first,
        ChatUiRuntimeInput::Scroll {
            x: 0.0,
            y: 0.0,
            delta_x: 0,
            delta_y: LARGE_SCROLL,
        },
    )?;
    runtime.render(source, viewport).map_err(Into::into)
}

fn primary(
    frame: &ChatUiRuntimeFrame,
    stopping: bool,
) -> Result<&UiTreeHostActionHit, Box<dyn std::error::Error>> {
    let id = if stopping {
        "chat.composer.stop"
    } else {
        "chat.composer.submit"
    };
    frame
        .action_hits
        .iter()
        .find(|hit| hit.action.target.as_str() == id)
        .ok_or_else(|| {
            format!("actual primary hit missing with {ATTACHMENTS} attachments: {id}").into()
        })
}

fn assert_dispatch(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    stopping: bool,
) -> Result<(), Box<dyn std::error::Error>> {
    let id = format!("chat.composer.attachment.{}", ATTACHMENTS - 1);
    let remove = frame
        .action_hits
        .iter()
        .find(|hit| hit.action.target.as_str() == id)
        .ok_or("last attachment remove must be reachable")?;
    assert_eq!(remove.rect.height, ACTION_HEIGHT);
    assert_eq!(remove.rect.width, ACTION_HEIGHT);
    assert_eq!(remove.action.label, "attachment-2\npayload-2");
    assert_paint(frame, remove, runtime.canvas_background)?;
    let effects = press(runtime, frame, remove)?;
    assert_actions(
        &effects,
        ChatUiAction::RemoveAttachment {
            index: ATTACHMENTS - 1,
        },
    );
    let effects = press(runtime, frame, primary(frame, stopping)?)?;
    let expected = if stopping {
        ChatUiAction::Stop
    } else {
        ChatUiAction::Submit
    };
    assert_actions(&effects, expected);
    Ok(())
}

fn assert_actions(effects: &[ChatUiRuntimeEffect], expected: ChatUiAction) {
    let actions = effects
        .iter()
        .filter_map(|effect| match effect {
            ChatUiRuntimeEffect::Action(action) => Some(action),
            _ => None,
        })
        .collect::<Vec<_>>();
    assert_eq!(actions, [&expected]);
}

fn press(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    hit: &UiTreeHostActionHit,
) -> Result<Vec<ChatUiRuntimeEffect>, Box<dyn std::error::Error>> {
    let point = hit.center_point();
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

fn assert_paint(
    frame: &ChatUiRuntimeFrame,
    hit: &UiTreeHostActionHit,
    background: u32,
) -> Result<(), Box<dyn std::error::Error>> {
    let physical = |value: usize| (value as f32 * frame.viewport.scale_factor).round() as usize;
    let x = physical(hit.rect.x + hit.rect.width / 2);
    for y in hit.rect.y..hit.rect.y + ACTION_HEIGHT {
        assert!(
            (physical(hit.rect.x)..physical(hit.rect.x + hit.rect.width)).any(|x| frame
                .rgba
                .pixels
                .get(physical(y) * frame.rgba.width as usize + x)
                .is_some_and(|pixel| *pixel != background)),
            "44px control row {y} missing"
        );
    }
    for logical_y in [hit.rect.y, hit.rect.y + ACTION_HEIGHT - 1] {
        let y = physical(logical_y);
        let pixel = frame
            .rgba
            .pixels
            .get(y * frame.rgba.width as usize + x)
            .ok_or("paint border missing")?;
        assert_ne!(
            *pixel,
            background,
            "full-height control must paint: target={}, hit={:?}, y={logical_y}, input={:?}",
            hit.action.target.as_str(),
            hit.rect,
            frame.composer.bounds
        );
    }
    Ok(())
}
