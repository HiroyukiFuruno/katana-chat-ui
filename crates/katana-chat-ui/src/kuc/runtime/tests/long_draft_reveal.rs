use super::super::{
    ChatUiRuntime, ChatUiRuntimeCompositionPhase, ChatUiRuntimeEffect, ChatUiRuntimeFrame,
    ChatUiRuntimeInput, ChatUiRuntimeKey, ChatUiRuntimeViewport,
};
use super::helpers::{find_node, surface};
use crate::ChatUiSurface;
use katana_ui_core::render_model::UiRect;

const PREEDIT: &str = "にほん";
const COMMIT: &str = "日本";

#[test]
fn long_draft_reveals_ime_at_short_height() -> Result<(), Box<dyn std::error::Error>> {
    exercise(201, 1.0)
}

#[test]
fn long_draft_reveals_ime_at_short_height_retina() -> Result<(), Box<dyn std::error::Error>> {
    exercise(201, 2.0)
}

#[test]
fn long_draft_reveals_ime_at_normal_height() -> Result<(), Box<dyn std::error::Error>> {
    exercise(480, 1.0)
}

#[test]
fn long_draft_reveals_ime_at_normal_height_retina() -> Result<(), Box<dyn std::error::Error>> {
    exercise(480, 2.0)
}

fn exercise(height: u32, scale: f32) -> Result<(), Box<dyn std::error::Error>> {
    let mut source = surface("replace this draft");
    let mut runtime = ChatUiRuntime::light(&source)?;
    let width = if height == 201 { 240 } else { 640 };
    let viewport = ChatUiRuntimeViewport::new(width, height, scale);
    let focused = focus(&mut runtime, &source, viewport)?;
    let draft = long_draft();
    let typed = replace(&mut runtime, &mut source, viewport, &focused, &draft)?;
    let composing = compose(&mut runtime, &source, viewport, &typed, PREEDIT)?;
    assert_eq!(
        format!("{draft}{PREEDIT}"),
        composing.composer.layout.text()
    );
    let committed = commit(&mut runtime, &mut source, viewport, &composing, &draft)?;
    let cancelled = cancel(&mut runtime, &source, viewport, &committed)?;
    assert_frames_visible(&focused, [&typed, &composing, &committed, &cancelled]);
    Ok(())
}

fn long_draft() -> String {
    (0..20)
        .map(|index| format!("line {index:02} 日本語"))
        .collect::<Vec<_>>()
        .join("\n")
}

fn assert_frames_visible(before: &ChatUiRuntimeFrame, samples: [&ChatUiRuntimeFrame; 4]) {
    let frames = ["typed", "preedit", "commit", "cancel"]
        .into_iter()
        .zip(samples);
    let failures = frames
        .flat_map(|(phase, frame)| visibility_failures(frame, phase))
        .collect::<Vec<_>>();
    assert!(
        failures.is_empty(),
        "viewport={:?}, before={:?}, failures={failures:#?}",
        before.viewport,
        geometry(before)
    );
    for frame in samples {
        assert!(
            frame.composer.text_surface.viewport.scroll_y
                > before.composer.text_surface.viewport.scroll_y,
            "long draft must scroll inside the fixed input: {}",
            geometry(frame)
        );
    }
}

fn focus(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let frame = runtime.render(source, viewport)?;
    let bounds = frame.composer.bounds;
    let _ = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x: bounds.x as f32 + 8.0,
            y: bounds.y as f32 + 8.0,
            extend_selection: false,
        },
    )?;
    Ok(runtime.render(source, viewport)?)
}

fn replace(
    runtime: &mut ChatUiRuntime,
    source: &mut ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    frame: &ChatUiRuntimeFrame,
    draft: &str,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let effects = runtime.dispatch(frame, ChatUiRuntimeInput::Key(ChatUiRuntimeKey::CommandA))?;
    assert_changes(&effects, None);
    let selected = runtime.render(source, viewport)?;
    assert_eq!(
        (0, "replace this draft".len()),
        (
            selected.composer.text_surface.selection_start,
            selected.composer.text_surface.selection_end
        )
    );
    let effects = runtime.dispatch(&selected, ChatUiRuntimeInput::Text(draft.to_owned()))?;
    assert_changes(&effects, Some(draft));
    apply_draft(source, &effects);
    let typed = runtime.render(source, viewport)?;
    assert_eq!(draft, typed.composer.layout.text());
    Ok(typed)
}

fn compose(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    frame: &ChatUiRuntimeFrame,
    text: &str,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let effects = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::ImeComposition {
            phase: ChatUiRuntimeCompositionPhase::Start,
            preedit: text.to_owned(),
            caret: text.len(),
        },
    )?;
    assert_changes(&effects, None);
    let composed = runtime.render(source, viewport)?;
    assert_eq!(
        text,
        composed
            .composer
            .text_surface
            .preedit
            .as_ref()
            .ok_or("IME is not marked")?
            .text
    );
    Ok(composed)
}

fn commit(
    runtime: &mut ChatUiRuntime,
    source: &mut ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    frame: &ChatUiRuntimeFrame,
    draft: &str,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let expected = format!("{draft}{COMMIT}");
    let effects = runtime.dispatch(frame, ChatUiRuntimeInput::ImeCommit(COMMIT.to_owned()))?;
    assert_changes(&effects, Some(&expected));
    apply_draft(source, &effects);
    let committed = runtime.render(source, viewport)?;
    assert_eq!(expected, committed.composer.layout.text());
    assert!(committed.composer.text_surface.preedit.is_none());
    Ok(committed)
}

fn cancel(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    committed: &ChatUiRuntimeFrame,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let marked = compose(runtime, source, viewport, committed, "取消")?;
    let effects = runtime.dispatch(&marked, ChatUiRuntimeInput::ImeCancel)?;
    assert_changes(&effects, None);
    let cancelled = runtime.render(source, viewport)?;
    assert_eq!(
        committed.composer.layout.text(),
        cancelled.composer.layout.text()
    );
    assert!(
        cancelled.composer.text_surface.preedit.is_none(),
        "cancel must clear marked state"
    );
    Ok(cancelled)
}

fn assert_changes(effects: &[ChatUiRuntimeEffect], expected: Option<&str>) {
    let changes = effects
        .iter()
        .filter_map(|effect| match effect {
            ChatUiRuntimeEffect::DraftChanged(text) => Some(text.as_str()),
            _ => None,
        })
        .collect::<Vec<_>>();
    assert_eq!(expected.into_iter().collect::<Vec<_>>(), changes);
    assert!(
        !effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Action(_))),
        "typing/IME must not submit"
    );
}

fn apply_draft(source: &mut ChatUiSurface, effects: &[ChatUiRuntimeEffect]) {
    for effect in effects {
        if let ChatUiRuntimeEffect::DraftChanged(value) = effect {
            source.composer.text.clone_from(value);
        }
    }
}

fn geometry(frame: &ChatUiRuntimeFrame) -> String {
    let outer =
        find_node(frame.tree.root(), "chat.frame.scroll").map(|node| &node.props().scroll_area);
    format!(
        "input={:?}, inner_scroll={}, outer={outer:?}",
        frame.composer.bounds, frame.composer.text_surface.viewport.scroll_y
    )
}

fn visibility_failures(frame: &ChatUiRuntimeFrame, phase: &str) -> Vec<String> {
    let caret = frame
        .composer
        .text_surface
        .preedit
        .as_ref()
        .map_or(frame.composer.text_surface.selection.caret, |preedit| {
            preedit.caret
        });
    let glyph = frame
        .composer
        .layout
        .graphemes
        .last()
        .map_or(caret, |glyph| glyph.bounds);
    [("caret", caret), ("last glyph", glyph)]
        .into_iter()
        .filter_map(|(label, rect)| rect_failure(frame, phase, label, rect))
        .collect()
}

fn rect_failure(
    frame: &ChatUiRuntimeFrame,
    phase: &str,
    label: &str,
    rect: UiRect,
) -> Option<String> {
    let canvas = UiRect::new(0, 0, frame.viewport.width, frame.viewport.height);
    if !inside(frame.composer.bounds, rect) || !inside(canvas, rect) {
        Some(format!(
            "{phase} {label} outside input/canvas: {rect:?}, {}",
            geometry(frame)
        ))
    } else if !has_ink(frame, rect, label == "last glyph") {
        Some(format!(
            "{phase} {label} is unpainted: {rect:?}, {}",
            geometry(frame)
        ))
    } else {
        None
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

fn has_ink(frame: &ChatUiRuntimeFrame, rect: UiRect, glyph: bool) -> bool {
    let scale = frame.viewport.scale_factor;
    let physical = |value: i32| (value as f32 * scale).round() as usize;
    let Some(background) = pixel(
        frame,
        physical(frame.composer.bounds.x + 8),
        physical(frame.composer.bounds.y + 4),
    ) else {
        return false;
    };
    let height = if glyph {
        rect.height.saturating_sub(2)
    } else {
        rect.height
    };
    (physical(rect.y)..physical(rect.y.saturating_add_unsigned(height))).any(|y| {
        (physical(rect.x)..physical(rect.x.saturating_add_unsigned(rect.width)))
            .any(|x| pixel(frame, x, y).is_some_and(|color| color != background))
    })
}

fn pixel(frame: &ChatUiRuntimeFrame, x: usize, y: usize) -> Option<u32> {
    frame
        .rgba
        .pixels
        .get(y * frame.rgba.width as usize + x)
        .copied()
}
