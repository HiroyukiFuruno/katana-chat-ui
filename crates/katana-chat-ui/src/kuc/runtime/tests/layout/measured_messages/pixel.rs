use crate::kuc::runtime::tests::helpers::find_node;
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeFrame};
use katana_ui_core::raster_host::{UiTreeHitRect, UiTreeRenderArea};
use katana_ui_core::render_model::UiDimension;
use std::collections::HashMap;

pub(super) fn assert_history_row_visible(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    index: usize,
) -> Result<(), Box<dyn std::error::Error>> {
    let node_id = format!("chat.history.session.{index}");
    let history_row = frame
        .action_hits
        .iter()
        .find(|hit| hit.action.target.as_str() == node_id)
        .ok_or("Storybook history row is outside the visible KUC action hit tree")?;
    let viewport = history_scroll_rect(frame)?;
    assert_action_hit_within(history_row.rect, viewport);
    assert!(history_row.rect.y >= 40);
    assert!(
        history_row.rect.y + history_row.rect.height <= frame.composer.bounds.y as usize,
        "history row {index} ends at {}, composer starts at {}, history viewport {:?}",
        history_row.rect.y + history_row.rect.height,
        frame.composer.bounds.y,
        history_scroll_rect(frame)?
    );
    let has_ink = has_non_background_ink(runtime, frame, history_row.rect);
    assert!(has_ink, "visible history row has no rendered pixels");
    Ok(())
}

fn assert_action_hit_within(action: UiTreeHitRect, viewport: katana_ui_core::render_model::UiRect) {
    let viewport_x = usize::try_from(viewport.x).unwrap_or(0);
    let viewport_y = usize::try_from(viewport.y).unwrap_or(0);
    assert!(action.x >= viewport_x);
    assert!(action.y >= viewport_y);
    assert!(
        action.x.saturating_add(action.width) <= viewport_x.saturating_add(viewport.width as usize)
    );
    assert!(
        action.y.saturating_add(action.height)
            <= viewport_y.saturating_add(viewport.height as usize)
    );
}

pub(super) fn has_non_background_ink(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    rect: UiTreeHitRect,
) -> bool {
    let left = rect.x.saturating_add(4);
    let right = rect
        .x
        .saturating_add(rect.width)
        .min(frame.rgba.width as usize)
        .saturating_sub(4);
    let top = rect.y.saturating_add(2);
    let bottom = rect
        .y
        .saturating_add(rect.height)
        .min(frame.rgba.height as usize)
        .saturating_sub(2);
    let mut colors = HashMap::new();
    for y in top..bottom {
        for x in left..right {
            *colors.entry(pixel(frame, x, y)).or_insert(0_usize) += 1;
        }
    }
    let Some(background) = colors
        .iter()
        .max_by_key(|(_, count)| *count)
        .map(|(color, _)| color)
    else {
        return false;
    };
    colors
        .keys()
        .any(|color| color != background && *color != runtime.canvas_background)
}

pub(super) fn assert_history_viewport_pixels_match(
    first: &ChatUiRuntimeFrame,
    second: &ChatUiRuntimeFrame,
    viewport: katana_ui_core::render_model::UiRect,
) {
    for y in viewport.y..viewport.y.saturating_add_unsigned(viewport.height) {
        for x in viewport.x..viewport.x.saturating_add_unsigned(viewport.width) {
            assert_eq!(
                pixel(first, x as usize, y as usize),
                pixel(second, x as usize, y as usize),
                "history viewport pixel differs at ({x}, {y})"
            );
        }
    }
}

pub(super) fn history_scroll_rect(
    frame: &ChatUiRuntimeFrame,
) -> Result<katana_ui_core::render_model::UiRect, Box<dyn std::error::Error>> {
    let scroll = find_node(frame.tree.root(), "chat.history.scroll")
        .ok_or("missing KUC history scroll area")?;
    let margin = &scroll.props().common.margin;
    Ok(katana_ui_core::render_model::UiRect::new(
        i32::try_from(px(&margin.left)?)?,
        i32::try_from(px(&margin.top)?)?,
        scroll.props().scroll_area.viewport_width,
        scroll.props().scroll_area.viewport_height,
    ))
}

pub(super) fn rect_center(rect: katana_ui_core::render_model::UiRect) -> (i32, i32) {
    (
        rect.x + i32::try_from(rect.width / 2).unwrap_or(i32::MAX),
        rect.y + i32::try_from(rect.height / 2).unwrap_or(i32::MAX),
    )
}

pub(super) fn px(dimension: &UiDimension) -> Result<usize, Box<dyn std::error::Error>> {
    match dimension {
        UiDimension::Px(value) => Ok(usize::from(*value)),
        _ => Err("expected fixed row geometry".into()),
    }
}

pub(super) fn document_hits(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
) -> Vec<katana_ui_core::raster_host::UiTreeNodeHit> {
    runtime.renderer.document_node_hit_rects(
        frame.tree.root(),
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width: frame.rgba.width as usize,
            height: usize::MAX,
            scroll_y: 0.0,
        },
    )
}

pub(super) fn pixel(frame: &ChatUiRuntimeFrame, x: usize, y: usize) -> u32 {
    frame.rgba.pixels[y * frame.rgba.width as usize + x]
}
