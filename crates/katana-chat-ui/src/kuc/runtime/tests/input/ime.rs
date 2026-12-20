use super::super::super::{
    ChatUiRuntimeCompositionPhase, ChatUiRuntimeEffect, ChatUiRuntimeFrame, ChatUiRuntimeInput,
    ChatUiRuntimeViewport,
};
use super::super::helpers::{VIEWPORT, focused_runtime, has_draft, surface};

#[test]
fn ime_composition_rasters_preedit_and_commits_draft() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("prefix");
    let mut runtime = focused_runtime(&surface)?;
    let before = runtime.render(&surface, VIEWPORT)?;
    runtime.dispatch(
        &before,
        ChatUiRuntimeInput::ImeComposition {
            phase: ChatUiRuntimeCompositionPhase::Start,
            preedit: "日本".to_string(),
            caret: "日".len(),
        },
    )?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let preedit = frame
        .composer
        .text_surface
        .preedit
        .as_ref()
        .ok_or_else(|| std::io::Error::other("missing IME preedit frame"))?;

    assert_eq!("日本", preedit.text);
    assert!(!preedit.rects.is_empty());
    let effects = runtime.dispatch(&frame, ChatUiRuntimeInput::ImeCommit("日本".to_string()))?;
    assert!(has_draft(&effects, "prefix日本"));
    Ok(())
}

#[test]
fn ime_composition_paints_the_caret_at_the_japanese_preedit_end()
-> Result<(), Box<dyn std::error::Error>> {
    for scale_factor in [1.0_f32, 2.0] {
        let viewport = ChatUiRuntimeViewport::new(640, 480, scale_factor);
        let surface = surface("prefix");
        let mut runtime = focused_runtime(&surface)?;
        let before = runtime.render(&surface, viewport)?;
        let _ = runtime.dispatch(
            &before,
            ChatUiRuntimeInput::ImeComposition {
                phase: ChatUiRuntimeCompositionPhase::Start,
                preedit: "日本".to_string(),
                caret: "日本".len(),
            },
        )?;
        let frame = runtime.render(&surface, viewport)?;
        let preedit = frame
            .composer
            .text_surface
            .preedit
            .as_ref()
            .ok_or_else(|| std::io::Error::other("missing Japanese preedit frame"))?;
        assert_preedit_caret_is_painted(&frame, preedit.caret, runtime.composer_text)?;
    }
    Ok(())
}

fn assert_preedit_caret_is_painted(
    frame: &ChatUiRuntimeFrame,
    preedit_caret: katana_ui_core::render_model::UiRect,
    caret_color: [u8; 4],
) -> Result<(), Box<dyn std::error::Error>> {
    let selection_caret = frame.composer.text_surface.selection.caret;
    assert!(
        preedit_caret.x > selection_caret.x,
        "preedit caret must advance beyond the underlying selection caret: preedit={preedit_caret:?}, selection={selection_caret:?}",
    );
    let packed_caret_color = packed_rgb(caret_color);
    let width = usize::try_from(frame.rgba.width)?;
    let scale = frame.viewport.scale_factor;
    let x = physical(usize::try_from(preedit_caret.x)?, scale);
    let y = physical(usize::try_from(preedit_caret.y)?, scale);
    let caret_width = physical(usize::try_from(preedit_caret.width.max(1))?, scale);
    let caret_height = physical(usize::try_from(preedit_caret.height.max(1))?, scale);
    for row in y..y.saturating_add(caret_height) {
        for column in x..x.saturating_add(caret_width) {
            let index = row.saturating_mul(width).saturating_add(column);
            assert_eq!(
                Some(&packed_caret_color),
                frame.rgba.pixels.get(index),
                "shared KUC caret paint did not cover preedit caret pixel ({column}, {row})",
            );
        }
    }
    Ok(())
}

fn packed_rgb(color: [u8; 4]) -> u32 {
    (u32::from(color[0]) << 16) | (u32::from(color[1]) << 8) | u32::from(color[2])
}

fn physical(logical: usize, scale: f32) -> usize {
    (logical as f32 * scale).round() as usize
}

#[test]
fn ime_cancel_removes_composition_without_empty_commit() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("prefix");
    let mut runtime = focused_runtime(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let _ = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::ImeComposition {
            phase: ChatUiRuntimeCompositionPhase::Update,
            preedit: "変換".to_string(),
            caret: "変".len(),
        },
    )?;
    let composing = runtime.render(&surface, VIEWPORT)?;
    assert!(composing.composer.text_surface.preedit.is_some());
    let effects = runtime.dispatch(&composing, ChatUiRuntimeInput::ImeCancel)?;
    let cancelled = runtime.render(&surface, VIEWPORT)?;

    assert!(
        effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Repaint))
    );
    assert!(cancelled.composer.text_surface.preedit.is_none());
    Ok(())
}

#[test]
fn ime_commit_range_replaces_the_host_selected_byte_range() -> Result<(), Box<dyn std::error::Error>>
{
    let surface = surface("hello");
    let mut runtime = focused_runtime(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let effects = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::ImeCommitRange {
            start_byte: 1,
            end_byte: 4,
            text: "i".to_string(),
        },
    )?;

    assert!(has_draft(&effects, "hio"));
    Ok(())
}
