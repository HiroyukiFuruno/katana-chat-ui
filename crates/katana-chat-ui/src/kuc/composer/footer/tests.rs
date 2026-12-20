use super::footer;
use crate::{ChatSession, ChatUiAction, ChatUiActionMapper, ChatUiSurface};

use katana_ui_core::render_model::{UiDimension, UiHostActionPlan, UiNode, UiNodeKind, UiVariant};

#[path = "tests/raster.rs"]
mod raster;
#[path = "tests/usage.rs"]
mod usage;
#[path = "tests/visual.rs"]
mod visual;

#[test]
fn standard_footer_has_no_attach_action() -> Result<(), Box<dyn std::error::Error>> {
    let session = ChatSession::new();
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let node = footer(&surface.composer, &surface.vendor_bar, None, 560)?;

    assert!(find_node(&node, "chat.composer.attach").is_none());
    assert!(
        UiHostActionPlan::collect_from_root(&node)
            .iter()
            .all(|plan| !matches!(
                ChatUiActionMapper::from_host_action(plan),
                Ok(ChatUiAction::Attach)
            ))
    );
    Ok(())
}

fn find_node<'a>(node: &'a UiNode, id: &str) -> Option<&'a UiNode> {
    if node.id().as_str() == id {
        return Some(node);
    }
    node.children()
        .iter()
        .find_map(|child| find_node(child, id))
}

#[test]
fn submit_and_stop_keep_typed_action_labels_and_mutual_exclusion()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = ChatUiSurface::from_render_model(&ChatSession::new().render_model());
    surface.composer.send_available = true;
    surface.composer.send_enabled = true;
    surface.composer.send.enabled = true;
    for stopping in [false, true] {
        surface.composer.stop_enabled = stopping;
        let row = super::action_row(&surface.composer, 560)?;
        assert_primary(&row, &surface, stopping)?;
    }
    Ok(())
}

fn assert_primary(
    row: &UiNode,
    surface: &ChatUiSurface,
    stopping: bool,
) -> Result<(), Box<dyn std::error::Error>> {
    let (id, hidden, expected, variant) = primary_ids(stopping);
    let label = if stopping {
        &surface.composer.stop.label
    } else {
        &surface.composer.send.label
    };
    let button = find_node(row, id).ok_or("primary action missing")?;
    assert_eq!(button.kind(), UiNodeKind::Button);
    assert_eq!(&button.props().label, label);
    assert_eq!(button.props().variant, variant);
    assert_eq!(
        button.props().common.width,
        UiDimension::px(super::ACTION_WIDTH)
    );
    assert_eq!(
        button.props().common.height,
        UiDimension::px(super::ACTION_HEIGHT)
    );
    assert!(find_node(row, hidden).is_none());
    assert!(UiHostActionPlan::collect_from_root(row).iter().any(|plan| matches!(ChatUiActionMapper::from_host_action(plan), Ok(ref action) if action == &expected)));
    Ok(())
}

fn primary_ids(stopping: bool) -> (&'static str, &'static str, ChatUiAction, UiVariant) {
    if stopping {
        (
            "chat.composer.stop",
            "chat.composer.submit",
            ChatUiAction::Stop,
            UiVariant::Outline,
        )
    } else {
        (
            "chat.composer.submit",
            "chat.composer.stop",
            ChatUiAction::Submit,
            UiVariant::Filled,
        )
    }
}
