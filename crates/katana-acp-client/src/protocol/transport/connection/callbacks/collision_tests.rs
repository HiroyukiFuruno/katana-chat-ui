use super::*;
use crate::protocol::transport::state::{
    PermissionRegistration, cancel_permissions, insert_permission,
};
const EVENT_BUFFER: usize = 4;
const EVENT_TIMEOUT_SECS: u64 = 5;

async fn permission_agent(transport: Channel) -> Result<(), agent_client_protocol::Error> {
    Agent
        .builder()
        .connect_with(transport, async move |connection| {
            assert!(matches!(
                request_permission(&connection).await?,
                RequestPermissionOutcome::Cancelled
            ));
            Ok(())
        })
        .await
}

async fn permission_id(
    received: &mut mpsc::Receiver<AcpTransportEvent>,
) -> Result<u64, Box<dyn std::error::Error>> {
    match received.recv().await {
        Some(AcpTransportEvent::PermissionRequested { request_id, .. }) => Ok(request_id),
        _ => Err("missing permission event".into()),
    }
}

async fn replace_waiter(
    pending: &PendingPermissions,
    received: &mut mpsc::Receiver<AcpTransportEvent>,
) -> TestResult {
    let id = permission_id(received).await?;
    let (sender, receiver) = oneshot::channel();
    /* WHY: ID再利用時のsender置換を既存state APIで注入し、待機側の安全な取消しを検証する。 */
    assert!(matches!(
        insert_permission(pending, id, sender)?,
        PermissionRegistration::Registered
    ));
    cancel_permissions(pending);
    assert_eq!(receiver.await?, AcpPermissionDecision::Cancelled);
    Ok(())
}

async fn collision_case() -> TestResult {
    let (client_transport, agent_transport) = Channel::duplex();
    let pending = pending();
    let (events, mut received) = mpsc::channel(EVENT_BUFFER);
    let callbacks =
        ConnectionCallbacks::new(events, pending.clone(), SessionConfigState::default());
    let (finish, finish_rx) = oneshot::channel();
    let agent = tokio::spawn(permission_agent(agent_transport));
    let client = tokio::spawn(connect_permission_client(
        client_transport,
        callbacks,
        finish_rx,
    ));
    replace_waiter(&pending, &mut received).await?;
    agent.await??;
    finish.send(()).map_err(|_| "unit client stopped")?;
    client.await??;
    Ok(())
}

#[test]
fn replaced_permission_waiter_is_cancelled() -> TestResult {
    run_async(async {
        tokio::time::timeout(
            std::time::Duration::from_secs(EVENT_TIMEOUT_SECS),
            collision_case(),
        )
        .await?
    })
}

#[test]
fn missing_permission_event_is_rejected() -> TestResult {
    run_async(async {
        let (events, mut received) = mpsc::channel(1);
        drop(events);
        let error = permission_id(&mut received)
            .await
            .err()
            .ok_or("missing observer error")?;
        assert_eq!(error.to_string(), "missing permission event");
        Ok(())
    })
}
