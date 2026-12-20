#[path = "requirements/content.rs"]
mod content;
#[path = "requirements/states.rs"]
pub(super) mod states;
use crate::ChatUiSurface;
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeFrame};

pub(super) fn assert_setting_selection(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    frame: &ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    states::assert_setting_selection(runtime, surface, frame)
}
