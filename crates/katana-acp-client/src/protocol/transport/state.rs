use super::types::{
    AcpPermissionContext, AcpPermissionDecision, AcpPermissionOption, AcpTransportEvent,
};
use agent_client_protocol::v1::schema::{
    PermissionOption, RequestPermissionOutcome, RequestPermissionRequest,
    RequestPermissionResponse, SelectedPermissionOutcome, ToolCallContent, ToolCallUpdateFields,
};
use std::{
    collections::BTreeMap,
    sync::{Arc, Mutex},
};
use tokio::sync::oneshot;

#[cfg(test)]
pub(super) mod boundary_tests;

#[derive(Clone, Default)]
pub(crate) struct PendingPermissions {
    state: Arc<Mutex<PendingPermissionState>>,
}

#[derive(Default)]
struct PendingPermissionState {
    cancelling: bool,
    requests: BTreeMap<u64, oneshot::Sender<AcpPermissionDecision>>,
}

pub(crate) enum PermissionRegistration {
    Registered,
    Cancelled,
}

pub(super) fn permission_event(
    request_id: u64,
    request: &RequestPermissionRequest,
) -> AcpTransportEvent {
    let options = request
        .options
        .iter()
        .map(|option| AcpPermissionOption {
            option_id: option.option_id.to_string(),
            name: option.name.clone(),
        })
        .collect();
    let fields = &request.tool_call.fields;
    AcpTransportEvent::PermissionRequested {
        request_id,
        session_id: request.session_id.to_string(),
        context: AcpPermissionContext {
            tool_call_id: request.tool_call.tool_call_id.to_string(),
            title: fields.title.clone(),
            details: permission_details(fields),
        },
        options,
    }
}

fn permission_details(fields: &ToolCallUpdateFields) -> Vec<String> {
    let mut details = Vec::new();
    if let Some(name) = &fields.name {
        details.push(format!("ツール名: {name}"));
    }
    if let Some(content) = &fields.content {
        details.extend(content.iter().map(permission_content_detail));
    }
    if let Some(locations) = &fields.locations {
        for location in locations {
            let line = location
                .line
                .map_or_else(String::new, |line| format!(":{line}"));
            details.push(format!("対象位置: {}{line}", location.path.display()));
        }
    }
    if let Some(raw_input) = &fields.raw_input {
        details.push(permission_json(
            "入力",
            serde_json::to_string_pretty(raw_input),
        ));
    }
    details
}

fn permission_json(label: &str, data: serde_json::Result<String>) -> String {
    let body = data.unwrap_or_else(|_| format!("{label}を表示できません"));
    format!("提供された{label}:\n{body}")
}

fn permission_content_detail(item: &ToolCallContent) -> String {
    match item {
        ToolCallContent::Content(content) => match &content.content {
            agent_client_protocol::v1::schema::ContentBlock::Text(text) => {
                format!("提供された内容:\n{}", text.text)
            }
            block => permission_json("内容", serde_json::to_string_pretty(block)),
        },
        ToolCallContent::Diff(diff) => format!(
            "変更内容: {}\n変更前:\n{}\n変更後:\n{}",
            diff.path.display(),
            diff.old_text.as_deref().unwrap_or("(新規ファイル)"),
            diff.new_text
        ),
        ToolCallContent::Terminal(terminal) => {
            permission_json("端末情報", serde_json::to_string_pretty(terminal))
        }
        _ => permission_json("内容", serde_json::to_string_pretty(item)),
    }
}

pub(super) fn permission_response(
    decision: AcpPermissionDecision,
    options: &[PermissionOption],
) -> RequestPermissionResponse {
    let outcome = match decision {
        AcpPermissionDecision::Cancelled => RequestPermissionOutcome::Cancelled,
        AcpPermissionDecision::Selected { option_id }
            if options
                .iter()
                .any(|option| option.option_id.to_string() == option_id) =>
        {
            RequestPermissionOutcome::Selected(SelectedPermissionOutcome::new(option_id))
        }
        AcpPermissionDecision::Selected { .. } => RequestPermissionOutcome::Cancelled,
    };
    RequestPermissionResponse::new(outcome)
}

pub(super) fn insert_permission(
    pending: &PendingPermissions,
    request_id: u64,
    sender: oneshot::Sender<AcpPermissionDecision>,
) -> Result<PermissionRegistration, agent_client_protocol::Error> {
    let mut state = pending.state.lock().map_err(|_| {
        agent_client_protocol::Error::internal_error().data("permission state poisoned")
    })?;
    if state.cancelling {
        let _ = sender.send(AcpPermissionDecision::Cancelled);
        return Ok(PermissionRegistration::Cancelled);
    }
    state.requests.insert(request_id, sender);
    Ok(PermissionRegistration::Registered)
}

pub(super) fn resolve_permission(
    pending: &PendingPermissions,
    request_id: u64,
    decision: AcpPermissionDecision,
) -> Result<(), String> {
    let sender = pending
        .state
        .lock()
        .map_err(|_| "permission state poisoned".to_string())?
        .requests
        .remove(&request_id);
    sender
        .ok_or_else(|| "permission request is no longer pending".to_string())?
        .send(decision)
        .map_err(|_| "permission response receiver closed".to_string())
}

pub(super) fn cancel_permissions(pending: &PendingPermissions) {
    let Ok(mut state) = pending.state.lock() else {
        return;
    };
    state.cancelling = true;
    for (_, sender) in std::mem::take(&mut state.requests) {
        let _ = sender.send(AcpPermissionDecision::Cancelled);
    }
}

pub(super) fn reset_permission_cancellation(pending: &PendingPermissions) -> Result<(), String> {
    let mut state = pending
        .state
        .lock()
        .map_err(|_| "permission state poisoned".to_string())?;
    state.cancelling = false;
    Ok(())
}

#[cfg(test)]
mod tests;
