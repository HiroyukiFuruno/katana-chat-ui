use super::helpers::responsive_surface;
use crate::kuc::ChatUiRuntime;

const ATTACHMENTS: usize = 3;
const ACTION_HEIGHT: usize = 44;
const INPUT_HEIGHT: u32 = 88;
const LARGE_SCROLL: i32 = 100_000;

#[path = "attachment_layout/attachment_cases.rs"]
mod attachment_cases;
#[path = "attachment_layout/attachment_geometry.rs"]
mod attachment_geometry;
#[path = "attachment_layout/public_control.rs"]
mod public_control;
