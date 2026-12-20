#[path = "interaction/actions.rs"]
mod actions;
#[path = "interaction/main.rs"]
pub(super) mod main;
use gpui::TestAppContext;

pub(super) fn run(cx: &mut TestAppContext) -> Result<(), String> {
    main::run(cx)
}
