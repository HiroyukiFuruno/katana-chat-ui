use super::interaction::{
    run_empty_draft_adapter, run_empty_preedit_clear, run_marked_text_adapter, run_unmarked_commits,
};
use gpui::TestAppContext;

#[gpui::test]
fn marked_text_exposes_a_virtual_document_and_commits_its_base_range(cx: &mut TestAppContext) {
    assert_eq!(run_marked_text_adapter(cx), Ok(()));
}

#[gpui::test]
fn empty_draft_marks_japanese_text_in_the_virtual_document(cx: &mut TestAppContext) {
    assert_eq!(run_empty_draft_adapter(cx), Ok(()));
}

#[gpui::test]
fn empty_preedit_clears_the_marked_range_without_changing_the_draft(cx: &mut TestAppContext) {
    assert_eq!(run_empty_preedit_clear(cx), Ok(()));
}

#[gpui::test]
fn unmarked_none_commits_replace_selection_then_advance_utf16_caret(cx: &mut TestAppContext) {
    assert_eq!(run_unmarked_commits(cx), Ok(()));
}
