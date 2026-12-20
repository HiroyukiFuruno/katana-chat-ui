use super::super::{
    ChatUiRuntime, ChatUiRuntimeClipboard, ChatUiRuntimeEffect, ChatUiRuntimeFrame,
    ChatUiRuntimeInput, ChatUiRuntimeKey, ChatUiRuntimeViewport,
};
use super::helpers::surface;
use katana_ui_core::render_model::UiRect;

const LINE_COUNT: usize = 24;
const PADDING: i32 = 8;

#[test]
fn empty_clipboard_paste_preserves_selected_draft_without_effects()
-> Result<(), Box<dyn std::error::Error>> {
    let viewport = ChatUiRuntimeViewport::new(640, 900, 1.0);
    let draft = "日本語🦀";
    let source = surface(draft);
    let mut runtime = ChatUiRuntime::light(&source)?;
    let before = select_all(&mut runtime, &source, viewport)?;
    let selection = &before.composer.text_surface;
    assert_ne!(selection.selection_start, selection.selection_end);
    let effects = runtime.dispatch(&before, ChatUiRuntimeInput::ClipboardPaste(String::new()))?;
    assert!(effects.is_empty());
    let after = runtime.render(&source, viewport)?;
    let current = &after.composer.text_surface;
    assert_eq!(after.composer.layout.text(), draft);
    assert_eq!(current.selection_start, selection.selection_start);
    assert_eq!(current.selection_end, selection.selection_end);
    Ok(())
}

#[test]
fn cut_reveals_empty_input_at_normal_height() -> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(640, 900, 1.0))
}

#[test]
fn cut_reveals_empty_input_at_short_height() -> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(240, 201, 1.0))
}

#[test]
fn cut_reveals_empty_input_at_normal_height_retina() -> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(640, 900, 2.0))
}

#[test]
fn cut_reveals_empty_input_at_short_height_retina() -> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(240, 201, 2.0))
}

fn exercise(viewport: ChatUiRuntimeViewport) -> Result<(), Box<dyn std::error::Error>> {
    let draft = (0..LINE_COUNT)
        .map(|index| format!("draft {index} 日本語🦀"))
        .collect::<Vec<_>>()
        .join("\n");
    let mut source = surface(&draft);
    let mut runtime = ChatUiRuntime::light(&source)?;
    let selected = select_all(&mut runtime, &source, viewport)?;
    assert!(selected.composer.text_surface.viewport.scroll_y > 0);
    let effects = runtime.dispatch(&selected, ChatUiRuntimeInput::ClipboardCut)?;
    assert_effects(&effects, &draft);
    source.composer.text.clear();
    let after = runtime.render(&source, viewport)?;
    assert!(after.composer.layout.text().is_empty());
    assert_eq!(after.composer.text_surface.selection_start, 0);
    assert_eq!(after.composer.text_surface.selection_end, 0);
    assert_visible(&after)?;
    Ok(())
}

fn select_all(
    runtime: &mut ChatUiRuntime,
    source: &crate::ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let frame = runtime.render(source, viewport)?;
    let input = frame.composer.bounds;
    let _ = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x: (input.x + PADDING) as f32,
            y: (input.y + PADDING) as f32,
            extend_selection: false,
        },
    )?;
    let focused = runtime.render(source, viewport)?;
    let _ = runtime.dispatch(
        &focused,
        ChatUiRuntimeInput::Key(ChatUiRuntimeKey::CommandA),
    )?;
    runtime.render(source, viewport).map_err(Into::into)
}

fn assert_effects(effects: &[ChatUiRuntimeEffect], draft: &str) {
    let copied = effects
        .iter()
        .filter_map(|effect| match effect {
            ChatUiRuntimeEffect::Clipboard(ChatUiRuntimeClipboard::Write(value)) => {
                Some(value.as_str())
            }
            _ => None,
        })
        .collect::<Vec<_>>();
    let changes = effects
        .iter()
        .filter_map(|effect| match effect {
            ChatUiRuntimeEffect::DraftChanged(value) => Some(value.as_str()),
            _ => None,
        })
        .collect::<Vec<_>>();
    assert_eq!(copied, [draft]);
    assert_eq!(changes, [""]);
    assert!(
        !effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Action(_)))
    );
}

fn assert_visible(frame: &ChatUiRuntimeFrame) -> Result<(), Box<dyn std::error::Error>> {
    let caret = frame.composer.text_surface.selection.caret;
    let input = frame.composer.bounds;
    let canvas = UiRect::new(0, 0, frame.viewport.width, frame.viewport.height);
    assert!(
        inside(input, caret) && inside(canvas, caret),
        "cut caret={caret:?} outside input={input:?}, inner={}",
        frame.composer.text_surface.viewport.scroll_y
    );
    assert!(has_ink(frame, caret), "cut caret must be painted");
    let placeholder = UiRect::new(
        caret.x.saturating_add_unsigned(caret.width + 1),
        input.y + PADDING,
        input
            .width
            .saturating_sub((PADDING * 2) as u32 + caret.width + 1),
        input.height.saturating_sub((PADDING * 2) as u32),
    );
    assert!(
        has_ink(frame, placeholder),
        "placeholder must paint beyond the caret column"
    );
    Ok(())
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
        physical(frame.composer.bounds.x + PADDING),
        physical(frame.composer.bounds.y + PADDING / 2),
    );
    (physical(rect.y)..physical(rect.y.saturating_add_unsigned(rect.height))).any(|y| {
        (physical(rect.x)..physical(rect.x.saturating_add_unsigned(rect.width)))
            .any(|x| pixel(frame, x, y).is_some_and(|value| Some(value) != background))
    })
}

fn pixel(frame: &ChatUiRuntimeFrame, x: usize, y: usize) -> Option<u32> {
    frame
        .rgba
        .pixels
        .get(y * frame.rgba.width as usize + x)
        .copied()
}
