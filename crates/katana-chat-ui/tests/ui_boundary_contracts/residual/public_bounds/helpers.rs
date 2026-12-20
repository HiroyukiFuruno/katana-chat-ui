use super::{TestResult, h};
use katana_chat_ui::kuc::ChatUiRuntimeFrame;
use katana_ui_core::raster_host::{UiTreeCanvasRenderer, UiTreeRenderArea};
use katana_ui_core::render_model::UiNode;
use katana_ui_core::theme::ThemeSnapshot;

pub(super) fn valid_input(frame: &ChatUiRuntimeFrame, draft: &str) {
    let bounds = frame.composer.bounds;
    assert_eq!(bounds.height, 88);
    assert!(bounds.x >= 0 && bounds.y >= 0);
    assert!(bounds.y.saturating_add_unsigned(bounds.height) <= frame.viewport.height as i32);
    assert_eq!(frame.composer.layout.text(), draft);
    h::clipped(frame);
}

pub(super) fn has_text(node: &UiNode, text: &str) -> bool {
    node.props().label == text
        || node.props().text.spans.iter().any(|span| span.text == text)
        || node.children().iter().any(|child| has_text(child, text))
}

pub(super) fn document_height(node: &UiNode) -> TestResult<usize> {
    let hits = UiTreeCanvasRenderer::new(ThemeSnapshot::light()).document_node_hit_rects(
        node,
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width: 560,
            height: usize::MAX,
            scroll_y: 0.0,
        },
    );
    hits.iter()
        .map(|hit| hit.rect.y.saturating_add(hit.rect.height))
        .max()
        .ok_or_else(|| "document row has no public hit".into())
}

pub(super) fn bounded_height(node: &UiNode) -> TestResult {
    let height = document_height(node)?;
    eprintln!("bounded public row {} height={height}", node.id().as_str());
    assert!(height >= 60_000, "3000 blank lines were lost: {height}");
    assert!(
        u16::try_from(height).is_ok(),
        "positive row overflowed: {height}"
    );
    Ok(())
}

pub(super) fn newlines(count: usize) -> String {
    format!("{}x", "\n".repeat(count))
}
