use super::super::super::super::{GpuiKucView, input};
use gpui::{
    KeyDownEvent, Keystroke, Modifiers, MouseMoveEvent, MouseUpEvent, ScrollDelta, ScrollEvent,
    point, px,
};
use katana_chat_ui::kuc::ChatUiRuntimeInput;

pub(super) fn assert_fresh_constructor(
    view: &GpuiKucView,
    view_cx: &mut gpui::Context<GpuiKucView>,
) -> Result<(), String> {
    let fresh = GpuiKucView::new(view.surface.clone(), |_, _| None, view_cx)
        .map_err(|error| error.to_string())?;
    assert!(fresh.frame.is_none());
    assert!(fresh.paint_bounds.is_none());
    Ok(())
}

pub(super) fn drag_composer(
    view: &mut GpuiKucView,
    window: &mut gpui::Window,
    view_cx: &mut gpui::Context<GpuiKucView>,
) -> Result<(), String> {
    let bounds = view.frame.as_ref().ok_or("missing frame")?.composer.bounds;
    view.dispatch_input(
        ChatUiRuntimeInput::PointerPress {
            x: bounds.x as f32 + 1.0,
            y: bounds.y as f32 + 1.0,
            extend_selection: false,
        },
        window,
        view_cx,
    );
    input::pointer_drag(
        view,
        &MouseMoveEvent {
            position: point(px(bounds.x as f32 + 12.0), px(bounds.y as f32 + 1.0)),
            pressed_button: Some(gpui::MouseButton::Left),
            modifiers: Modifiers::none(),
        },
        window,
        view_cx,
    );
    input::pointer_release(view, &MouseUpEvent::default(), window, view_cx);
    Ok(())
}

pub(super) fn scroll_composer(
    view: &mut GpuiKucView,
    window: &mut gpui::Window,
    view_cx: &mut gpui::Context<GpuiKucView>,
) {
    for delta in [
        ScrollDelta::Pixels(point(px(1.4), px(-2.6))),
        ScrollDelta::Lines(point(1.4, -2.6)),
    ] {
        input::scroll(
            view,
            &ScrollEvent {
                position: point(px(20.0), px(20.0)),
                delta,
                ..Default::default()
            },
            window,
            view_cx,
        );
    }
}

pub(super) fn submit(
    view: &mut GpuiKucView,
    window: &mut gpui::Window,
    view_cx: &mut gpui::Context<GpuiKucView>,
) {
    input::key_down(
        view,
        &KeyDownEvent {
            keystroke: Keystroke {
                key: "enter".into(),
                key_char: None,
                modifiers: Modifiers::command(),
            },
            is_held: false,
            prefer_character_input: false,
        },
        window,
        view_cx,
    );
}
