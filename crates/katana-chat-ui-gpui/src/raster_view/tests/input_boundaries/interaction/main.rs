use super::super::super::super::{GpuiKucView, input};
use super::actions::{assert_fresh_constructor, drag_composer, scroll_composer, submit};
use gpui::{
    ClipboardItem, EntityInputHandler, KeyDownEvent, Keystroke, Modifiers, MouseMoveEvent,
    ScrollEvent, TestAppContext, point, px, size,
};
use katana_chat_ui::{
    ChatSession, ChatUiAction, ChatUiSurface,
    kuc::{ChatUiRuntimeEffect, ChatUiRuntimeInput},
};

pub(super) fn run(cx: &mut TestAppContext) -> Result<(), String> {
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
                prefer_character_input: false,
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
        prefer_character_input: false,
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
    paste_without_text_preserves_draft(view, window, cx, &key);
}

fn paste_without_text_preserves_draft(
    view: &mut GpuiKucView,
    window: &mut gpui::Window,
    cx: &mut gpui::Context<GpuiKucView>,
    key: &impl Fn(&str) -> KeyDownEvent,
) {
    cx.write_to_clipboard(ClipboardItem {
        entries: Vec::new(),
    });
    assert!(
        cx.read_from_clipboard()
            .and_then(|item| item.text())
            .is_none()
    );
    let draft = view.draft.clone();
    input::key_down(view, &key("v"), window, cx);
    assert_eq!(view.draft, draft);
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
    input::scroll(view, &ScrollEvent::default(), window, view_cx);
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
