use crate::{ChatUiAction, ChatUiActionMapper, HostActionIntent, HostActionKind, OutputStatus};
use katana_ui_core::raster_host::{Canvas, UiTreeCanvasRenderer, UiTreeRenderArea};
use katana_ui_core::render_model::{UiDimension, UiHostActionPlan, UiNode, UiNodeKind, UiVariant};
use katana_ui_core::theme::ThemeSnapshot;

const CANVAS_HEIGHT: usize = 100;
const EXTRA_WIDTH: usize = 16;

const ACTIONS: [HostActionKind; 7] = [
    HostActionKind::Copy,
    HostActionKind::OpenPreview,
    HostActionKind::CreateFile,
    HostActionKind::ApplyDiff,
    HostActionKind::UndoChange,
    HostActionKind::Approve,
    HostActionKind::Reject,
];

#[test]
fn output_actions_keep_intent_and_use_outline_targets() -> Result<(), Box<dyn std::error::Error>> {
    let surface = super::surface(OutputStatus::Ready)?;
    let output = surface
        .output_handoff
        .outputs
        .first()
        .ok_or("output missing")?;
    for kind in ACTIONS {
        let intent = HostActionIntent::new(output.id, kind);
        let button = super::super::action_node(&intent, "test.output", 0)?;
        assert_eq!(button.props().variant, UiVariant::Outline);
        let plans = UiHostActionPlan::collect_from_root(&button);
        let plan = plans.first().ok_or("output action missing")?;
        assert_eq!(
            ChatUiActionMapper::from_host_action(plan)?,
            ChatUiAction::Output {
                output_id: output.id,
                kind
            }
        );
        for width in [1, 24, 64, 128, 320] {
            assert_contained(&button, width)?;
        }
    }
    Ok(())
}

fn assert_contained(
    button: &katana_ui_core::render_model::UiNode,
    width: usize,
) -> Result<(), Box<dyn std::error::Error>> {
    let renderer = UiTreeCanvasRenderer::new(ThemeSnapshot::light());
    let area = UiTreeRenderArea {
        x: 0,
        y: 0,
        width,
        height: CANVAS_HEIGHT,
        scroll_y: 0.0,
    };
    let mut canvas = Canvas::new(width + EXTRA_WIDTH, CANVAS_HEIGHT, 0);
    let viewport = UiNode::new(UiNodeKind::ScrollArea, "")
        .width(UiDimension::px(width as u16))
        .height(UiDimension::px(CANVAS_HEIGHT as u16))
        .child(button.clone());
    renderer.render(&mut canvas, &viewport, area);
    let (hits, _) = renderer.viewport_interaction_hit_rects(&viewport, area);
    let rect = hits
        .iter()
        .find(|hit| hit.action.payload.contains("Output"))
        .ok_or("output action hit missing")?
        .rect;
    assert!(rect.x + rect.width <= width);
    assert!(rect.height <= super::super::OUTPUT_ACTION_HEIGHT as usize);
    for y in 0..CANVAS_HEIGHT {
        for x in width..canvas.width() {
            assert_eq!(canvas.pixels()[y * canvas.width() + x], 0);
        }
    }
    Ok(())
}
