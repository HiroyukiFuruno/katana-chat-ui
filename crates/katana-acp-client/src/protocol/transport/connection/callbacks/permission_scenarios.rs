use super::peer::{
    assert_first_permission_cancelled, connect_permission_client, finish_permission_exchange,
    run_permission_agent,
};
use super::{ConnectionCallbacks, TestResult, pending, run_async};
use crate::protocol::AcpTransportEvent;
use crate::protocol::transport::config_state::SessionConfigState;
use crate::protocol::transport::state::PendingPermissions;
use agent_client_protocol::Channel;
use tokio::sync::{mpsc, oneshot};

fn cancelled_permission_callbacks() -> (
    PendingPermissions,
    ConnectionCallbacks,
    mpsc::Receiver<AcpTransportEvent>,
) {
    let pending = pending();
    crate::protocol::transport::state::cancel_permissions(&pending);
    let (events, received) = mpsc::channel(1);
    let callbacks =
        ConnectionCallbacks::new(events, pending.clone(), SessionConfigState::default());
    (pending, callbacks, received)
}

async fn late_permission_wire_case() -> TestResult {
    let (client_transport, agent_transport) = Channel::duplex();
    let (pending, callbacks, mut received) = cancelled_permission_callbacks();
    let (first_done, mut first_received) = mpsc::channel(1);
    let (continue_second, continue_receiver) = oneshot::channel();
    let agent = tokio::spawn(run_permission_agent(
        agent_transport,
        first_done,
        continue_receiver,
    ));
    let (finish_sender, finish_receiver) = oneshot::channel();
    let client = tokio::spawn(connect_permission_client(
        client_transport,
        callbacks,
        finish_receiver,
    ));
    assert_first_permission_cancelled(&mut first_received, &mut received).await?;
    finish_permission_exchange(
        &pending,
        continue_second,
        &mut received,
        agent,
        finish_sender,
        client,
    )
    .await
}

#[test]
fn late_permission_over_wire_is_cancelled_without_ui_event() -> TestResult {
    run_async(late_permission_wire_case())
}

#[test]
fn permission_agent_reports_closed_notification_and_resume_channels() -> TestResult {
    run_async(async {
        for stop_at_notification in [true, false] {
            let (client_transport, agent_transport) = Channel::duplex();
            let (_, callbacks, mut events) = cancelled_permission_callbacks();
            let (first_done, mut first_received) = mpsc::channel(1);
            if stop_at_notification {
                first_received.close();
            }
            let (resume, continuation) = oneshot::channel();
            drop(resume);
            let (finish, finished) = oneshot::channel();
            let client = tokio::spawn(connect_permission_client(
                client_transport,
                callbacks,
                finished,
            ));
            let result = run_permission_agent(agent_transport, first_done, continuation).await;
            let _ = finish.send(());
            let outcome = client.await?;
            assert!(result.is_err());
            assert_eq!(first_received.try_recv().is_ok(), !stop_at_notification);
            assert!(events.try_recv().is_err());
            outcome?;
        }
        Ok(())
    })
}

#[test]
fn permission_client_reports_a_dropped_completion_sender() -> TestResult {
    run_async(async {
        let (client_transport, _agent_transport) = Channel::duplex();
        let (_, callbacks, mut events) = cancelled_permission_callbacks();
        let (finish, finished) = oneshot::channel();
        drop(finish);
        let result = connect_permission_client(client_transport, callbacks, finished).await;
        assert!(result.is_err());
        assert!(events.try_recv().is_err());
        Ok(())
    })
}

#[test]
fn missing_first_permission_response_is_reported() -> TestResult {
    run_async(async {
        let (first, mut notifications) = mpsc::channel(1);
        drop(first);
        let (events, mut received) = mpsc::channel(1);
        drop(events);
        let first_result =
            assert_first_permission_cancelled(&mut notifications, &mut received).await;
        assert_eq!(
            first_result.err().map(|e| e.to_string()).as_deref(),
            Some("missing first response")
        );

        Ok(())
    })
}

#[test]
fn second_permission_distinguishes_agent_and_ui_disconnects() -> TestResult {
    run_async(async {
        let (events, mut received) = mpsc::channel(1);
        drop(events);
        let (resume, continuation) = oneshot::channel();
        drop(continuation);
        let stopped =
            super::peer::resolve_second_permission(&pending(), resume, &mut received).await;
        assert_eq!(
            stopped.err().map(|e| e.to_string()).as_deref(),
            Some("agent stopped")
        );

        let (resume, continuation) = oneshot::channel();
        let missing =
            super::peer::resolve_second_permission(&pending(), resume, &mut received).await;
        continuation.await?;
        assert_eq!(
            missing.err().map(|e| e.to_string()).as_deref(),
            Some("missing second UI event")
        );
        Ok(())
    })
}
