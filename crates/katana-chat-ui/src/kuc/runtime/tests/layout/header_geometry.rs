use super::super::super::{ChatUiRuntime, ChatUiRuntimeViewport};
use super::super::helpers::{find_node, hit, surface};
use crate::kuc::ChatUiRuntimeFrame;
use katana_ui_core::render_model::UiDimension;

#[test]
fn header_actions_and_shared_lane_use_the_new_geometry() -> Result<(), Box<dyn std::error::Error>> {
    let surface = surface("draft");
    for width in [320, 375, 560, 640, 1280] {
        for scale in [1.0, 2.0] {
            let mut runtime = ChatUiRuntime::light(&surface)?;
            let frame = runtime.render(&surface, ChatUiRuntimeViewport::new(width, 900, scale))?;
            let body_width = width.saturating_sub(32).min(560);
            let left = (width - body_width) / 2;
            assert_eq!(frame.composer.bounds.x, i32::try_from(left)?);
            assert_eq!(frame.composer.bounds.width, body_width);
            for id in ["chat.chrome.new-chat", "chat.chrome.history"] {
                let rect = hit(&frame.node_hits, id)
                    .ok_or("header action missing")?
                    .rect;
                assert_eq!((rect.width, rect.height), (44, 44));
                assert!(
                    rect.x >= left as usize && rect.x + rect.width <= (left + body_width) as usize
                );
                assert!(rect.y >= 16);
            }
            assert_input_bounds_match(&runtime, &frame)?;
        }
    }
    Ok(())
}

#[test]
fn long_title_is_measured_before_thread_and_composer_geometry()
-> Result<(), Box<dyn std::error::Error>> {
    let short = surface("draft");
    let mut long = short.clone();
    long.chrome.title = "日本語とLatinの長い会話タイトルを公開rendererで折り返す ".repeat(12);
    for scale in [1.0, 2.0] {
        let viewport = ChatUiRuntimeViewport::new(320, 1400, scale);
        let short_frame = ChatUiRuntime::light(&short)?.render(&short, viewport)?;
        let long_frame = ChatUiRuntime::light(&long)?.render(&long, viewport)?;
        let short_top = frame_top(&short_frame, "chat.frame.thread")?;
        let long_top = frame_top(&long_frame, "chat.frame.thread")?;
        let title = hit(&long_frame.node_hits, "chat.chrome.title").ok_or("title missing")?;
        assert!(long_top > short_top);
        assert!(title.rect.height > 20);
        assert!(title.rect.y + title.rect.height + 16 <= long_top);
        assert_input_bounds_match(&ChatUiRuntime::light(&long)?, &long_frame)?;
        assert_eq!(short_frame.composer.bounds.y, long_frame.composer.bounds.y);
    }
    Ok(())
}

pub(super) fn assert_input_bounds_match(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    let input = hit(&frame.node_hits, "chat.composer.input").ok_or("input hit missing")?;
    let raw = document_input(runtime, frame)?;
    assert_eq!((raw.x, raw.y), (input.rect.x, input.rect.y));
    assert_eq!(input.rect.x, usize::try_from(frame.composer.bounds.x)?);
    assert_eq!(input.rect.y, usize::try_from(frame.composer.bounds.y)?);
    assert_eq!(input.rect.width, frame.composer.bounds.width as usize);
    assert_eq!(input.rect.height, frame.composer.bounds.height as usize);
    let usage = hit(&frame.node_hits, "chat.composer.usage").ok_or("usage missing")?;
    assert!(frame_top(frame, "chat.frame.composer")? <= usage.rect.y);
    assert!(usage.rect.y + usage.rect.height <= input.rect.y);
    assert_eq!(88, input.rect.height);
    Ok(())
}

pub(super) fn frame_top(
    frame: &ChatUiRuntimeFrame,
    id: &str,
) -> Result<usize, Box<dyn std::error::Error>> {
    let node = find_node(frame.tree.root(), id).ok_or("frame missing")?;
    dimension(&node.props().common.margin.top)
}

fn dimension(value: &UiDimension) -> Result<usize, Box<dyn std::error::Error>> {
    match value {
        UiDimension::Px(value) => Ok(usize::from(*value)),
        _ => Err("expected pixel geometry".into()),
    }
}

pub(super) fn assert_fixed_bottom(
    frame: &ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    let node =
        find_node(frame.tree.root(), "chat.frame.composer").ok_or("composer frame missing")?;
    let common = &node.props().common;
    assert_eq!(
        dimension(&common.margin.top)? + dimension(&common.height)?,
        frame.viewport.height as usize - 16
    );
    Ok(())
}

fn document_input(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
) -> Result<katana_ui_core::raster_host::UiTreeHitRect, Box<dyn std::error::Error>> {
    let hits = runtime.renderer.document_node_hit_rects(
        frame.tree.root(),
        katana_ui_core::raster_host::UiTreeRenderArea {
            x: 0,
            y: 0,
            width: frame.viewport.width as usize,
            height: usize::MAX,
            scroll_y: 0.0,
        },
    );
    Ok(hit(&hits, "chat.composer.input")
        .ok_or("raw document input missing")?
        .rect)
}
