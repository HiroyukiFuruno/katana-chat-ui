use super::request_permission;
use super::{ConnectionCallbacks, TestResult};
use crate::protocol::AcpPermissionDecision;
use crate::protocol::transport::{
    state::{PendingPermissions, reset_permission_cancellation, resolve_permission},
    types::AcpTransportEvent,
};
use agent_client_protocol::v1::{ConnectionTo, schema::RequestPermissionOutcome};
use agent_client_protocol::{Agent, Channel, Client};
use tokio::sync::{mpsc, oneshot};

pub(super) async fn run_permission_agent(
    transport: Channel,
    first_done: mpsc::Sender<()>,
    continue_second: oneshot::Receiver<()>,
) -> Result<(), agent_client_protocol::Error> {
    Agent
        .v1()
        .connect_with(transport, async move |connection: ConnectionTo<Client>| {
            assert!(matches!(
                request_permission(&connection).await?,
                RequestPermissionOutcome::Cancelled
            ));
            first_done
                .send(())
                .await
                .map_err(|_| agent_client_protocol::Error::internal_error())?;
            continue_second
                .await
                .map_err(|_| agent_client_protocol::Error::internal_error())?;
            assert!(matches!(
                request_permission(&connection).await?,
                RequestPermissionOutcome::Selected(outcome)
                    if outcome.option_id.to_string() == "allow-once"
            ));
            Ok(())
        })
        .await?;
    Ok(())
}

pub(super) async fn connect_permission_client(
    transport: Channel,
    callbacks: ConnectionCallbacks,
    finish_receiver: oneshot::Receiver<()>,
) -> Result<(), agent_client_protocol::Error> {
    Client
        .v1()
        .on_receive_request(
            async move |request, responder, _| callbacks.permission(request, responder).await,
            agent_client_protocol::on_receive_request!(),
        )
        .connect_with(transport, async move |_| {
            finish_receiver
                .await
                .map_err(|_| agent_client_protocol::Error::internal_error())
        })
        .await
}

pub(super) async fn resolve_second_permission(
    pending: &PendingPermissions,
    continue_second: oneshot::Sender<()>,
    received: &mut mpsc::Receiver<AcpTransportEvent>,
) -> TestResult {
    reset_permission_cancellation(pending)?;
    continue_second
        .send(())
        .map_err(|_| std::io::Error::other("agent stopped"))?;
    let event = received
        .recv()
        .await
        .ok_or_else(|| std::io::Error::other("missing second UI event"))?;
    assert!(matches!(
        event,
        AcpTransportEvent::PermissionRequested { request_id: 2, .. }
    ));
    resolve_permission(
        pending,
        2,
        AcpPermissionDecision::Selected {
            option_id: "allow-once".to_string(),
        },
    )?;
    Ok(())
}

pub(super) async fn finish_permission_exchange(
    pending: &PendingPermissions,
    continue_second: oneshot::Sender<()>,
    received: &mut mpsc::Receiver<AcpTransportEvent>,
    agent: tokio::task::JoinHandle<Result<(), agent_client_protocol::Error>>,
    finish_sender: oneshot::Sender<()>,
    client: tokio::task::JoinHandle<Result<(), agent_client_protocol::Error>>,
) -> TestResult {
    resolve_second_permission(pending, continue_second, received).await?;
    agent.await??;
    finish_client(finish_sender, client).await
}

async fn finish_client(
    finish_sender: oneshot::Sender<()>,
    client: tokio::task::JoinHandle<Result<(), agent_client_protocol::Error>>,
) -> TestResult {
    let completion = finish_sender.send(());
    client.await??;
    completion.map_err(|_| std::io::Error::other("client stopped"))?;
    Ok(())
}

#[test]
fn stopped_permission_client_cannot_confirm_completion() -> TestResult {
    super::run_async(async {
        let (sender, receiver) = oneshot::channel();
        drop(receiver);
        let client = tokio::spawn(async { Ok(()) });
        let result = finish_client(sender, client).await;
        let error = result.err().ok_or("completion unexpectedly accepted")?;
        assert_eq!(error.to_string(), "client stopped");
        Ok(())
    })
}

pub(super) async fn assert_first_permission_cancelled(
    first_received: &mut mpsc::Receiver<()>,
    received: &mut mpsc::Receiver<AcpTransportEvent>,
) -> TestResult {
    first_received
        .recv()
        .await
        .ok_or_else(|| std::io::Error::other("missing first response"))?;
    assert!(matches!(
        received.try_recv(),
        Err(mpsc::error::TryRecvError::Empty)
    ));
    Ok(())
}
