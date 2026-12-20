#[path = "collision_tests.rs"]
mod collision;
#[path = "notification_tests.rs"]
mod notification;
#[path = "peer.rs"]
mod peer;
#[path = "permission_scenarios.rs"]
mod permission_scenarios;

use super::ConnectionCallbacks;
use crate::protocol::transport::{
    config_state::SessionConfigState,
    state::PendingPermissions,
    types::{AcpPermissionDecision, AcpTransportEvent},
};
use agent_client_protocol::v1::ConnectionTo;
use agent_client_protocol::v1::schema::{
    ConfigOptionUpdate, PermissionOption, PermissionOptionKind, RequestPermissionOutcome,
    RequestPermissionRequest, SessionConfigOption, SessionConfigOptionCategory,
    SessionConfigSelectOption, SessionNotification, SessionUpdate, ToolCallUpdate,
    ToolCallUpdateFields,
};
use agent_client_protocol::{Agent, Channel, Client};
use std::future::Future;
use tokio::sync::{mpsc, oneshot};

type TestResult = Result<(), Box<dyn std::error::Error>>;

pub(super) fn run_async(future: impl Future<Output = TestResult>) -> TestResult {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?
        .block_on(future)
}

pub(super) fn pending() -> PendingPermissions {
    PendingPermissions::default()
}

pub(super) fn permission_request() -> RequestPermissionRequest {
    RequestPermissionRequest::new(
        "session-1",
        ToolCallUpdate::new("tool-1", ToolCallUpdateFields::new().title("late")),
        vec![PermissionOption::new(
            "allow-once",
            "Allow once",
            PermissionOptionKind::AllowOnce,
        )],
    )
}

pub(super) async fn request_permission(
    connection: &ConnectionTo<Client>,
) -> Result<RequestPermissionOutcome, agent_client_protocol::Error> {
    Ok(connection
        .send_request(permission_request())
        .block_task()
        .await?
        .outcome)
}

use peer::connect_permission_client;
