use super::{ChatUiRuntime, responsive_surface};
use katana_ui_core::raster_host::{Canvas, UiTreeRenderArea};
use katana_ui_core::render_model::{
    UiDimension, UiNode, UiNodeKind, UiPosition, UiScrollAreaProps, UiVariant,
};

#[test]
fn standalone_public_scrolled_button_retains_44_painted_rows()
-> Result<(), Box<dyn std::error::Error>> {
    let runtime = ChatUiRuntime::light(&responsive_surface())?;
    for scale in [1.0, 2.0] {
        let tree = tree()?;
        let area = UiTreeRenderArea {
            x: 0,
            y: 0,
            width: 240,
            height: 201,
            scroll_y: 0.0,
        };
        let mut canvas = Canvas::new_scaled(240, 201, scale, runtime.canvas_background);
        runtime.renderer.render(&mut canvas, &tree, area);
        let (_, hits) = runtime.renderer.viewport_interaction_hit_rects(&tree, area);
        let hit = hits
            .iter()
            .find(|hit| hit.node_id.as_str() == "control")
            .ok_or("control hit")?;
        let rows = painted_rows(&canvas, 48, runtime.canvas_background);
        assert_eq!(hit.rect.height, 44);
        assert_eq!(rows.len(), 44);
        assert_eq!(
            rows.first(),
            Some(&hit.rect.y),
            "public paint and hit origins must match"
        );
    }
    Ok(())
}

fn tree() -> Result<UiNode, crate::ChatUiActionError> {
    let content = UiNode::new(UiNodeKind::Column, "")
        .child(UiNode::new(UiNodeKind::Column, "").height(UiDimension::px(956)))
        .child(
            UiNode::new(UiNodeKind::Stack, "")
                .width(UiDimension::px(240))
                .height(UiDimension::px(44))
                .child(
                    UiNode::new(UiNodeKind::Button, "Send")
                        .stable_node_id("control")
                        .host_action(crate::ChatUiActionMapper::host_action(
                            &crate::ChatUiAction::Submit,
                            "Send",
                        )?)
                        .width(UiDimension::px(96))
                        .height(UiDimension::px(44))
                        .variant(UiVariant::Filled)
                        .position(UiPosition::Absolute),
                ),
        )
        .child(UiNode::new(UiNodeKind::Column, "").height(UiDimension::px(16)));
    Ok(UiNode::new(UiNodeKind::ScrollArea, "")
        .scroll_area(UiScrollAreaProps {
            viewport_width: 240,
            viewport_height: 201,
            content_width: 240,
            content_height: 1016,
            offset_y: 815,
            ..UiScrollAreaProps::default()
        })
        .child(content))
}

fn painted_rows(canvas: &Canvas, x: usize, background: u32) -> Vec<usize> {
    let physical = |value: usize| (value as f32 * canvas.scale_factor()).round() as usize;
    (0..canvas.logical_height())
        .filter(|y| {
            canvas
                .pixels()
                .get(physical(*y) * canvas.width() + physical(x))
                .is_some_and(|pixel| *pixel != background)
        })
        .collect()
}
