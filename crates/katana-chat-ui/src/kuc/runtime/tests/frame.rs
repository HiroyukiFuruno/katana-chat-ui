use super::super::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeInput, ChatUiRuntimeViewport};
use super::helpers::{VIEWPORT, dropdown_surface, find_node, long_markdown_surface, surface};
use crate::ChatUiAction;
use crate::kuc::ChatUiRuntimeFrame;
use katana_ui_core::raster_host::UiTreeHitRect;
use katana_ui_core::render_model::UiDimension;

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

#[test]
fn scroll_outside_composer_updates_tree_offset() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("hello");
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, VIEWPORT)?;
    let (x, y) = thread_rect(&frame)?.center_point();
    let effects = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::Scroll {
            x,
            y,
            delta_x: 0,
            delta_y: 40,
        },
    )?;

    assert!(
        effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Repaint))
    );
    assert_eq!(40, runtime.tree_scroll_y);
    let after_scroll = runtime.render(&surface, VIEWPORT)?;
    assert_eq!(frame.composer.bounds, after_scroll.composer.bounds);
    assert_composer_position(&runtime, &after_scroll)?;
    Ok(())
}

#[test]
fn long_markdown_scrolls_the_rendered_kuc_thread() -> Result<(), Box<dyn std::error::Error>> {
    let surface = long_markdown_surface()?;
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let before = runtime.render(&surface, VIEWPORT)?;
    let thread = find_node(before.tree.root(), "chat.thread")
        .ok_or_else(|| std::io::Error::other("missing KUC thread"))?;
    assert!(thread.props().scroll_area.content_height > thread.props().scroll_area.viewport_height);
    let (x, y) = thread_rect(&before)?.center_point();

    let _ = runtime.dispatch(
        &before,
        ChatUiRuntimeInput::Scroll {
            x,
            y,
            delta_x: 0,
            delta_y: 160,
        },
    )?;
    let after = runtime.render(&surface, VIEWPORT)?;
    let thread = find_node(after.tree.root(), "chat.thread")
        .ok_or_else(|| std::io::Error::other("missing scrolled KUC thread"))?;

    assert_eq!(160, runtime.tree_scroll_y);
    assert_eq!(160, thread.props().scroll_area.offset_y);
    assert!(thread_pixel_differences(&before, &after)? > 128);
    Ok(())
}

fn thread_pixel_differences(
    before: &super::super::ChatUiRuntimeFrame,
    after: &super::super::ChatUiRuntimeFrame,
) -> Result<usize, Box<dyn std::error::Error>> {
    let width = before.rgba.width as usize;
    let thread = thread_rect(before)?;
    let bottom = thread.y + thread.height;
    Ok((thread.y..bottom)
        .flat_map(|y| (0..width).map(move |x| (x, y)))
        .filter(|(x, y)| {
            let index = y.saturating_mul(width).saturating_add(*x);
            before.rgba.pixels.get(index) != after.rgba.pixels.get(index)
        })
        .count())
}

fn thread_rect(frame: &ChatUiRuntimeFrame) -> Result<UiTreeHitRect, Box<dyn std::error::Error>> {
    let node = find_node(frame.tree.root(), "chat.frame.thread").ok_or("thread frame missing")?;
    let common = &node.props().common;
    match (
        &common.margin.left,
        &common.margin.top,
        &common.width,
        &common.height,
    ) {
        (
            UiDimension::Px(x),
            UiDimension::Px(y),
            UiDimension::Px(width),
            UiDimension::Px(height),
        ) => Ok(UiTreeHitRect {
            x: usize::from(*x),
            y: usize::from(*y),
            width: usize::from(*width),
            height: usize::from(*height),
        }),
        _ => Err("thread frame must use pixel geometry".into()),
    }
}

fn assert_composer_position(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    let node =
        find_node(frame.tree.root(), "chat.frame.composer").ok_or("composer frame missing")?;
    let (UiDimension::Px(top), UiDimension::Px(height)) =
        (&node.props().common.margin.top, &node.props().common.height)
    else {
        return Err("composer frame must have pixel bounds".into());
    };
    assert_eq!(u32::from(*top) + u32::from(*height), VIEWPORT.height - 16);
    let raw = runtime.renderer.document_node_hit_rects(
        frame.tree.root(),
        katana_ui_core::raster_host::UiTreeRenderArea {
            x: 0,
            y: 0,
            width: VIEWPORT.width as usize,
            height: usize::MAX,
            scroll_y: 0.0,
        },
    );
    let input = raw
        .iter()
        .find(|hit| hit.node_id.as_str() == "chat.composer.input")
        .ok_or("raw input missing")?;
    assert_eq!(input.rect.x, usize::try_from(frame.composer.bounds.x)?);
    assert_eq!(input.rect.y, usize::try_from(frame.composer.bounds.y)?);
    assert_eq!(88, frame.composer.bounds.height);
    Ok(())
}
