use super::{Content, HEIGHT, PLACEHOLDER, WIDTH, bounds, canvas, frame, runtime};
use crate::kuc::runtime::types::ChatUiRuntimeViewport;
use katana_ui_core::text_surface::{
    TextSurfaceAction, TextSurfaceClipboardOperation, TextSurfaceEvent, TextSurfaceLayoutAction,
    TextSurfacePoint,
};

const CLIPPED_TOP: i32 = -8;

#[test]
fn clipped_global_layout_routes_pointer_selection_and_copy_to_the_original_text()
-> Result<(), Box<dyn std::error::Error>> {
    let viewport = ChatUiRuntimeViewport::new(WIDTH, HEIGHT, 2.0);
    let mut runtime = runtime(Content::Plain)?;
    let mut canvas = canvas(viewport);
    let record = frame(
        &mut runtime,
        &mut canvas,
        bounds(CLIPPED_TOP),
        viewport,
        PLACEHOLDER,
        true,
    )?;
    select_word(&mut runtime, &record.layout)?;
    let copied = runtime
        .composer
        .apply_action(TextSurfaceAction::ClipboardRequest(
            TextSurfaceClipboardOperation::Copy,
        ));
    assert!(copied.handled);
    assert!(copied.events.iter().any(|event| matches!(event, TextSurfaceEvent::ClipboardRequested { operation: TextSurfaceClipboardOperation::Copy, selection_start: 0, selection_end } if *selection_end == "Hello".len())));
    assert_eq!(runtime.composer.state().text_area.value, super::TEXT);
    Ok(())
}

fn select_word(
    runtime: &mut crate::kuc::runtime::state::ChatUiRuntime,
    layout: &katana_ui_core::text_surface::TextSurfaceLayout,
) -> Result<(), Box<dyn std::error::Error>> {
    let first = layout.graphemes.first().ok_or("first glyph missing")?;
    let last = layout
        .graphemes
        .iter()
        .find(|glyph| glyph.byte_end == "Hello".len())
        .ok_or("last selected glyph missing")?;
    let actions = [
        TextSurfaceLayoutAction::PointerPress {
            point: TextSurfacePoint::new(first.bounds.x, first.bounds.y),
            extend_selection: false,
        },
        TextSurfaceLayoutAction::PointerDrag {
            point: TextSurfacePoint::new(last.bounds.x + last.bounds.width as i32, last.bounds.y),
        },
    ];
    for action in actions {
        let outcome = runtime.composer.apply_layout_action(layout, action);
        assert!(outcome.handled);
    }
    Ok(())
}
