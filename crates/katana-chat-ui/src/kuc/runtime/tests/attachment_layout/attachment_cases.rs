use super::attachment_geometry::{
    assert_dispatch, assert_outside, assert_paint, primary, reveal_footer, source,
};
use super::{ACTION_HEIGHT, INPUT_HEIGHT};
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeViewport};

#[test]
fn attachments_keep_send_stop_and_remove_reachable_at_normal_height()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(640, 900, 1.0))
}

#[test]
fn attachments_keep_send_stop_and_remove_reachable_at_short_height()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(240, 201, 1.0))
}

#[test]
fn attachments_keep_send_stop_and_remove_reachable_at_normal_height_retina()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(640, 900, 2.0))
}

#[test]
fn attachments_keep_send_stop_and_remove_reachable_at_short_height_retina()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(240, 201, 2.0))
}

fn exercise(viewport: ChatUiRuntimeViewport) -> Result<(), Box<dyn std::error::Error>> {
    for stopping in [false, true] {
        let source = source(stopping);
        let mut runtime = ChatUiRuntime::light(&source)?;
        let first = runtime.render(&source, viewport)?;
        assert_eq!(first.composer.bounds.height, INPUT_HEIGHT);
        assert!(first.composer.bounds.y >= 0);
        assert!(
            first
                .composer
                .bounds
                .y
                .saturating_add_unsigned(INPUT_HEIGHT)
                <= viewport.height as i32
        );
        let frame = reveal_footer(&mut runtime, &source, viewport, first)?;
        let primary = primary(&frame, stopping)?;
        assert_eq!(
            primary.rect.height, ACTION_HEIGHT,
            "primary must retain its full visible target"
        );
        assert!(primary.rect.y + primary.rect.height <= viewport.height as usize);
        assert_paint(&frame, primary, runtime.canvas_background)?;
        assert_dispatch(&mut runtime, &frame, stopping)?;
        assert_outside(&mut runtime, &frame)?;
    }
    Ok(())
}
