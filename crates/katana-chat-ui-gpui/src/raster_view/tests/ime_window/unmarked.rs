use super::super::super::super::GpuiKucView;
use super::marked::{
    commit_marked_text, draw, focus_composer, replace_preedit, view_for, virtual_snapshot,
};
use gpui::{Entity, TestAppContext};
use katana_chat_ui::kuc::{ChatUiRuntimeEffect, ChatUiRuntimeInput, ChatUiRuntimeKey};
use std::{cell::RefCell, rc::Rc};

pub(super) fn run_unmarked_commits(cx: &mut TestAppContext) -> Result<(), String> {
    let effects = Rc::new(RefCell::new(Vec::new()));
    let observed = effects.clone();
    let (view, cx) = view_for("a😀b", cx, move |effect, _| {
        observed.borrow_mut().push(effect);
        None
    })?;
    focus_composer(&view, cx)?;
    select_all(&view, cx);
    draw(cx);
    assert_eq!(
        virtual_snapshot(&view, cx, 4),
        (Some("a😀b".into()), None, Some(0..4))
    );
    commit_marked_text(&view, cx, None, "日本");
    draw(cx);
    assert_eq!(
        virtual_snapshot(&view, cx, 2),
        (Some("日本".into()), None, Some(2..2))
    );
    commit_marked_text(&view, cx, None, "😀");
    draw(cx);
    assert_eq!(
        virtual_snapshot(&view, cx, 4),
        (Some("日本😀".into()), None, Some(4..4))
    );
    assert_unmarked_effects(&effects.borrow());
    Ok(())
}

fn select_all(view: &Entity<GpuiKucView>, cx: &mut gpui::VisualTestContext) {
    cx.update(|window, app| {
        view.update(app, |view, view_cx| {
            view.dispatch_input(
                ChatUiRuntimeInput::Key(ChatUiRuntimeKey::CommandA),
                window,
                view_cx,
            );
        });
    });
}

fn assert_unmarked_effects(effects: &[ChatUiRuntimeEffect]) {
    let drafts = effects
        .iter()
        .filter_map(|effect| match effect {
            ChatUiRuntimeEffect::DraftChanged(draft) => Some(draft.as_str()),
            _ => None,
        })
        .collect::<Vec<_>>();
    assert_eq!(drafts, ["日本", "日本😀"]);
    assert!(
        !effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Action(_)))
    );
}

pub(super) fn run_empty_preedit_clear(cx: &mut TestAppContext) -> Result<(), String> {
    let (view, cx) = view_for("prefix", cx, |_, _| None)?;
    focus_composer(&view, cx)?;
    replace_preedit(&view, cx, Some(6..6), "日本", Some(1..1));
    draw(cx);
    assert!(virtual_snapshot(&view, cx, 8).1.is_some());

    replace_preedit(&view, cx, Some(6..8), "", Some(0..0));
    draw(cx);
    let (text, marked, _) = virtual_snapshot(&view, cx, 6);
    assert_eq!(text.as_deref(), Some("prefix"));
    assert!(marked.is_none());
    Ok(())
}
