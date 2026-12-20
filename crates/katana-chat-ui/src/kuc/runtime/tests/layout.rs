use super::super::{ChatUiRuntime, ChatUiRuntimeInput, ChatUiRuntimeViewport};
use super::helpers::{VIEWPORT, find_node, hit};
use crate::ChatUiSurface;
use katana_ui_core::render_model::UiDimension;
const NARROW_VIEWPORT: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(120, 300, 1.0);
fn node_hit<'a>(
    frame: &'a super::super::ChatUiRuntimeFrame,
    id: &str,
) -> Result<&'a katana_ui_core::raster_host::UiTreeNodeHit, Box<dyn std::error::Error>> {
    hit(&frame.node_hits, id).ok_or_else(|| format!("missing node hit: {id}").into())
}

fn action_hit<'a>(
    frame: &'a super::super::ChatUiRuntimeFrame,
    action: &str,
) -> Result<&'a katana_ui_core::raster_host::UiTreeHostActionHit, Box<dyn std::error::Error>> {
    frame
        .action_hits
        .iter()
        .find(|hit| hit.action.payload.contains(action))
        .ok_or_else(|| format!("missing action hit: {action}").into())
}

fn assert_settings_controls(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    frame: &super::super::ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    let first = node_hit(frame, "chat.composer.control.0")?;
    let width = frame.composer.bounds.width as usize;
    assert_eq!((width, 44), (first.rect.width, first.rect.height));
    assert_eq!(usize::try_from(frame.composer.bounds.x)?, first.rect.x);
    scroll_settings(runtime, frame, 64)?;
    let scrolled = runtime.render(surface, VIEWPORT)?;
    let second = node_hit(&scrolled, "chat.composer.control.1")?;
    assert_eq!((width, 44), (second.rect.width, second.rect.height));
    assert_eq!(first.rect.x, second.rect.x);
    assert_eq!(frame.composer.bounds, scrolled.composer.bounds);
    assert_eq!(
        action_hit(frame, "Submit")?.rect,
        action_hit(&scrolled, "Submit")?.rect
    );
    let panel = find_node(scrolled.tree.root(), "chat.dropdown.scroll").ok_or("missing panel")?;
    let offset = panel.props().scroll_area.offset_y as usize;
    assert!(offset > 0);
    assert!(first.rect.y + first.rect.height < second.rect.y + offset);
    requirements::assert_setting_selection(runtime, surface, &scrolled)?;
    Ok(())
}

fn scroll_settings(
    runtime: &mut ChatUiRuntime,
    frame: &super::super::ChatUiRuntimeFrame,
    delta_y: i32,
) -> Result<(), Box<dyn std::error::Error>> {
    let panel =
        find_node(frame.tree.root(), "chat.dropdown.scroll").ok_or("settings panel missing")?;
    let (UiDimension::Px(left), UiDimension::Px(top)) = (
        &panel.props().common.margin.left,
        &panel.props().common.margin.top,
    ) else {
        return Err("settings panel must have pixel bounds".into());
    };
    let scroll = &panel.props().scroll_area;
    let _ = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::Scroll {
            x: f32::from(*left) + scroll.viewport_width as f32 / 2.0,
            y: f32::from(*top) + scroll.viewport_height as f32 / 2.0,
            delta_x: 0,
            delta_y,
        },
    )?;
    Ok(())
}

fn expected_composer_top(surface: &ChatUiSurface, height: u32) -> i32 {
    let settings = if surface.vendor_bar.controls.is_empty() {
        0
    } else {
        44
    };
    let composer_height = (88 + settings + 4 + 44).max(160);
    i32::try_from(height.saturating_sub(16 + composer_height)).unwrap_or(i32::MAX)
}

#[path = "layout/card_cases.rs"]
mod card_cases;
#[path = "layout/header_geometry.rs"]
mod header_geometry;
#[path = "layout/measured_messages.rs"]
mod measured_messages;
#[path = "layout/requirements.rs"]
mod requirements;
#[path = "layout/responsive.rs"]
mod responsive;
#[path = "layout/settings_geometry.rs"]
mod settings_geometry;
#[path = "layout/viewport_cases.rs"]
mod viewport_cases;
#[path = "layout/visual.rs"]
mod visual;
