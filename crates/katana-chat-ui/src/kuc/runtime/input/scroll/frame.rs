use super::{
    ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, inside_composer, scroll_offset,
};
use katana_ui_core::render_model::UiNode;

pub(super) fn apply(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    x: f32,
    y: f32,
    delta_y: i32,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) -> bool {
    let Some(scroll) = find_scroll(frame.tree.root()) else {
        return false;
    };
    if inside_composer(frame, x, y) {
        return false;
    }
    if x >= 0.0 && y >= 0.0 && x < frame.viewport.width as f32 && y < frame.viewport.height as f32 {
        let props = &scroll.props().scroll_area;
        let maximum = props.content_height.saturating_sub(props.viewport_height);
        runtime.frame_scroll_y = Some(scroll_offset(props.offset_y, delta_y).min(maximum));
        effects.push(ChatUiRuntimeEffect::Repaint);
    }
    true
}

fn find_scroll(node: &UiNode) -> Option<&UiNode> {
    if node.id().as_str() == "chat.frame.scroll" {
        return Some(node);
    }
    node.children().iter().find_map(find_scroll)
}

#[cfg(test)]
mod tests {
    use super::{ChatUiRuntime, ChatUiRuntimeEffect, apply, find_scroll};
    use crate::kuc::ChatUiRuntimeViewport;

    #[test]
    fn scroll_beyond_a_short_frame_does_not_repaint_or_move_content()
    -> Result<(), Box<dyn std::error::Error>> {
        let surface =
            crate::ChatUiSurface::from_render_model(&crate::ChatSession::new().render_model());
        let mut runtime = ChatUiRuntime::light(&surface)?;
        let frame = runtime.render(&surface, ChatUiRuntimeViewport::new(120, 32, 1.0))?;
        let before = runtime.frame_scroll_y;
        let mut effects = Vec::new();
        for (x, y) in [(-1.0, 0.0), (120.0, 0.0), (0.0, -1.0), (0.0, 32.0)] {
            assert!(apply(&mut runtime, &frame, x, y, 15, &mut effects));
            assert_eq!(runtime.frame_scroll_y, before);
            assert!(effects.is_empty());
        }
        let props = &find_scroll(frame.tree.root())
            .ok_or("missing scroll")?
            .props()
            .scroll_area;
        let limit = props.content_height.saturating_sub(props.viewport_height);
        assert!(limit > 0);
        assert!(apply(
            &mut runtime,
            &frame,
            0.0,
            0.0,
            i32::MAX,
            &mut effects
        ));
        assert_eq!(runtime.frame_scroll_y, Some(limit));
        assert!(matches!(effects.as_slice(), [ChatUiRuntimeEffect::Repaint]));
        Ok(())
    }
}
