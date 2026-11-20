use super::super::{ChatUiRuntime, ChatUiRuntimeInput, ChatUiRuntimeViewport};
use super::helpers::{
    VIEWPORT, activity_surface, conversation_surface, dropdown_surface, find_node, hit,
    markdown_surface, surface,
};
use crate::ChatUiSurface;
use katana_ui_core::raster_host::UiTreeNodeHit;
use katana_ui_core::render_model::{UiDimension, UiNodeKind};

const NARROW_VIEWPORT: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(120, 300, 1.0);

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

#[test]
fn user_and_agent_cards_use_the_actual_width_contract() -> Result<(), Box<dyn std::error::Error>> {
    let surface = conversation_surface()?;
    for width in [120, 320, 560] {
        let mut runtime = ChatUiRuntime::light(&surface)?;
        let viewport = ChatUiRuntimeViewport::new(width, VIEWPORT.height, 1.0);
        let frame = runtime.render(&surface, viewport)?;
        assert_message_lane(&frame, width)?;
    }
    Ok(())
}

fn assert_message_lane(
    frame: &super::super::ChatUiRuntimeFrame,
    width: u32,
) -> Result<(), Box<dyn std::error::Error>> {
    let user = node_hit(frame, "chat.message.1.body.0")?;
    let agent = node_hit(frame, "chat.message.2.body.0")?;
    let composer_width = usize::try_from(frame.composer.bounds.width)?;
    let lane_left = usize::try_from(frame.composer.bounds.x)?;
    assert_eq!(
        composer_width, agent.rect.width,
        "viewport {width}, agent {:?}",
        agent.rect
    );
    assert_eq!(lane_left, agent.rect.x, "viewport {width}");
    assert!(
        user.rect.x + user.rect.width <= lane_left + composer_width,
        "viewport {width}, user {:?}, lane left {lane_left}, width {composer_width}",
        user.rect
    );
    for body in [user, agent] {
        assert_pointer_boundary(body);
    }
    if width == 560 {
        assert!(user.rect.x > agent.rect.x);
        assert!(user.rect.width < agent.rect.width);
    }
    Ok(())
}

fn assert_pointer_boundary(body: &UiTreeNodeHit) {
    let left = body.rect.x as f32;
    let right = (body.rect.x + body.rect.width) as f32;
    let middle_y = body.rect.y as f32 + body.rect.height as f32 / 2.0;
    assert!(body.contains_point(left + 0.5, middle_y));
    assert!(body.contains_point(right - 0.5, middle_y));
    assert!(!body.contains_point(left - 0.5, middle_y));
    assert!(!body.contains_point(right + 0.5, middle_y));
}

#[test]
fn activity_card_remains_smaller_than_the_agent_composer_width()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = activity_surface()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let activity = hit(&frame.node_hits, "chat.message.1.status")
        .ok_or_else(|| std::io::Error::other("missing activity card"))?;
    let composer_width = usize::try_from(frame.composer.bounds.width).unwrap_or(usize::MAX);

    assert!(activity.rect.width + 16 < composer_width);
    assert!(activity.rect.width + 16 >= 64);
    Ok(())
}

#[test]
fn runtime_frame_preserves_structured_markdown_nodes() -> Result<(), Box<dyn std::error::Error>> {
    let surface = markdown_surface()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let heading = find_node(frame.tree.root(), "chat.message.1.body.0")
        .ok_or_else(|| std::io::Error::other("missing heading"))?;
    let code = find_node(frame.tree.root(), "chat.message.1.body.1")
        .ok_or_else(|| std::io::Error::other("missing code block"))?;
    let list = find_node(frame.tree.root(), "chat.message.1.body.2")
        .ok_or_else(|| std::io::Error::other("missing list"))?;
    let table = find_node(frame.tree.root(), "chat.message.1.body.3")
        .ok_or_else(|| std::io::Error::other("missing table"))?;

    assert_eq!("heading", heading.props().text.role);
    assert_eq!(UiNodeKind::Panel, code.kind());
    assert_eq!(UiNodeKind::List, list.kind());
    assert_eq!(UiNodeKind::Grid, table.kind());
    Ok(())
}

#[path = "layout/responsive.rs"]
mod responsive;

#[path = "layout/header_geometry.rs"]
mod header_geometry;

#[path = "layout/settings_geometry.rs"]
mod settings_geometry;

#[path = "layout/requirements.rs"]
mod requirements;

#[path = "layout/visual.rs"]
mod visual;

#[path = "layout/measured_messages.rs"]
mod measured_messages;
