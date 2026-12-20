use super::super::helpers::{VIEWPORT, dropdown_surface, find_node, surface};
use crate::ChatUiAction;
use crate::kuc::ChatUiRuntimeFrame;
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeInput, ChatUiRuntimeViewport};

#[test]
fn runtime_produces_a_kuc_rgba_frame() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("hello");
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;

    assert_eq!(640, frame.rgba.width);
    assert_eq!(480, frame.rgba.height);
    assert!(!frame.rgba.pixels.is_empty());
    assert_eq!(
        "chat.composer.input",
        frame.composer.text_surface.layout_identity
    );
    Ok(())
}

#[test]
fn empty_composer_caret_uses_shared_japanese_text_line_geometry()
-> Result<(), Box<dyn std::error::Error>> {
    for scale_factor in [1.0_f32, 2.0_f32] {
        let viewport = ChatUiRuntimeViewport::new(640, 480, scale_factor);
        let empty = surface("");
        let mut empty_runtime = ChatUiRuntime::light(&empty)?;
        let empty_frame = empty_runtime.render(&empty, viewport)?;
        let empty_caret = empty_frame.composer.text_surface.selection.caret;

        assert_empty_composer_semantics(&empty_frame);
        assert!(empty_caret.x > empty_frame.composer.bounds.x);
        assert!(empty_caret.y > empty_frame.composer.bounds.y);
        assert!(empty_caret.height > 0);

        let japanese = surface("あ");
        let mut japanese_runtime = ChatUiRuntime::light(&japanese)?;
        let japanese_frame = japanese_runtime.render(&japanese, viewport)?;
        let japanese_caret = japanese_frame.composer.text_surface.selection.caret;

        assert_eq!("あ", japanese_frame.composer.layout.text());
        assert_eq!(japanese_caret.height, empty_caret.height);
        assert_eq!(japanese_caret.y, empty_caret.y);
        assert_eq!(
            japanese_frame.composer.layout.graphemes[0].bounds.x,
            empty_caret.x
        );
    }
    Ok(())
}

fn assert_empty_composer_semantics(frame: &ChatUiRuntimeFrame) {
    assert_eq!("", frame.composer.layout.text());
    assert!(frame.composer.layout.graphemes.is_empty());
    assert!(frame.composer.layout.composition_model().is_none());
    assert_eq!(0, frame.composer.text_surface.caret);
    assert_eq!(0, frame.composer.text_surface.selection_start);
    assert_eq!(0, frame.composer.text_surface.selection_end);
    assert!(frame.composer.text_surface.preedit.is_none());
    assert!(
        frame
            .composer
            .layout
            .visible_graphemes(frame.composer.bounds)
            .is_empty()
    );
}

#[test]
fn light_runtime_uses_the_kuc_light_background() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("hello");
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;

    assert_eq!(Some(&0xffffff), frame.rgba.pixels.first());
    Ok(())
}

#[test]
fn composer_uses_the_light_surface_palette() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("hello");
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let x = frame.composer.bounds.x + i32::try_from(frame.composer.bounds.width / 2)?;
    let y = frame.composer.bounds.y + i32::try_from(frame.composer.bounds.height - 8)?;
    let index = usize::try_from(y)?
        .saturating_mul(usize::try_from(frame.rgba.width)?)
        .saturating_add(usize::try_from(x)?);

    assert_eq!(Some(&0xf3f3f3), frame.rgba.pixels.get(index));
    Ok(())
}

#[test]
fn typed_action_hit_dispatches_submit() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("hello");
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let submit = frame
        .action_hits
        .iter()
        .find(|hit| hit.action.payload.contains("Submit"))
        .ok_or_else(|| std::io::Error::other("missing submit action hit"))?;
    let (x, y) = submit.center_point();
    let effects = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection: false,
        },
    )?;

    assert!(
        effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Action(ChatUiAction::Submit)))
    );
    Ok(())
}

#[test]
fn dropdown_hit_updates_kuc_tree_interaction() -> Result<(), Box<dyn std::error::Error>> {
    let surface = dropdown_surface();
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let selector = frame
        .node_hits
        .iter()
        .find(|hit| hit.node_id.as_str() == "chat.chrome.provider-selector")
        .ok_or_else(|| std::io::Error::other("missing provider selector hit"))?;
    let (x, y) = selector.rect.center_point();
    let _ = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection: false,
        },
    )?;
    let open = runtime.render(&surface, VIEWPORT)?;
    let selector = find_node(open.tree.root(), "chat.chrome.provider-selector")
        .ok_or_else(|| std::io::Error::other("missing provider selector node"))?;

    assert!(selector.props().interaction.open);
    Ok(())
}
