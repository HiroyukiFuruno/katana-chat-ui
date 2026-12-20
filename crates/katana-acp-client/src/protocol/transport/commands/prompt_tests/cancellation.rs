use super::super::{TestResult, run_async};
use super::prompt_context;
use agent_client_protocol::{Channel, Client};
use std::sync::Arc;

async fn prompt_resets_permission_cancellation_case() -> TestResult {
    let (client_transport, _peer) = Channel::duplex();
    let pending = super::super::super::super::state::PendingPermissions::default();
    super::super::super::super::state::cancel_permissions(&pending);
    let busy = Arc::new(std::sync::atomic::AtomicBool::new(true));
    let (events, _received) = tokio::sync::mpsc::channel(2);
    let (config_queue, _config_requests) = tokio::sync::mpsc::channel(1);
    let session = (
        "session-1".to_string(),
        super::super::super::super::config_state::SessionConfigState::default(),
    );
    Client
        .v1()
        .connect_with(client_transport, async move |connection| {
            let context = prompt_context(
                &connection,
                &pending,
                &session,
                &busy,
                &events,
                &config_queue,
            );
            assert_busy_prompt_keeps_cancellation(&context, &pending);
            assert_accepted_prompt_resets_cancellation(&context, &pending, &busy);
            Ok(())
        })
        .await?;
    Ok(())
}

fn assert_busy_prompt_keeps_cancellation(
    context: &super::super::super::CommandContext<'_>,
    pending: &super::super::super::super::state::PendingPermissions,
) {
    assert!(super::super::super::start_prompt(context, Vec::new()).is_err());
    assert_late_permission_cancelled(pending);
}

fn assert_accepted_prompt_resets_cancellation(
    context: &super::super::super::CommandContext<'_>,
    pending: &super::super::super::super::state::PendingPermissions,
    busy: &Arc<std::sync::atomic::AtomicBool>,
) {
    busy.store(false, std::sync::atomic::Ordering::Release);
    assert!(super::super::super::start_prompt(context, Vec::new()).is_ok());
    assert_permission_registered(pending);
}
#[test]
fn accepted_prompt_resets_permission_cancellation_but_busy_prompt_does_not() -> TestResult {
    run_async(prompt_resets_permission_cancellation_case())
}
pub(super) fn assert_late_permission_cancelled(
    pending: &super::super::super::super::state::PendingPermissions,
) {
    let (sender, mut receiver) = tokio::sync::oneshot::channel();
    assert!(super::super::super::super::state::insert_permission(pending, 1, sender).is_ok());
    assert!(matches!(
        receiver.try_recv(),
        Ok(crate::protocol::transport::AcpPermissionDecision::Cancelled)
    ));
}

fn assert_permission_registered(pending: &super::super::super::super::state::PendingPermissions) {
    let (sender, _receiver) = tokio::sync::oneshot::channel();
    assert!(matches!(
        super::super::super::super::state::insert_permission(pending, 2, sender),
        Ok(super::super::super::super::state::PermissionRegistration::Registered)
    ));
}
