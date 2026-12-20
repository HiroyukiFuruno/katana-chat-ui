use super::super::{TestResult, run_async};
use super::cancellation::assert_late_permission_cancelled;
use super::{prompt_config_queue, prompt_context, prompt_events, prompt_session};
use agent_client_protocol::{Channel, Client};
use std::sync::Arc;

async fn terminated_connection_rejects_commands_case() -> TestResult {
    let (transport, _peer) = Channel::duplex();
    let connection = Client
        .v1()
        .connect_with(transport, async move |connection| Ok(connection))
        .await?;
    let _ = connection.terminated().await;
    let pending = super::super::super::super::state::PendingPermissions::default();
    let busy = Arc::new(std::sync::atomic::AtomicBool::new(false));
    let (events, _received) = prompt_events();
    let (config_queue, _requests) = prompt_config_queue();
    let session = prompt_session();
    let context = prompt_context(
        &connection,
        &pending,
        &session,
        &busy,
        &events,
        &config_queue,
    );
    assert!(matches!(
        super::super::super::start_prompt(&context, Vec::new()),
        Err(reason) if !reason.is_empty() && reason != "a prompt is already active"
    ));
    assert!(super::super::super::cancel_turn(&connection, &pending, &session.0).is_err());
    assert_late_permission_cancelled(&pending);
    Ok(())
}

#[test]
fn terminated_sdk_handle_propagates_command_errors_and_cancels_permissions() -> TestResult {
    run_async(terminated_connection_rejects_commands_case())
}
