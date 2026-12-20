use super::super::helpers::{VIEWPORT, find_node, long_markdown_surface, surface};
use crate::kuc::ChatUiRuntimeFrame;
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeInput};
use katana_ui_core::raster_host::UiTreeHitRect;
use katana_ui_core::render_model::UiDimension;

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
    before: &ChatUiRuntimeFrame,
    after: &ChatUiRuntimeFrame,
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
