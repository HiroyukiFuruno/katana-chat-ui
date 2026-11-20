use katana_chat_ui::{
    Attachment, ChatOutput, ChatOutputKind, ChatSession, ChatSessionError, ChatUiOutputSurface,
    ChatUiSurface, ChatUiTreeBuilder, CodeOutput, DiffCandidateOutput, FileCandidateOutput,
    FileResource, HostActionIntent, HostActionKind, ImageResource, OutputStatus,
    PermissionRequestOutput, TextOutput, ToolResultOutput,
};
use katana_ui_core::render_model::UiNode;

const PERMISSION_REQUEST_ID: u64 = 7;
const EXPECTED_TREE_LABELS: &[&str] = &[
    "note\ncontext",
    "file:///note.txt",
    "data:image/png;base64,AA==",
    "archive: unsupported",
    "Copy",
    "Undo change",
    "Reject",
    "Tool result",
    "tool",
    "summary",
    "Permission request",
    "permission",
    "reason",
    "Code",
    "rust",
    "fn main() {}",
    "untyped code",
];

#[test]
fn session_output_lookup_and_mutation_fail_for_unknown_ids() -> Result<(), ChatSessionError> {
    let mut session = ChatSession::new();
    assert_eq!(session.output(1), Err(ChatSessionError::OutputNotFound));
    assert_eq!(
        session.set_output_status(1, OutputStatus::Applied),
        Err(ChatSessionError::OutputNotFound)
    );
    let kind = ChatOutputKind::Text(TextOutput::new("result"));
    assert_eq!(
        session.add_output(999, kind.clone()),
        Err(ChatSessionError::MessageNotFound)
    );
    session.set_provider_configured("fixture");
    let message = session.start_assistant_stream("result")?;
    let first = session.add_output(message, kind.clone())?;
    let second = session.add_output(message, kind)?;
    session.set_output_status(second, OutputStatus::Rejected)?;
    assert_eq!(session.output(first)?.status, OutputStatus::Ready);
    assert_eq!(session.output(second)?.status, OutputStatus::Rejected);
    assert_eq!(
        session.output(second + 1),
        Err(ChatSessionError::OutputNotFound)
    );
    assert_eq!(
        session.set_output_status(second + 1, OutputStatus::Applied),
        Err(ChatSessionError::OutputNotFound)
    );
    Ok(())
}

#[test]
fn static_tree_preserves_attachment_content_and_all_output_actions()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = tree_surface()?;
    let tree = ChatUiTreeBuilder::build(&surface)?;
    let labels = labels(tree.tree().root());
    for expected in EXPECTED_TREE_LABELS {
        assert!(
            labels.iter().any(|label| label.contains(expected)),
            "missing {expected:?}"
        );
    }
    assert_eq!(tree.source(), &surface);
    Ok(())
}

fn tree_session() -> Result<ChatSession, ChatSessionError> {
    let mut session = ChatSession::new();
    session.set_provider_configured("fixture");
    let attachments = attachments();
    session.draft_mut().attachments = attachments.clone();
    session.submit_draft()?;
    session.draft_mut().attachments = attachments;
    session.start_assistant_stream_with_thinking(
        "#### Smaller heading\n\n```\nuntyped\n```",
        katana_chat_ui::ThinkingLog::running("Thinking", vec!["completed work".into()]),
    )?;
    session.finish_assistant_message()?;
    Ok(session)
}

fn tree_surface() -> Result<ChatUiSurface, ChatSessionError> {
    let mut surface = ChatUiSurface::from_render_model(&tree_session()?.render_model());
    surface.history_panel.visible = true;
    surface.vendor_bar.permission_request = Some(permission_request());
    surface.message_list.messages[0].outputs = output_surfaces();
    surface.output_handoff.outputs = output_surfaces();
    Ok(surface)
}

fn permission_request() -> katana_chat_ui::ChatUiPermissionRequestSurface {
    katana_chat_ui::ChatUiPermissionRequestSurface {
        request_id: PERMISSION_REQUEST_ID,
        tool_call_id: None,
        title: None,
        details: vec![],
        options: vec![katana_chat_ui::ChatUiPermissionOptionSurface {
            id: "allow".into(),
            label: "Allow".into(),
        }],
    }
}

fn attachments() -> Vec<Attachment> {
    vec![
        Attachment::text("note", "context"),
        Attachment::file(FileResource::new(
            "file:///note.txt",
            "text/plain",
            "file body",
            9,
        )),
        Attachment::image(ImageResource::new(
            "image/png",
            "data:image/png;base64,AA==",
            1,
        )),
        Attachment::unsupported("archive", "unsupported"),
    ]
}

fn output_surfaces() -> Vec<ChatUiOutputSurface> {
    let statuses = output_statuses();
    output_kinds()
        .into_iter()
        .enumerate()
        .map(|(index, kind)| {
            output_surface(index as u64, kind, statuses[index % statuses.len()].clone())
        })
        .collect()
}

fn output_kinds() -> Vec<ChatOutputKind> {
    vec![
        ChatOutputKind::Text(TextOutput::new("plain output")),
        ChatOutputKind::Code(CodeOutput::new(Some("rust".into()), "fn main() {}")),
        ChatOutputKind::Code(CodeOutput::new(None, "untyped code")),
        ChatOutputKind::ToolResult(ToolResultOutput::new("tool", "summary")),
        ChatOutputKind::PermissionRequest(PermissionRequestOutput::new("permission", "reason")),
        ChatOutputKind::FileCandidate(FileCandidateOutput::new("a.txt", "text/plain", "content")),
        ChatOutputKind::DiffCandidate(DiffCandidateOutput::new(
            "a.txt",
            "old",
            "new",
            "-old\n+new",
            "changed",
        )),
    ]
}

fn output_statuses() -> Vec<OutputStatus> {
    vec![
        OutputStatus::Ready,
        OutputStatus::PendingHost,
        OutputStatus::Applied,
        OutputStatus::Reverted,
        OutputStatus::Rejected,
        OutputStatus::Failed("failure".into()),
    ]
}

fn output_surface(id: u64, kind: ChatOutputKind, status: OutputStatus) -> ChatUiOutputSurface {
    ChatUiOutputSurface {
        id,
        source_message_id: 1,
        kind,
        status,
        actions: all_host_actions(id),
    }
}

fn all_host_actions(id: u64) -> Vec<HostActionIntent> {
    [
        HostActionKind::Copy,
        HostActionKind::OpenPreview,
        HostActionKind::CreateFile,
        HostActionKind::ApplyDiff,
        HostActionKind::UndoChange,
        HostActionKind::Approve,
        HostActionKind::Reject,
    ]
    .into_iter()
    .map(|kind| HostActionIntent::new(id, kind))
    .collect()
}

fn labels(node: &UiNode) -> Vec<String> {
    let mut result = vec![node.props().label.clone()];
    for child in node.children() {
        result.extend(labels(child));
    }
    result
}

#[test]
fn failed_mutating_outputs_offer_preview_without_reapplying_changes() {
    for status in [
        OutputStatus::Failed("conflict".into()),
        OutputStatus::Rejected,
        OutputStatus::Reverted,
    ] {
        for kind in [
            ChatOutputKind::FileCandidate(FileCandidateOutput::new("a", "text/plain", "b")),
            ChatOutputKind::PermissionRequest(PermissionRequestOutput::new("run", "why")),
        ] {
            let mut output = ChatOutput::new(1, 1, kind);
            output.status = status.clone();
            assert_eq!(
                output.host_actions(),
                [HostActionIntent::new(1, HostActionKind::OpenPreview)]
            );
        }
    }
}

#[test]
fn nonmutating_outputs_keep_copy_action_after_host_status_changes() {
    let kinds = [
        ChatOutputKind::Text(TextOutput::new("text")),
        ChatOutputKind::Code(CodeOutput::new(None, "code")),
        ChatOutputKind::ToolResult(ToolResultOutput::new("tool", "result")),
    ];
    for kind in kinds {
        for status in [
            OutputStatus::Ready,
            OutputStatus::Applied,
            OutputStatus::Rejected,
            OutputStatus::Reverted,
            OutputStatus::Failed("host failure".into()),
        ] {
            let mut output = ChatOutput::new(1, 1, kind.clone());
            output.status = status;
            assert_eq!(
                output.host_actions(),
                [HostActionIntent::new(1, HostActionKind::Copy)]
            );
        }
    }
}
