use super::super::helpers::permission_surface;
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeInput, ChatUiRuntimeViewport};

const NEXT_REQUEST_ID: u64 = 8;
const STALE_VIEWPORT: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(640, 480, 1.0);

#[test]
fn outdated_permission_frames_cannot_respond_to_replaced_or_removed_requests()
-> Result<(), Box<dyn std::error::Error>> {
    let mut leaks = Vec::new();
    for next in [Some(NEXT_REQUEST_ID), None] {
        for target in ["chat.permission.option.0", "chat.permission.cancel"] {
            let effects = stale_effects(next, target)?;
            if effects.iter().any(|effect| {
                matches!(
                    effect,
                    ChatUiRuntimeEffect::Action(crate::ChatUiAction::RespondPermission { .. })
                )
            }) {
                leaks.push(format!("next={next:?} old={target}"));
            }
        }
    }
    assert!(
        leaks.is_empty(),
        "stale permission actions escaped: {leaks:?}"
    );
    Ok(())
}

fn stale_effects(
    next: Option<u64>,
    target: &str,
) -> Result<Vec<ChatUiRuntimeEffect>, Box<dyn std::error::Error>> {
    let mut surface = permission_surface();
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let old = runtime.render(&surface, STALE_VIEWPORT)?;
    let hit = old
        .action_hits
        .iter()
        .find(|hit| hit.action.target.as_str() == target)
        .ok_or("old permission action must be visible")?;
    let point = hit.center_point();
    replace_permission(&mut surface, next)?;
    let _ = runtime.render(&surface, STALE_VIEWPORT)?;
    runtime
        .dispatch(
            &old,
            ChatUiRuntimeInput::PointerPress {
                x: point.0,
                y: point.1,
                extend_selection: false,
            },
        )
        .map_err(Into::into)
}

fn replace_permission(
    surface: &mut crate::ChatUiSurface,
    next: Option<u64>,
) -> Result<(), Box<dyn std::error::Error>> {
    if let Some(id) = next {
        surface
            .vendor_bar
            .permission_request
            .as_mut()
            .ok_or("existing permission missing")?
            .request_id = id;
    } else {
        surface.vendor_bar.permission_request = None;
    }
    Ok(())
}
