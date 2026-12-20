use katana_chat_ui::{
    ChatOutput, ChatOutputKind, ChatUiOutputSurface, CodeOutput, DiffCandidateOutput,
    FileCandidateOutput, HostActionIntent, HostActionKind, OutputStatus, PermissionRequestOutput,
    TextOutput, ToolResultOutput,
};
use katana_ui_core::render_model::UiNode;

pub(super) fn output_surfaces() -> Vec<ChatUiOutputSurface> {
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

pub(super) fn labels(node: &UiNode) -> Vec<String> {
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
