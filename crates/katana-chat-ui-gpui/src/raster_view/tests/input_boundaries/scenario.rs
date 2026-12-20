use super::interaction::run;
use gpui::TestAppContext;

#[gpui::test]
fn native_navigation_drag_and_scroll_preserve_an_edited_draft(cx: &mut TestAppContext) {
    assert_eq!(run(cx), Ok(()));
}
