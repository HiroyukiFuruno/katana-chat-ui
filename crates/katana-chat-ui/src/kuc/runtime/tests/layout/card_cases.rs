use super::super::super::{ChatUiRuntime, ChatUiRuntimeViewport};
use super::super::helpers::{
    VIEWPORT, activity_surface, conversation_surface, find_node, hit, markdown_surface,
};
use super::node_hit;
use katana_ui_core::raster_host::UiTreeNodeHit;
use katana_ui_core::render_model::UiNodeKind;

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
    frame: &crate::kuc::ChatUiRuntimeFrame,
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
