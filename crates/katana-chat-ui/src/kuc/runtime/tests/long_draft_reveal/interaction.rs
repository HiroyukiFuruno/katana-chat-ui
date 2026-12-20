use super::geometry::{geometry, visibility_failures};
use crate::ChatUiSurface;
use crate::kuc::{
    ChatUiRuntime, ChatUiRuntimeCompositionPhase, ChatUiRuntimeEffect, ChatUiRuntimeFrame,
    ChatUiRuntimeInput, ChatUiRuntimeKey, ChatUiRuntimeViewport,
};
const COMMIT: &str = "日本";

pub(super) fn assert_frames_visible(
    before: &ChatUiRuntimeFrame,
    samples: [&ChatUiRuntimeFrame; 4],
) {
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

pub(super) fn focus(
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

pub(super) fn replace(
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

pub(super) fn compose(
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

pub(super) fn commit(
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

pub(super) fn cancel(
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
