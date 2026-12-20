use super::super::{GpuiKucView, element::KucRasterElement};
use gpui::{Element, TestAppContext, px, size};
use katana_chat_ui::{ChatSession, ChatUiSurface};

#[gpui::test]
fn failed_prepaint_returns_no_image_and_a_valid_surface_recovers(cx: &mut TestAppContext) {
    assert_eq!(run(cx), Ok(()));
}

fn run(cx: &mut TestAppContext) -> Result<(), String> {
    let surface = surface()?;
    let runtime = GpuiKucView::prepare(&surface).map_err(|error| error.to_string())?;
    let valid = surface.clone();
    let (view, cx) =
        cx.add_window_view(|_, cx| GpuiKucView::from_runtime(runtime, surface, |_, _| None, cx));
    cx.simulate_resize(size(px(640.0), px(480.0)));
    cx.update(|window, app| {
        let _ = window.draw(app);
    });
    let invalid = duplicate_message(&valid)?;
    cx.update(|window, app| {
        let bounds = view.update(app, |view, cx| {
            let bounds = view.paint_bounds.ok_or("missing paint bounds")?;
            view.set_surface(invalid, cx);
            Ok::<_, String>(bounds)
        })?;
        let mut element = KucRasterElement::new(view.clone());
        assert!(element.source_location().is_none());
        assert!(element.id().is_none());
        let image = element.prepaint(None, None, bounds, &mut (), window, app);
        assert!(image.is_none());
        let _ = window.draw(app);
        view.update(app, |view, cx| view.set_surface(valid, cx));
        let image = element.prepaint(None, None, bounds, &mut (), window, app);
        assert!(image.is_some());
        Ok(())
    })
}

fn surface() -> Result<ChatUiSurface, String> {
    let mut session = ChatSession::new();
    session.set_provider_configured("KatanAgent");
    session.draft_mut().set_text("message");
    session.submit_draft().map_err(|error| error.to_string())?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

fn duplicate_message(surface: &ChatUiSurface) -> Result<ChatUiSurface, String> {
    let mut invalid = surface.clone();
    invalid.message_list.messages.push(
        surface
            .message_list
            .messages
            .first()
            .cloned()
            .ok_or("missing message")?,
    );
    Ok(invalid)
}
