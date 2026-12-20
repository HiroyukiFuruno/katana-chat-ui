use super::super::state::ChatUiRuntime;
use super::super::types::{ChatUiRuntimeEffect, ChatUiRuntimeFrame, ChatUiRuntimeInput};
use super::composer;
use katana_ui_core::text_surface::TextSurfaceAction;

mod frame;
mod history;
mod offset;
mod permission;
mod selection;

pub(super) use offset::scroll_offset;

pub(super) fn dispatch(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    input: ChatUiRuntimeInput,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) -> Option<ChatUiRuntimeInput> {
    let ChatUiRuntimeInput::Scroll {
        x,
        y,
        delta_x,
        delta_y,
    } = input
    else {
        return Some(input);
    };
    apply(runtime, frame, x, y, delta_x, delta_y, effects);
    None
}

pub(super) fn apply(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    x: f32,
    y: f32,
    delta_x: i32,
    delta_y: i32,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) {
    if permission::apply(runtime, frame, x, y, delta_y, effects)
        || frame::apply(runtime, frame, x, y, delta_y, effects)
        || selection::apply(runtime, frame, x, y, delta_y, effects)
    {
        return;
    }
    if history::apply(runtime, frame, x, y, delta_y, effects) {
        return;
    }
    if inside_composer(frame, x, y) {
        composer::apply(
            runtime,
            TextSurfaceAction::ScrollBy { delta_x, delta_y },
            effects,
        );
        return;
    }
    runtime.tree_scroll_y = scroll_offset(runtime.tree_scroll_y, delta_y);
    effects.push(ChatUiRuntimeEffect::Repaint);
}

fn inside_composer(frame: &ChatUiRuntimeFrame, x: f32, y: f32) -> bool {
    let bounds = frame.composer.bounds;
    x >= bounds.x as f32
        && y >= bounds.y as f32
        && x < bounds.x.saturating_add_unsigned(bounds.width) as f32
        && y < bounds.y.saturating_add_unsigned(bounds.height) as f32
}

#[cfg(test)]
mod coverage_tests {
    #[test]
    fn permission_scroll_without_panel_geometry_has_no_effect()
    -> Result<(), Box<dyn std::error::Error>> {
        let surface =
            crate::ChatUiSurface::from_render_model(&crate::ChatSession::new().render_model());
        let mut runtime = crate::kuc::runtime::ChatUiRuntime::light(&surface)?;
        let rendered = runtime.render(
            &surface,
            crate::kuc::runtime::ChatUiRuntimeViewport::new(300, 220, 1.0),
        );
        assert!(rendered.is_ok_and(|frame| {
            runtime.permission_open = true;
            let mut effects = vec![];
            super::apply(&mut runtime, &frame, 0.0, 0.0, 0, 10, &mut effects);
            effects.is_empty() && runtime.permission_scroll_y == 0
        }));
        Ok(())
    }
}
