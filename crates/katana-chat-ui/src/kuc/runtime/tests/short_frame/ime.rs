use super::super::helpers::surface;
use super::{HEIGHT, LARGE_SCROLL, WIDTH};
use crate::kuc::{
    ChatUiRuntime, ChatUiRuntimeCompositionPhase, ChatUiRuntimeEffect, ChatUiRuntimeFrame,
    ChatUiRuntimeInput, ChatUiRuntimeViewport,
};

#[test]
fn ime_reveals_the_input_and_caret_after_the_frame_scrolls_to_the_header()
-> Result<(), Box<dyn std::error::Error>> {
    for height in [32, HEIGHT] {
        let surface = surface("draft");
        let mut runtime = ChatUiRuntime::light(&surface)?;
        let viewport = ChatUiRuntimeViewport::new(WIDTH, height, 1.0);
        let frame = focused_frame(&mut runtime, &surface, viewport)?;
        let _ = runtime.dispatch(
            &frame,
            ChatUiRuntimeInput::Scroll {
                x: 0.0,
                y: 0.0,
                delta_x: 0,
                delta_y: -LARGE_SCROLL,
            },
        )?;
        let top = runtime.render(&surface, viewport)?;
        let effects = runtime.dispatch(
            &top,
            ChatUiRuntimeInput::ImeComposition {
                phase: ChatUiRuntimeCompositionPhase::Start,
                preedit: "にほん".into(),
                caret: "にほん".len(),
            },
        )?;
        assert_no_action(&effects);
        assert_ime(&runtime.render(&surface, viewport)?)?;
    }
    Ok(())
}

fn assert_no_action(effects: &[ChatUiRuntimeEffect]) {
    assert!(
        !effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Action(_)))
    );
}

fn focused_frame(
    runtime: &mut ChatUiRuntime,
    surface: &crate::ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let frame = runtime.render(surface, viewport)?;
    let bounds = frame.composer.bounds;
    let _ = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x: bounds.x as f32 + 4.0,
            y: bounds.y as f32 + 4.0,
            extend_selection: false,
        },
    )?;
    runtime.render(surface, viewport).map_err(Into::into)
}

fn assert_ime(frame: &ChatUiRuntimeFrame) -> Result<(), Box<dyn std::error::Error>> {
    let preedit = frame
        .composer
        .text_surface
        .preedit
        .as_ref()
        .ok_or("IME must remain marked")?;
    assert!(preedit.caret.y >= 0);
    assert!(
        preedit
            .caret
            .y
            .saturating_add_unsigned(preedit.caret.height)
            <= frame.viewport.height as i32
    );
    assert!(frame.composer.bounds.height > 0);
    Ok(())
}
