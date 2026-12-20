use super::super::{GpuiKucView, input};
use gpui::{EntityInputHandler, TestAppContext, point, px, size};
use katana_chat_ui::{
    ChatSession, ChatUiAction, ChatUiSurface,
    kuc::{ChatUiRuntimeEffect, ChatUiRuntimeInput},
};
use std::{cell::RefCell, rc::Rc};

#[gpui::test]
fn rejected_action_and_focus_loss_preserve_a_recoverable_draft(cx: &mut TestAppContext) {
    assert_eq!(run(cx), Ok(()));
}

fn run(cx: &mut TestAppContext) -> Result<(), String> {
    let mut session = ChatSession::new();
    session.set_provider_configured("KatanAgent");
    session.draft_mut().set_text("preserve");
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    let runtime = GpuiKucView::prepare(&surface).map_err(|error| error.to_string())?;
    let effects = Rc::new(RefCell::new(Vec::new()));
    let recorded = effects.clone();
    let (view, cx) = cx.add_window_view(|_, view_cx| {
        GpuiKucView::from_runtime(
            runtime,
            surface,
            move |effect, _| {
                recorded.borrow_mut().push(effect);
                None
            },
            view_cx,
        )
    });
    cx.simulate_resize(size(px(640.0), px(480.0)));
    cx.update(|window, app| {
        let _ = window.draw(app);
    });
    cx.update(|window, app| {
        view.update(app, |view, cx| {
            exercise(view, &effects, window, cx)?;
            Ok(())
        })
    })
}

fn focus_loss_blocks_text_until_native_unmark(
    view: &mut GpuiKucView,
    window: &mut gpui::Window,
    cx: &mut gpui::Context<GpuiKucView>,
) -> Result<(), String> {
    let paint_bounds = start_preedit(view, window, cx)?;
    window.blur(cx);
    view.synchronize_focus(window, cx);
    assert!(!view.was_focused);
    view.dispatch_input(
        ChatUiRuntimeInput::Text("ignored after blur".into()),
        window,
        cx,
    );
    assert_eq!(view.draft, "preserve");
    EntityInputHandler::unmark_text(view, window, cx);
    view.redraw(paint_bounds, window)
        .map_err(|error| error.to_string())?;
    assert!(
        view.frame
            .as_ref()
            .is_some_and(|frame| frame.composer.text_surface.preedit.is_none())
    );
    assert_eq!(view.draft, "preserve");
    Ok(())
}

fn exercise(
    view: &mut GpuiKucView,
    effects: &Rc<RefCell<Vec<ChatUiRuntimeEffect>>>,
    window: &mut gpui::Window,
    cx: &mut gpui::Context<GpuiKucView>,
) -> Result<(), String> {
    reject_then_retry(view, effects, window, cx)?;
    focus_loss_blocks_text_until_native_unmark(view, window, cx)?;
    let draft = view.draft.clone();
    let previous_effects = effects.borrow().len();
    input::key_down(view, &held_enter(), window, cx);
    assert_eq!(view.draft, draft);
    assert_eq!(effects.borrow().len(), previous_effects);
    view.paint_bounds = None;
    input::pointer_press(
        view,
        &gpui::MouseDownEvent {
            position: point(px(5.0), px(5.0)),
            ..Default::default()
        },
        window,
        cx,
    );
    assert_eq!(view.draft, draft);
    assert_eq!(effects.borrow().len(), previous_effects);
    Ok(())
}

fn reject_then_retry(
    view: &mut GpuiKucView,
    effects: &Rc<RefCell<Vec<ChatUiRuntimeEffect>>>,
    window: &mut gpui::Window,
    cx: &mut gpui::Context<GpuiKucView>,
) -> Result<(), String> {
    let frame = view.frame.as_mut().ok_or("missing frame")?;
    let hit = frame
        .action_hits
        .iter_mut()
        .find(|hit| hit.action.payload.contains("Submit"))
        .ok_or("missing submit action")?;
    let coordinates = hit.center_point();
    let valid_payload = std::mem::replace(&mut hit.action.payload, "{malformed".into());
    let press = || ChatUiRuntimeInput::PointerPress {
        x: coordinates.0,
        y: coordinates.1,
        extend_selection: false,
    };
    view.dispatch_input(press(), window, cx);
    assert!(effects.borrow().is_empty());
    assert_eq!(view.draft, "preserve");
    let frame = view.frame.as_mut().ok_or("discarded frame")?;
    let hit = frame
        .action_hits
        .iter_mut()
        .find(|hit| hit.action.payload == "{malformed")
        .ok_or("discarded hit")?;
    hit.action.payload = valid_payload;
    view.dispatch_input(press(), window, cx);
    assert!(
        effects
            .borrow()
            .contains(&ChatUiRuntimeEffect::Action(ChatUiAction::Submit))
    );
    Ok(())
}

fn start_preedit(
    view: &mut GpuiKucView,
    window: &mut gpui::Window,
    cx: &mut gpui::Context<GpuiKucView>,
) -> Result<gpui::Bounds<gpui::Pixels>, String> {
    focus_composer(view, window, cx)?;
    EntityInputHandler::replace_and_mark_text_in_range(view, Some(0..0), "日本", None, window, cx);
    let paint_bounds = view.paint_bounds.ok_or("missing paint bounds")?;
    view.redraw(paint_bounds, window)
        .map_err(|error| error.to_string())?;
    assert!(
        view.frame
            .as_ref()
            .is_some_and(|frame| frame.composer.text_surface.preedit.is_some())
    );
    Ok(paint_bounds)
}

fn focus_composer(
    view: &mut GpuiKucView,
    window: &mut gpui::Window,
    cx: &mut gpui::Context<GpuiKucView>,
) -> Result<(), String> {
    let bounds = view.frame.as_ref().ok_or("missing frame")?.composer.bounds;
    view.dispatch_input(
        ChatUiRuntimeInput::PointerPress {
            x: bounds.x as f32 + 1.0,
            y: bounds.y as f32 + 1.0,
            extend_selection: false,
        },
        window,
        cx,
    );
    window.focus(&view.focus_handle, cx);
    view.synchronize_focus(window, cx);
    assert!(view.was_focused);
    Ok(())
}

fn held_enter() -> gpui::KeyDownEvent {
    gpui::KeyDownEvent {
        keystroke: gpui::Keystroke {
            key: "enter".into(),
            key_char: None,
            modifiers: gpui::Modifiers::command(),
        },
        is_held: true,
        prefer_character_input: false,
    }
}
