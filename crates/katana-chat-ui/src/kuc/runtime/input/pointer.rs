mod bounds;
mod dropdown;
mod hit;
mod position;

use super::super::state::ChatUiRuntime;
use super::super::types::{
    ChatUiRuntimeEffect, ChatUiRuntimeError, ChatUiRuntimeFrame, ChatUiRuntimeInput,
};
use super::composer;
use super::effects;
use crate::{ChatUiAction, ChatUiActionMapper};
use katana_ui_core::text_surface::{TextSurfaceAction, TextSurfaceLayoutAction};

const PERMISSION_PREFIX: &str = "chat.permission.";

pub(super) fn dispatch(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    input: ChatUiRuntimeInput,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) -> Result<Option<ChatUiRuntimeInput>, ChatUiRuntimeError> {
    match input {
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection,
        } => press(runtime, frame, x, y, extend_selection, effects).map(|()| None),
        ChatUiRuntimeInput::PointerDrag { x, y } => {
            drag(runtime, frame, x, y, effects);
            Ok(None)
        }
        ChatUiRuntimeInput::PointerRelease => {
            release(runtime, frame, effects);
            Ok(None)
        }
        input => Ok(Some(input)),
    }
}

pub(super) fn press(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    x: f32,
    y: f32,
    extend_selection: bool,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) -> Result<(), ChatUiRuntimeError> {
    if route_permission(runtime, frame, x, y, effects)? {
        return Ok(());
    }
    if let Some(hit) = hit::action(frame, x, y) {
        if hit::enabled(frame, hit) {
            return dispatch_action(runtime, hit, effects);
        }
        return Ok(());
    }
    if bounds::inside_composer(frame, x, y) {
        dropdown::close_dropdown(runtime, effects);
        focus_and_select(runtime, frame, x, y, extend_selection, effects);
        return Ok(());
    }
    dropdown::toggle_dropdown(runtime, frame, x, y, effects);
    Ok(())
}

fn route_permission(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    x: f32,
    y: f32,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) -> Result<bool, ChatUiRuntimeError> {
    let Some(hit) = hit::permission(frame, x, y, PERMISSION_PREFIX) else {
        return Ok(runtime.permission_open);
    };
    if hit::enabled(frame, hit) {
        dispatch_action(runtime, hit, effects)?;
    }
    Ok(true)
}

fn dispatch_action(
    runtime: &mut ChatUiRuntime,
    hit: &katana_ui_core::raster_host::UiTreeHostActionHit,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) -> Result<(), ChatUiRuntimeError> {
    let action = ChatUiActionMapper::from_host_action(&hit.action)?;
    if !action_is_current(runtime, &action) {
        dropdown::close_dropdown(runtime, effects);
        return Ok(());
    }
    effects.push(ChatUiRuntimeEffect::Action(action));
    runtime.open_dropdown = None;
    runtime.frame_scroll_y = None;
    runtime.dropdown_scroll_y = 0;
    effects.push(ChatUiRuntimeEffect::Repaint);
    Ok(())
}

fn action_is_current(runtime: &ChatUiRuntime, action: &ChatUiAction) -> bool {
    match action {
        ChatUiAction::SelectVendor { vendor_id } => runtime
            .vendor_bar
            .vendor_options
            .iter()
            .any(|option| option.id == *vendor_id),
        ChatUiAction::SelectVendorControl { key, value } => {
            runtime.vendor_bar.controls.iter().any(|control| {
                control.key == *key && control.enabled && control.options.contains(value)
            })
        }
        ChatUiAction::RespondPermission {
            request_id,
            option_id,
        } => runtime
            .vendor_bar
            .permission_request
            .as_ref()
            .is_some_and(|request| {
                request.request_id == *request_id
                    && option_id
                        .as_ref()
                        .is_none_or(|id| request.options.iter().any(|option| option.id == *id))
            }),
        _ => true,
    }
}

pub(super) fn drag(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    x: f32,
    y: f32,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) {
    apply_layout(
        runtime,
        frame,
        TextSurfaceLayoutAction::PointerDrag {
            point: position::point(x, y),
        },
        effects,
    );
}

pub(super) fn release(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) {
    apply_layout(
        runtime,
        frame,
        TextSurfaceLayoutAction::PointerRelease,
        effects,
    );
}

fn focus_and_select(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    x: f32,
    y: f32,
    extend_selection: bool,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) {
    runtime.reveal_composer = true;
    composer::apply(runtime, TextSurfaceAction::SetFocus(true), effects);
    effects.push(ChatUiRuntimeEffect::FocusComposer);
    apply_layout(
        runtime,
        frame,
        TextSurfaceLayoutAction::PointerPress {
            point: position::point(x, y),
            extend_selection,
        },
        effects,
    );
}

fn apply_layout(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    action: TextSurfaceLayoutAction,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) {
    let outcome = runtime
        .composer
        .apply_layout_action(&frame.composer.layout, action);
    effects::collect(&outcome.events, frame.composer.submit_enabled, effects);
    effects::repaint(outcome.handled, effects);
}
