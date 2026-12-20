use super::{AcpPermissionContext, PendingPermissions, permission_event, permission_response};
use crate::protocol::transport::AcpPermissionDecision;
use agent_client_protocol::v1::schema::{
    PermissionOption, PermissionOptionKind, RequestPermissionOutcome, RequestPermissionRequest,
    ToolCallLocation, ToolCallUpdate, ToolCallUpdateFields,
};
use tokio::sync::oneshot;

fn options() -> Vec<PermissionOption> {
    vec![PermissionOption::new(
        "allow-once",
        "Allow once",
        PermissionOptionKind::AllowOnce,
    )]
}

#[test]
fn selected_option_is_forwarded() {
    let response = permission_response(
        AcpPermissionDecision::Selected {
            option_id: "allow-once".to_string(),
        },
        &options(),
    );
    assert!(matches!(
        response.outcome,
        RequestPermissionOutcome::Selected(_)
    ));
}

#[test]
fn unknown_option_is_cancelled() {
    let response = permission_response(
        AcpPermissionDecision::Selected {
            option_id: "unknown".to_string(),
        },
        &options(),
    );
    assert!(matches!(
        response.outcome,
        RequestPermissionOutcome::Cancelled
    ));
}

#[test]
fn cancellation_drains_current_permission() {
    let pending = PendingPermissions::default();
    let (sender, mut receiver) = oneshot::channel();
    assert!(super::insert_permission(&pending, 1, sender).is_ok());

    super::cancel_permissions(&pending);
    assert!(matches!(
        receiver.try_recv(),
        Ok(AcpPermissionDecision::Cancelled)
    ));
}

#[test]
fn cancellation_rejects_late_and_reset_allows_next_permission() {
    let pending = PendingPermissions::default();
    super::cancel_permissions(&pending);
    let (late_sender, mut late_receiver) = oneshot::channel();
    assert!(super::insert_permission(&pending, 2, late_sender).is_ok());
    assert!(matches!(
        late_receiver.try_recv(),
        Ok(AcpPermissionDecision::Cancelled)
    ));

    assert!(super::reset_permission_cancellation(&pending).is_ok());
    let (next_sender, mut next_receiver) = oneshot::channel();
    assert!(super::insert_permission(&pending, 3, next_sender).is_ok());
    assert!(
        super::resolve_permission(
            &pending,
            3,
            AcpPermissionDecision::Selected {
                option_id: "allow-once".to_string(),
            }
        )
        .is_ok()
    );
    assert!(matches!(
        next_receiver.try_recv(),
        Ok(AcpPermissionDecision::Selected { option_id }) if option_id == "allow-once"
    ));
}

#[test]
fn permission_event_preserves_the_provided_operation_context()
-> Result<(), Box<dyn std::error::Error>> {
    let context = permission_context(permission_event(9, &operation_request()))?;
    assert_eq!(context.tool_call_id, "tool-9");
    assert_eq!(context.title.as_deref(), Some("Run provided command"));
    assert!(
        context
            .details
            .iter()
            .any(|detail| detail.contains("cat ./private.txt"))
    );
    assert!(
        context
            .details
            .iter()
            .any(|detail| detail.contains("/workspace/private.txt:9"))
    );
    Ok(())
}

fn operation_request() -> RequestPermissionRequest {
    let raw_input = serde_json::Value::Object(serde_json::Map::from_iter([(
        "command".to_string(),
        serde_json::Value::String("cat ./private.txt".to_string()),
    )]));
    RequestPermissionRequest::new(
        "session",
        ToolCallUpdate::new(
            "tool-9",
            ToolCallUpdateFields::new()
                .title("Run provided command")
                .raw_input(raw_input)
                .locations(vec![
                    ToolCallLocation::new("/workspace/private.txt").line(9),
                ]),
        ),
        options(),
    )
}

fn permission_context(
    event: crate::protocol::transport::AcpTransportEvent,
) -> Result<AcpPermissionContext, Box<dyn std::error::Error>> {
    match event {
        crate::protocol::transport::AcpTransportEvent::PermissionRequested { context, .. } => {
            Ok(context)
        }
        _ => Err("permission request must become a permission event".into()),
    }
}

#[test]
fn permission_context_helper_rejects_non_permission_events() {
    assert!(permission_context(crate::protocol::transport::AcpTransportEvent::Closed).is_err());
}
