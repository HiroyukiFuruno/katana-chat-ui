use crate::{
    ChatOutput, ChatOutputKind, ChatUiOutputSurface, CodeOutput, DiffCandidateOutput,
    FileCandidateOutput, PermissionRequestOutput, TextOutput, ToolResultOutput,
};

pub(super) const SOURCE: &str = "# heading\r\nfn main() { 日本語 😀 }\n\n";
pub(super) const BEFORE: &str = "before\r\n# original heading\n";
pub(super) const AFTER: &str = "after\n# updated heading\n";
pub(super) const DIFF: &str = "--- a/a.rs\n+++ b/a.rs\n-before\n+after\n";
pub(super) const PATH: &str = "long directory/日本語 source.rs";
pub(super) const SUMMARY: &str = "Change source 日本語";

pub(super) fn kinds() -> [ChatOutputKind; 6] {
    [
        ChatOutputKind::Text(TextOutput::new(SOURCE)),
        ChatOutputKind::Code(CodeOutput::new(Some("rust".into()), SOURCE)),
        ChatOutputKind::FileCandidate(FileCandidateOutput::new(PATH, "text/plain", SOURCE)),
        ChatOutputKind::DiffCandidate(DiffCandidateOutput::new(PATH, BEFORE, AFTER, DIFF, SUMMARY)),
        ChatOutputKind::ToolResult(ToolResultOutput::new("tool name", SUMMARY)),
        ChatOutputKind::PermissionRequest(PermissionRequestOutput::new("Run command", SUMMARY)),
    ]
}

pub(super) fn surface(kind: ChatOutputKind, status: crate::OutputStatus) -> ChatUiOutputSurface {
    let mut output = ChatOutput::new(7, 11, kind);
    output.status = status;
    ChatUiOutputSurface {
        id: output.id,
        source_message_id: output.source_message_id,
        actions: output.host_actions(),
        kind: output.kind,
        status: output.status,
    }
}
