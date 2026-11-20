use super::super::{
    ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, ChatUiRuntimeInput,
    ChatUiRuntimeViewport,
};
use super::helpers::{find_node, permission_surface};
use katana_ui_core::raster_host::UiTreeRenderArea;

const VIEWPORT: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(240, 201, 1.0);
const DETAIL_COUNT: usize = 100;
const OPTION_COUNT: usize = 3;
const LARGE_SCROLL: i32 = 100_000;
const BOTTOM_PADDING: usize = 16;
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

#[test]
fn short_permission_details_wheel_keeps_outer_offset_and_reaches_last_detail()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = long_permission()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let outer_before = runtime
        .frame_scroll_y
        .ok_or("outer scroll must be active")?;
    assert!(outer_before > 0);
    scroll_context(&mut runtime, &frame)?;
    assert!(
        runtime.permission_scroll_y > 0,
        "visible details wheel must scroll details"
    );
    assert_eq!(runtime.frame_scroll_y, Some(outer_before));
    let last = runtime.render(&surface, VIEWPORT)?;
    let id = format!("chat.permission.context.detail.{}", DETAIL_COUNT - 1);
    assert!(
        last.node_hits
            .iter()
            .any(|hit| hit.node_id.as_str() == id && hit.rect.height > 0)
    );
    Ok(())
}

#[test]
fn outer_permission_height_ends_at_actual_footer_instead_of_nested_document()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = long_permission()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let outer = find_node(frame.tree.root(), "chat.frame.scroll").ok_or("outer scroll missing")?;
    let footer_bottom = footer_bottom(&runtime, &frame)?;
    assert_eq!(
        outer.props().scroll_area.content_height as usize,
        footer_bottom + BOTTOM_PADDING,
        "nested permission document must not extend outer scroll content"
    );
    Ok(())
}

fn scroll_context(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    let point = visible_context(frame)?;
    let _ = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::Scroll {
            x: point.0,
            y: point.1,
            delta_x: 0,
            delta_y: LARGE_SCROLL,
        },
    )?;
    Ok(())
}

fn footer_bottom(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
) -> Result<usize, Box<dyn std::error::Error>> {
    let hits = runtime.renderer.document_node_hit_rects(
        frame.tree.root(),
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width: VIEWPORT.width as usize,
            height: usize::MAX,
            scroll_y: 0.0,
        },
    );
    let footer_bottom = hits
        .iter()
        .filter(|hit| {
            matches!(
                hit.node_id.as_str(),
                "chat.composer.submit" | "chat.composer.stop"
            )
        })
        .map(|hit| hit.rect.y + hit.rect.height)
        .max()
        .ok_or("actual footer action missing")?;
    Ok(footer_bottom)
}

fn visible_context(frame: &ChatUiRuntimeFrame) -> Result<(f32, f32), Box<dyn std::error::Error>> {
    let detail = frame
        .node_hits
        .iter()
        .find(|hit| {
            crate::kuc::permission::is_context_leaf_id(hit.node_id.as_str())
                && hit.rect.width > 0
                && hit.rect.height > 0
        })
        .ok_or("actual viewport must expose a permission detail")?;
    Ok(detail.rect.center_point())
}

fn long_permission() -> Result<crate::ChatUiSurface, Box<dyn std::error::Error>> {
    let mut surface = permission_surface();
    let request = surface
        .vendor_bar
        .permission_request
        .as_mut()
        .ok_or("permission missing")?;
    request.details = (0..DETAIL_COUNT)
        .map(|index| format!("detail {index}: visible operation context 日本語"))
        .collect();
    let template = request
        .options
        .first()
        .ok_or("permission option missing")?
        .clone();
    request.options = (0..OPTION_COUNT)
        .map(|index| {
            let mut option = template.clone();
            option.id = format!("option-{index}");
            option.label = format!("Action {index}");
            option
        })
        .collect();
    Ok(surface)
}
