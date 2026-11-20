use super::super::content;
use super::super::tree::{ChatUiTreeViewport, FrameGeometry};
use super::composer;
use super::state::ChatUiRuntime;
use super::types::{
    ChatUiRuntimeError, ChatUiRuntimeFrame, ChatUiRuntimeRgba, ChatUiRuntimeViewport,
};
use crate::{ChatUiSurface, ChatUiTreeBuilder};
use katana_ui_core::raster_host::{Canvas, UiTreeHostActionHit, UiTreeNodeHit, UiTreeRenderArea};
use katana_ui_core::render_model::{UiRect, UiTree};

mod flow;
mod history;
mod input_bounds;
mod layout;
mod message_layout;
mod selection;

use input_bounds::{composer_bounds, normal_input};
use layout::{build_tree, tree_layout};

struct TreeRaster {
    composer_bounds: UiRect,
    input_hit: Option<UiTreeNodeHit>,
    tree: UiTree,
    canvas: Canvas,
    action_hits: Vec<UiTreeHostActionHit>,
    node_hits: Vec<UiTreeNodeHit>,
}

struct TreeLayout {
    flow: Option<flow::FlowLayout>,
    geometry: FrameGeometry,
    selection: selection::SelectionLayout,
    history_content_height: u32,
    history_row_heights: Vec<u16>,
    permission_content_height: u32,
    message_heights: Vec<u16>,
}

struct TreeBuildState<'a> {
    show_dropdown: bool,
    scroll_y: u32,
    message_heights: &'a [u16],
    history_row_heights: &'a [u16],
    hide_thread: bool,
}

pub(super) fn frame(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
) -> Result<ChatUiRuntimeFrame, ChatUiRuntimeError> {
    let frame = frame_once(runtime, surface, viewport)?;
    if flow::reveal_caret(runtime, &frame) {
        frame_once(runtime, surface, viewport)
    } else {
        Ok(frame)
    }
}

fn frame_once(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
) -> Result<ChatUiRuntimeFrame, ChatUiRuntimeError> {
    let mut raster = tree_raster(runtime, surface, viewport)?;
    let composer = paint_composer(runtime, surface, viewport, &mut raster)?;
    Ok(ChatUiRuntimeFrame {
        rgba: rgba(&raster.canvas),
        tree: raster.tree,
        viewport,
        composer,
        action_hits: raster.action_hits,
        node_hits: raster.node_hits,
    })
}

fn paint_composer(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    raster: &mut TreeRaster,
) -> Result<super::types::ChatUiRuntimeComposerFrame, ChatUiRuntimeError> {
    let bounds = composer_bounds(
        &mut raster.node_hits,
        raster.composer_bounds,
        &raster.canvas,
        raster.input_hit.take(),
    )?;
    composer::frame(
        runtime,
        &mut raster.canvas,
        bounds,
        viewport,
        &surface.composer.placeholder,
        surface.composer.send_available
            && surface.composer.send_enabled
            && !surface.composer.stop_enabled,
    )
}

fn tree_raster(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
) -> Result<TreeRaster, ChatUiRuntimeError> {
    let layout = tree_layout(runtime, surface, viewport)?;
    let tree = build_tree(
        runtime,
        surface,
        viewport,
        &layout,
        TreeBuildState {
            show_dropdown: true,
            scroll_y: runtime.tree_scroll_y,
            message_heights: &layout.message_heights,
            history_row_heights: &layout.history_row_heights,
            hide_thread: surface.history_panel.visible || runtime.open_dropdown.is_some(),
        },
    )?;
    let (bounds, input_hit) = if let Some(flow) = layout.flow {
        (flow.composer_bounds(), flow.input_hit)
    } else {
        normal_input(runtime, tree.tree(), viewport, layout.geometry)?
    };
    Ok(rasterize(
        runtime,
        viewport,
        tree.tree().clone(),
        bounds,
        input_hit,
    ))
}

fn rasterize(
    runtime: &ChatUiRuntime,
    viewport: ChatUiRuntimeViewport,
    tree: UiTree,
    composer_bounds: UiRect,
    input_hit: Option<UiTreeNodeHit>,
) -> TreeRaster {
    let area = render_area(runtime, viewport);
    let mut canvas = canvas(runtime, viewport);
    runtime.renderer.render(&mut canvas, tree.root(), area);
    let (action_hits, node_hits) = runtime
        .renderer
        .viewport_interaction_hit_rects(tree.root(), area);
    TreeRaster {
        composer_bounds,
        input_hit,
        tree,
        canvas,
        action_hits,
        node_hits,
    }
}

fn surface_width(width: u32) -> u16 {
    super::super::tree::body_width(width)
}

fn render_area(_runtime: &ChatUiRuntime, viewport: ChatUiRuntimeViewport) -> UiTreeRenderArea {
    UiTreeRenderArea {
        x: 0,
        y: 0,
        width: viewport.width as usize,
        height: viewport.height as usize,
        scroll_y: 0.0,
    }
}

fn canvas(runtime: &ChatUiRuntime, viewport: ChatUiRuntimeViewport) -> Canvas {
    Canvas::new_scaled(
        viewport.width as usize,
        viewport.height as usize,
        viewport.scale_factor,
        runtime.canvas_background,
    )
}

fn rgba(canvas: &Canvas) -> ChatUiRuntimeRgba {
    ChatUiRuntimeRgba {
        width: canvas.width() as u32,
        height: canvas.height() as u32,
        pixels: canvas.pixels().to_vec(),
    }
}

fn hit_bottom(y: usize, height: usize) -> u32 {
    u32::try_from(y)
        .unwrap_or(u32::MAX)
        .saturating_add(u32::try_from(height).unwrap_or(u32::MAX))
}
