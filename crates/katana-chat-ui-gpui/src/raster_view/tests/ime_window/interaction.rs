#[path = "marked.rs"]
pub(super) mod marked;
#[path = "unmarked.rs"]
pub(super) mod unmarked;
use gpui::TestAppContext;

pub(super) fn run_marked_text_adapter(cx: &mut TestAppContext) -> Result<(), String> {
    marked::run_marked_text_adapter(cx)
}

pub(super) fn run_empty_draft_adapter(cx: &mut TestAppContext) -> Result<(), String> {
    marked::run_empty_draft_adapter(cx)
}

pub(super) fn run_unmarked_commits(cx: &mut TestAppContext) -> Result<(), String> {
    unmarked::run_unmarked_commits(cx)
}

pub(super) fn run_empty_preedit_clear(cx: &mut TestAppContext) -> Result<(), String> {
    unmarked::run_empty_preedit_clear(cx)
}
