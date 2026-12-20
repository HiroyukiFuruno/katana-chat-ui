use super::{ChatUiRuntimeViewport, exercise};

#[test]
fn cancel_reveals_original_draft_at_normal_height() -> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(640, 480, 1.0), false)
}

#[test]
fn cancel_reveals_original_draft_at_short_height() -> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(240, 201, 1.0), false)
}

#[test]
fn cancel_reveals_original_draft_at_normal_height_retina() -> Result<(), Box<dyn std::error::Error>>
{
    exercise(ChatUiRuntimeViewport::new(640, 480, 2.0), false)
}

#[test]
fn cancel_reveals_original_draft_at_short_height_retina() -> Result<(), Box<dyn std::error::Error>>
{
    exercise(ChatUiRuntimeViewport::new(240, 201, 2.0), false)
}

#[test]
fn focus_loss_reveals_original_draft_at_normal_height() -> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(640, 480, 1.0), true)
}

#[test]
fn focus_loss_reveals_original_draft_at_short_height() -> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(240, 201, 1.0), true)
}

#[test]
fn focus_loss_reveals_original_draft_at_normal_height_retina()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(640, 480, 2.0), true)
}

#[test]
fn focus_loss_reveals_original_draft_at_short_height_retina()
-> Result<(), Box<dyn std::error::Error>> {
    exercise(ChatUiRuntimeViewport::new(240, 201, 2.0), true)
}
