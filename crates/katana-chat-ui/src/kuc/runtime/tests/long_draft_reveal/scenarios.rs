use super::super::super::{ChatUiRuntime, ChatUiRuntimeViewport};
use super::super::helpers::surface;
use super::interaction::{assert_frames_visible, cancel, commit, compose, focus, replace};
const PREEDIT: &str = "にほん";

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
