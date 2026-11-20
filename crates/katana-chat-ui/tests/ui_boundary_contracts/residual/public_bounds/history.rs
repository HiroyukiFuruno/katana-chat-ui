use super::{NORMAL, TestResult, h, helpers};
use katana_chat_ui::kuc::{ChatUiRuntime, ChatUiRuntimeError, ChatUiRuntimeFrame};
use katana_chat_ui::{ChatUiAction, ChatUiSurface};

#[test]
fn history_row_u16_boundary_keeps_raw_selection_and_recovers_after_overflow() -> TestResult {
    let mut source = super::super::residual_fixtures::history()?;
    source.history_panel.sessions.truncate(1);
    let preview = helpers::newlines(3000);
    source.history_panel.sessions[0].preview = preview.clone();
    let mut runtime = ChatUiRuntime::light(&source)?;
    let before = runtime.render(&source, NORMAL)?;
    bounded(&mut runtime, &source, &before, &preview)?;
    source.history_panel.sessions[0].preview = helpers::newlines(3300);
    assert!(matches!(
        runtime.render(&source, NORMAL),
        Err(ChatUiRuntimeError::MissingHistoryGeometry)
    ));
    assert_eq!(
        source.history_panel.sessions[0].preview,
        helpers::newlines(3300)
    );
    source.history_panel.sessions[0].preview = preview.clone();
    let after = runtime.render(&source, NORMAL)?;
    bounded(&mut runtime, &source, &after, &preview)?;
    assert!(before.rgba == after.rgba, "history recovery changed pixels");
    Ok(())
}

fn bounded(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
    frame: &ChatUiRuntimeFrame,
    preview: &str,
) -> TestResult {
    let row = h::node(frame.tree.root(), "chat.history.session.0").ok_or("history row")?;
    let raw = h::node(row, "chat.history.session.0.preview").ok_or("history preview")?;
    assert_eq!(raw.props().label, preview);
    helpers::bounded_height(row)?;
    helpers::valid_input(frame, &source.composer.text);
    h::action(
        runtime,
        frame,
        ChatUiAction::SelectHistory {
            session_id: source.history_panel.sessions[0].session_id.clone(),
        },
    )
}
