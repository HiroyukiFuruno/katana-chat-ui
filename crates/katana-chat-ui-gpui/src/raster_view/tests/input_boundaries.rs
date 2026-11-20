use super::super::{GpuiKucView, input};
use gpui::{
    EntityInputHandler, KeyDownEvent, Keystroke, Modifiers, MouseMoveEvent, MouseUpEvent,
    ScrollDelta, ScrollWheelEvent, TestAppContext, point, px, size,
};
use katana_chat_ui::{
    ChatSession, ChatUiAction, ChatUiSurface,
    kuc::{ChatUiRuntimeEffect, ChatUiRuntimeInput},
};

#[gpui::test]
fn native_navigation_drag_and_scroll_preserve_an_edited_draft(cx: &mut TestAppContext) {
    assert_eq!(run(cx), Ok(()));
}

fn run(cx: &mut TestAppContext) -> Result<(), String> {
    let mut session = ChatSession::new();
    session.set_provider_configured("KatanAgent");
    session.draft_mut().set_text("abc😀");
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let runtime = GpuiKucView::prepare(&surface).map_err(|error| error.to_string())?;
    let replacement = surface.clone();
    let (view, cx) = cx.add_window_view(|_, view_cx| {
        GpuiKucView::from_runtime(
            runtime,
            surface,
            move |effect, _| {
                matches!(effect, ChatUiRuntimeEffect::Action(ChatUiAction::Submit))
                    .then(|| replacement.clone())
            },
            view_cx,
        )
    });
    cx.simulate_resize(size(px(640.0), px(480.0)));
    cx.update(|window, app| {
        let _ = window.draw(app);
    });
    cx.update(|window, app| {
        view.update(app, |view, view_cx| {
            exercise(view, &session, window, view_cx)?;
            Ok(())
        })
    })
}

fn navigate(
    view: &mut GpuiKucView,
    window: &mut gpui::Window,
    view_cx: &mut gpui::Context<GpuiKucView>,
) {
    for name in [
        "home",
        "end",
        "left",
        "right",
        "backspace",
        "delete",
        "escape",
        "a",
    ] {
        input::key_down(
            view,
            &KeyDownEvent {
                keystroke: Keystroke {
                    key: name.into(),
                    key_char: None,
                    modifiers: Modifiers::none(),
                },
                is_held: false,
            },
            window,
            view_cx,
        );
    }
}

fn exercise_clipboard(
    view: &mut GpuiKucView,
    window: &mut gpui::Window,
    cx: &mut gpui::Context<GpuiKucView>,
) {
    let key = |name: &str| KeyDownEvent {
        keystroke: Keystroke {
            key: name.into(),
            key_char: None,
            modifiers: Modifiers::command(),
        },
        is_held: false,
    };
    input::key_down(view, &key("a"), window, cx);
    input::key_down(view, &key("c"), window, cx);
    assert_eq!(
        cx.read_from_clipboard()
            .and_then(|item| item.text())
            .as_deref(),
        Some("abc😀")
    );
    input::key_down(view, &key("x"), window, cx);
    assert_eq!(view.draft, "");
    input::key_down(view, &key("v"), window, cx);
    assert_eq!(view.draft, "abc😀");
}

fn invalid_ime_preserves_draft(
    view: &mut GpuiKucView,
    window: &mut gpui::Window,
    view_cx: &mut gpui::Context<GpuiKucView>,
) {
    let text = view.draft.clone();
    EntityInputHandler::replace_text_in_range(view, Some(999..1000), "invalid", window, view_cx);
    assert_eq!(view.draft, text);
    EntityInputHandler::replace_and_mark_text_in_range(
        view,
        Some(999..1000),
        "invalid",
        None,
        window,
        view_cx,
    );
    assert!(view.composition.is_none());
    EntityInputHandler::unmark_text(view, window, view_cx);
    assert!(view.composition.is_none());
}

fn ignored_unpainted_input(
    view: &mut GpuiKucView,
    window: &mut gpui::Window,
    view_cx: &mut gpui::Context<GpuiKucView>,
) {
    view.frame = None;
    view.sync_input_state();
    view.dispatch_input(ChatUiRuntimeInput::Text("ignored".into()), window, view_cx);
    assert_eq!(view.draft, "external");
    view.paint_bounds = None;
    input::pointer_drag(
        view,
        &MouseMoveEvent {
            position: point(px(0.0), px(0.0)),
            pressed_button: None,
            modifiers: Modifiers::none(),
        },
        window,
        view_cx,
    );
    input::scroll(view, &ScrollWheelEvent::default(), window, view_cx);
    assert_eq!(view.draft, "external");
}

fn exercise(
    view: &mut GpuiKucView,
    session: &ChatSession,
    window: &mut gpui::Window,
    view_cx: &mut gpui::Context<GpuiKucView>,
) -> Result<(), String> {
    assert_fresh_constructor(view, view_cx)?;
    drag_composer(view, window, view_cx)?;
    scroll_composer(view, window, view_cx);
    exercise_clipboard(view, window, view_cx);
    navigate(view, window, view_cx);
    assert_eq!(view.draft, "abc");
    submit(view, window, view_cx);
    assert_eq!(view.surface.composer.text, "abc😀");
    invalid_ime_preserves_draft(view, window, view_cx);
    view.set_surface(
        ChatUiSurface::from_render_model(&session.render_model()),
        view_cx,
    );
    assert_eq!(view.surface.composer.text, "abc😀");
    view.apply_effect(
        &ChatUiRuntimeEffect::DraftChanged("external".into()),
        view_cx,
    );
    assert_eq!(view.draft, "external");
    ignored_unpainted_input(view, window, view_cx);
    Ok(())
}

fn assert_fresh_constructor(
    view: &GpuiKucView,
    view_cx: &mut gpui::Context<GpuiKucView>,
) -> Result<(), String> {
    let fresh = GpuiKucView::new(view.surface.clone(), |_, _| None, view_cx)
        .map_err(|error| error.to_string())?;
    assert!(fresh.frame.is_none());
    assert!(fresh.paint_bounds.is_none());
    Ok(())
}

fn drag_composer(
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

fn scroll_composer(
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
            &ScrollWheelEvent {
                position: point(px(20.0), px(20.0)),
                delta,
                ..Default::default()
            },
            window,
            view_cx,
        );
    }
}

fn submit(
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
        },
        window,
        view_cx,
    );
}
