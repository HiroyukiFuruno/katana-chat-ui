use super::super::{
    ChatUiRuntime, ChatUiRuntimeCompositionPhase, ChatUiRuntimeEffect, ChatUiRuntimeFrame,
    ChatUiRuntimeInput, ChatUiRuntimeViewport,
};
use super::helpers::surface;
use katana_ui_core::render_model::UiRect;

const DRAFT: &str = "draft";
const PREEDIT_LINES: usize = 24;
const TEXT_PADDING: i32 = 8;

#[test]
fn cancel_reveals_original_draft_at_normal_height() -> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(640, 480, 1.0), false)
}

#[test]
fn cancel_reveals_original_draft_at_short_height() -> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(240, 201, 1.0), false)
}

#[test]
fn cancel_reveals_original_draft_at_normal_height_retina() -> Result<(), Box<dyn std::error::Error>>
{
    exercise(ChatUiRuntimeViewport::new(640, 480, 2.0), false)
}

#[test]
fn cancel_reveals_original_draft_at_short_height_retina() -> Result<(), Box<dyn std::error::Error>>
{
    exercise(ChatUiRuntimeViewport::new(240, 201, 2.0), false)
}

#[test]
fn focus_loss_reveals_original_draft_at_normal_height() -> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(640, 480, 1.0), true)
}

#[test]
fn focus_loss_reveals_original_draft_at_short_height() -> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(240, 201, 1.0), true)
}

#[test]
fn focus_loss_reveals_original_draft_at_normal_height_retina()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(640, 480, 2.0), true)
}

#[test]
fn focus_loss_reveals_original_draft_at_short_height_retina()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(240, 201, 2.0), true)
}

#[path = "preedit_cancel_reveal/permission.rs"]
mod permission;

fn cancellation_input(focus_lost: bool) -> ChatUiRuntimeInput {
    if focus_lost {
        ChatUiRuntimeInput::FocusLost
    } else {
        ChatUiRuntimeInput::ImeCancel
    }
}

fn exercise(
    viewport: ChatUiRuntimeViewport,
    focus_lost: bool,
) -> Result<(), Box<dyn std::error::Error>> {
    let source = surface(DRAFT);
    let mut runtime = ChatUiRuntime::light(&source)?;
    let focused = focus(&mut runtime, &source, viewport)?;
    let marked = compose(&mut runtime, &source, viewport, &focused)?;
    assert!(marked.composer.text_surface.viewport.scroll_y > 0);
    let outer_before = runtime.frame_scroll_y;
    let input = cancellation_input(focus_lost);
    let effects = runtime.dispatch(&marked, input)?;
    assert_eq!(runtime.composer.state().text_area.focused, !focus_lost);
    assert_eq!(runtime.composer.state().text_area.value, DRAFT);
    assert_no_changes_or_action(&effects);
    let cancelled = runtime.render(&source, viewport)?;
    assert_eq!(cancelled.composer.layout.text(), DRAFT);
    assert!(cancelled.composer.text_surface.preedit.is_none());
    if focus_lost {
        assert_eq!(runtime.frame_scroll_y, outer_before);
    }
    assert_visible(&cancelled)?;
    Ok(())
}

fn focus(
    runtime: &mut ChatUiRuntime,
    source: &crate::ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let frame = runtime.render(source, viewport)?;
    let bounds = frame.composer.bounds;
    let _ = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x: (bounds.x + TEXT_PADDING) as f32,
            y: (bounds.y + TEXT_PADDING) as f32,
            extend_selection: false,
        },
    )?;
    runtime.render(source, viewport).map_err(Into::into)
}

fn compose(
    runtime: &mut ChatUiRuntime,
    source: &crate::ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    frame: &ChatUiRuntimeFrame,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let preedit = (0..PREEDIT_LINES)
        .map(|index| format!("preedit {index} 日本語"))
        .collect::<Vec<_>>()
        .join("\n");
    let effects = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::ImeComposition {
            phase: ChatUiRuntimeCompositionPhase::Start,
            caret: preedit.len(),
            preedit: preedit.clone(),
        },
    )?;
    assert_no_changes_or_action(&effects);
    let marked = runtime.render(source, viewport)?;
    assert_eq!(
        marked
            .composer
            .text_surface
            .preedit
            .as_ref()
            .ok_or("marked text missing")?
            .text,
        preedit
    );
    Ok(marked)
}

fn assert_no_changes_or_action(effects: &[ChatUiRuntimeEffect]) {
    assert!(!effects.iter().any(|effect| matches!(
        effect,
        ChatUiRuntimeEffect::Action(_) | ChatUiRuntimeEffect::DraftChanged(_)
    )));
}

fn assert_visible(frame: &ChatUiRuntimeFrame) -> Result<(), Box<dyn std::error::Error>> {
    let caret = frame.composer.text_surface.selection.caret;
    let glyph = frame
        .composer
        .layout
        .graphemes
        .first()
        .ok_or("original glyph missing")?
        .bounds;
    let canvas = UiRect::new(0, 0, frame.viewport.width, frame.viewport.height);
    for (label, rect) in [("caret", caret), ("glyph", glyph)] {
        assert!(
            inside(frame.composer.bounds, rect) && inside(canvas, rect),
            "cancel {label} outside: rect={rect:?}, input={:?}, inner={}",
            frame.composer.bounds,
            frame.composer.text_surface.viewport.scroll_y
        );
        assert!(
            has_ink(frame, ink_rect(label, rect)),
            "cancel {label} must paint actual ink"
        );
    }
    Ok(())
}

fn ink_rect(label: &str, rect: UiRect) -> UiRect {
    if label == "glyph" {
        UiRect::new(
            rect.x.saturating_add(1),
            rect.y,
            rect.width.saturating_sub(1),
            rect.height,
        )
    } else {
        rect
    }
}

fn inside(outer: UiRect, inner: UiRect) -> bool {
    inner.x >= outer.x
        && inner.y >= outer.y
        && inner.x.saturating_add_unsigned(inner.width)
            <= outer.x.saturating_add_unsigned(outer.width)
        && inner.y.saturating_add_unsigned(inner.height)
            <= outer.y.saturating_add_unsigned(outer.height)
}

fn has_ink(frame: &ChatUiRuntimeFrame, rect: UiRect) -> bool {
    let physical = |value: i32| (value as f32 * frame.viewport.scale_factor).round() as usize;
    let background = pixel(
        frame,
        physical(frame.composer.bounds.x + TEXT_PADDING),
        physical(frame.composer.bounds.y + TEXT_PADDING / 2),
    );
    (physical(rect.y)..physical(rect.y.saturating_add_unsigned(rect.height))).any(|y| {
        (physical(rect.x)..physical(rect.x.saturating_add_unsigned(rect.width)))
            .any(|x| pixel(frame, x, y).is_some_and(|pixel| Some(pixel) != background))
    })
}

fn pixel(frame: &ChatUiRuntimeFrame, x: usize, y: usize) -> Option<u32> {
    frame
        .rgba
        .pixels
        .get(y * frame.rgba.width as usize + x)
        .copied()
}
