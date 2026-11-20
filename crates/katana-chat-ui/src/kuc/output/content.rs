use super::parts::{heading, metadata, source};
use crate::{ChatOutputKind, CodeOutput, DiffCandidateOutput, FileCandidateOutput};
use katana_ui_core::render_model::UiNode;

pub(super) fn nodes(kind: &ChatOutputKind, id: &str) -> Vec<UiNode> {
    match kind {
        ChatOutputKind::Text(value) => vec![
            heading("Text", id, "heading"),
            metadata(&value.text, id, "body"),
        ],
        ChatOutputKind::Code(value) => code_nodes(value, id),
        ChatOutputKind::FileCandidate(value) => file_nodes(value, id),
        ChatOutputKind::DiffCandidate(value) => diff_nodes(value, id),
        ChatOutputKind::ToolResult(value) => vec![
            heading("Tool result", id, "heading"),
            metadata(&value.tool_name, id, "tool"),
            metadata(&value.summary, id, "body"),
        ],
        ChatOutputKind::PermissionRequest(value) => vec![
            heading("Permission request", id, "heading"),
            metadata(&value.action_label, id, "action-label"),
            metadata(&value.reason, id, "body"),
        ],
    }
}

fn file_nodes(value: &FileCandidateOutput, id: &str) -> Vec<UiNode> {
    vec![
        heading("File candidate", id, "heading"),
        metadata(&value.path, id, "path"),
        metadata(&value.mime_type, id, "mime-type"),
        source(&value.content, id, "body", None),
    ]
}

fn diff_nodes(value: &DiffCandidateOutput, id: &str) -> Vec<UiNode> {
    vec![
        heading("Diff candidate", id, "heading"),
        heading(&value.summary, id, "summary"),
        metadata(&value.target_path, id, "path"),
        source(&value.unified_diff, id, "body", Some("diff")),
        heading("Before", id, "original.heading"),
        source(&value.original_content, id, "original", None),
        heading("After", id, "updated.heading"),
        source(&value.updated_content, id, "updated", None),
    ]
}

fn code_nodes(value: &CodeOutput, id: &str) -> Vec<UiNode> {
    let mut nodes = vec![heading("Code", id, "heading")];
    if let Some(language) = &value.language {
        nodes.push(metadata(language, id, "language"));
    }
    nodes.push(source(&value.code, id, "body", value.language.as_deref()));
    nodes
}
