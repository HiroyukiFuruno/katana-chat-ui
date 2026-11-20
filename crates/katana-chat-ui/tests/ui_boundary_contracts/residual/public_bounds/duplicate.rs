use super::{NORMAL, TestResult, h, helpers};
use katana_chat_ui::kuc::{ChatUiRuntime, ChatUiRuntimeError, ChatUiRuntimeFrame};
use katana_chat_ui::{ChatSession, ChatUiSurface};

const DRAFT: &str = "raw draft 日本語";
const BODIES: [&str; 2] = ["first raw body", "second raw body"];

#[test]
fn duplicate_public_message_id_returns_typed_error_and_same_runtime_recovers() -> TestResult {
    let (mut source, ids) = surface()?;
    let mut runtime = ChatUiRuntime::light(&source)?;
    let before = runtime.render(&source, NORMAL)?;
    assert_source(&source, ids);
    assert_frame(&before, ids);
    source.message_list.messages[1].id = ids[0];
    assert_source(&source, [ids[0], ids[0]]);
    assert!(matches!(runtime.render(&source, NORMAL),
        Err(ChatUiRuntimeError::MissingMessageGeometry { message_id, component })
        if message_id == ids[0].to_string() && component == "assigned row height"));
    source.message_list.messages[1].id = ids[1];
    let after = runtime.render(&source, NORMAL)?;
    assert_source(&source, ids);
    assert_frame(&after, ids);
    assert!(before.rgba == after.rgba, "restored render changed pixels");
    Ok(())
}

fn surface() -> TestResult<(ChatUiSurface, [u64; 2])> {
    let mut session = ChatSession::new();
    session.set_provider_configured("public-boundary");
    session.draft_mut().set_text(DRAFT);
    let first = session.start_assistant_stream(BODIES[0])?;
    session.finish_assistant_message()?;
    let second = session.start_assistant_stream(BODIES[1])?;
    session.finish_assistant_message()?;
    assert_ne!(first, second);
    Ok((
        ChatUiSurface::from_render_model(&session.render_model()),
        [first, second],
    ))
}

fn assert_source(source: &ChatUiSurface, ids: [u64; 2]) {
    assert_eq!(source.composer.text, DRAFT);
    assert_eq!(source.message_list.messages.len(), 2);
    for (index, message) in source.message_list.messages.iter().enumerate() {
        assert_eq!(message.id, ids[index]);
        assert_eq!(message.body, BODIES[index]);
    }
}

fn assert_frame(frame: &ChatUiRuntimeFrame, ids: [u64; 2]) {
    helpers::valid_input(frame, DRAFT);
    for id in ids {
        assert!(h::node(frame.tree.root(), &format!("chat.message.{id}.row")).is_some());
    }
    for body in BODIES {
        assert!(helpers::has_text(frame.tree.root(), body));
    }
}
