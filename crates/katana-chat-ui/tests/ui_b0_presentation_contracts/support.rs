use super::{DRAFT, INPUT_HEIGHT, INPUT_ID, PREEDIT, TestResult, assert_frame_clipped};
use katana_chat_ui::ChatUiSurface;
use katana_chat_ui::kuc::{
    ChatUiRuntime, ChatUiRuntimeCompositionPhase, ChatUiRuntimeEffect, ChatUiRuntimeFrame,
    ChatUiRuntimeInput, ChatUiRuntimeViewport,
};
use katana_ui_core::raster_host::{Canvas, UiTreeCanvasRenderer, UiTreeRenderArea};
use katana_ui_core::render_model::UiNode;
use katana_ui_core::theme::ThemeSnapshot;

const GLYPH_WIDTH: usize = 320;
const GLYPH_HEIGHT: usize = 100;

pub(super) fn find<'a>(node: &'a UiNode, id: &str) -> TestResult<&'a UiNode> {
    if node.id().as_str() == id {
        return Ok(node);
    }
    for child in node.children() {
        if let Ok(found) = find(child, id) {
            return Ok(found);
        }
    }
    Err(format!("missing node {id}").into())
}

pub(super) fn span_source(node: &UiNode) -> String {
    node.props()
        .text
        .spans
        .iter()
        .map(|span| span.text.as_str())
        .collect()
}

pub(super) fn paint(node: &UiNode, theme: ThemeSnapshot) -> Vec<u32> {
    let mut canvas = Canvas::new(GLYPH_WIDTH, GLYPH_HEIGHT, 0);
    UiTreeCanvasRenderer::new(theme).render(
        &mut canvas,
        node,
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width: GLYPH_WIDTH,
            height: GLYPH_HEIGHT,
            scroll_y: 0.0,
        },
    );
    canvas.pixels().to_vec()
}

fn focus_input(runtime: &mut ChatUiRuntime, frame: &ChatUiRuntimeFrame) -> TestResult {
    let input = frame
        .node_hits
        .iter()
        .find(|hit| hit.node_id.as_str() == INPUT_ID)
        .ok_or("visible composer input missing")?
        .rect;
    let effects = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::PointerPress {
            x: input.x as f32 + input.width as f32 / 2.0,
            y: input.y as f32 + input.height as f32 / 2.0,
            extend_selection: false,
        },
    )?;
    assert_no_external_change(&effects);
    Ok(())
}

fn begin_composition(runtime: &mut ChatUiRuntime, frame: &ChatUiRuntimeFrame) -> TestResult {
    let effects = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::ImeComposition {
            phase: ChatUiRuntimeCompositionPhase::Start,
            preedit: PREEDIT.into(),
            caret: PREEDIT.len(),
        },
    )?;
    assert_no_external_change(&effects);
    Ok(())
}

fn assert_no_external_change(effects: &[ChatUiRuntimeEffect]) {
    assert!(!effects.iter().any(|effect| matches!(
        effect,
        ChatUiRuntimeEffect::Action(_)
            | ChatUiRuntimeEffect::DraftChanged(_)
            | ChatUiRuntimeEffect::Clipboard(_)
    )));
}

pub(super) fn assert_ime_case(
    source: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
) -> TestResult {
    let original = source.clone();
    let mut runtime = ChatUiRuntime::light(source)?;
    let first = runtime.render(source, viewport)?;
    let visible = bottom_input(&mut runtime, source, &first, viewport)?;
    focus_input(&mut runtime, &visible)?;
    let focused = runtime.render(source, viewport)?;
    begin_composition(&mut runtime, &focused)?;
    let marked = runtime.render(source, viewport)?;
    assert!(marked.composer.text_surface.preedit.is_some());
    assert_no_external_change(&runtime.dispatch(&marked, ChatUiRuntimeInput::ImeCancel)?);
    let cancelled = runtime.render(source, viewport)?;
    assert_cancelled(&focused, &cancelled);
    assert_eq!(source, &original);
    Ok(())
}

fn bottom_input(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
    first: &ChatUiRuntimeFrame,
    viewport: ChatUiRuntimeViewport,
) -> TestResult<ChatUiRuntimeFrame> {
    if find(first.tree.root(), "chat.frame.scroll").is_ok() {
        assert_no_external_change(&runtime.dispatch(
            first,
            ChatUiRuntimeInput::Scroll {
                x: 0.0,
                y: 0.0,
                delta_x: 0,
                delta_y: i32::MAX,
            },
        )?);
    }
    let frame = runtime.render(source, viewport)?;
    assert_eq!(
        frame.composer.bounds.height, INPUT_HEIGHT,
        "viewport {viewport:?}"
    );
    assert!(frame.composer.bounds.y >= 0);
    assert!(
        frame
            .composer
            .bounds
            .y
            .saturating_add_unsigned(INPUT_HEIGHT)
            <= viewport.height as i32
    );
    assert_frame_clipped(&frame);
    Ok(frame)
}

fn assert_cancelled(focused: &ChatUiRuntimeFrame, cancelled: &ChatUiRuntimeFrame) {
    assert!(cancelled.composer.text_surface.preedit.is_none());
    assert_eq!(cancelled.composer.bounds.height, INPUT_HEIGHT);
    assert_eq!(cancelled.composer.layout.text(), DRAFT);
    assert_eq!(
        cancelled.composer.text_surface.selection_start,
        focused.composer.text_surface.selection_start
    );
    assert_eq!(
        cancelled.composer.text_surface.selection_end,
        focused.composer.text_surface.selection_end
    );
    assert_frame_clipped(cancelled);
}
