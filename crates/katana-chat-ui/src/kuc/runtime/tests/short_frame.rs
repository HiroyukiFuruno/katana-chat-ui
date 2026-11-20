use super::super::{
    ChatUiRuntime, ChatUiRuntimeCompositionPhase, ChatUiRuntimeEffect, ChatUiRuntimeInput,
    ChatUiRuntimeViewport,
};
use super::helpers::{find_node, hit, long_markdown_surface, surface};
use katana_ui_core::render_model::UiNodeKind;

const WIDTH: u32 = 120;
const HEIGHT: u32 = 300;
const INPUT_HEIGHT: u32 = 88;
const LARGE_SCROLL: i32 = 100_000;

#[test]
fn short_frame_keeps_input_visible_and_scrolls_back_to_the_header()
-> Result<(), Box<dyn std::error::Error>> {
    for scale in [1.0, 2.0] {
        let surface = long_markdown_surface()?;
        let mut runtime = ChatUiRuntime::light(&surface)?;
        let viewport = ChatUiRuntimeViewport::new(WIDTH, HEIGHT, scale);
        let frame = runtime.render(&surface, viewport)?;
        assert_input(&frame)?;
        let thread = find_node(frame.tree.root(), "chat.thread").ok_or("missing conversation")?;
        assert_eq!(thread.kind(), UiNodeKind::Column);
        assert!(find_node(frame.tree.root(), "chat.frame.scroll").is_some());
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
        assert!(
            top.action_hits
                .iter()
                .any(|hit| hit.action.target.as_str() == "chat.chrome.new-chat")
        );
        assert_eq!(runtime.frame_scroll_y, Some(0));
    }
    Ok(())
}

fn assert_input(
    frame: &super::super::ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    let bounds = frame.composer.bounds;
    assert_eq!(bounds.height, INPUT_HEIGHT);
    assert!(bounds.y >= 0);
    assert!(bounds.y.saturating_add_unsigned(bounds.height) <= frame.viewport.height as i32);
    let node = hit(&frame.node_hits, "chat.composer.input").ok_or("visible input hit missing")?;
    assert_eq!(node.rect.x as i32, bounds.x);
    assert_eq!(node.rect.y as i32, bounds.y);
    assert_eq!(node.rect.width as u32, bounds.width);
    assert_eq!(node.rect.height as u32, bounds.height);
    Ok(())
}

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
) -> Result<super::super::ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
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

fn assert_ime(frame: &super::super::ChatUiRuntimeFrame) -> Result<(), Box<dyn std::error::Error>> {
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
