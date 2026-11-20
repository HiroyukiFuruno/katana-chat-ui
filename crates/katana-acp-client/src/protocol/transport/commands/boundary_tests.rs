type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;
use super::super::types::AcpPermissionDecision;
use super::*;
use agent_client_protocol::{Channel, Client};

fn assert_poison_does_not_leave_prompt_busy(connection: &ConnectionTo<Agent>) {
    let pending = super::super::state::boundary_tests::PermissionFixture::poisoned();
    let session = ("unit".into(), SessionConfigState::default());
    let busy = Arc::new(AtomicBool::new(false));
    let (events, _received) = mpsc::channel(1);
    let (config_queue, _requests) = mpsc::channel(1);
    let context = CommandContext {
        connection,
        pending: &pending,
        capabilities: AcpPromptCapabilities::default(),
        session: &session,
        busy: &busy,
        events: &events,
        config_queue: &config_queue,
    };
    assert_eq!(
        start_prompt(&context, Vec::new()),
        Err("permission state poisoned".into())
    );
    assert!(!busy.load(Ordering::Acquire));
}

#[test]
fn poisoned_permission_reset_rejects_prompt_and_restores_idle_state() -> TestResult {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?
        .block_on(async {
            let (transport, _peer) = Channel::duplex();
            Client
                .builder()
                .connect_with(transport, async move |connection| {
                    assert_poison_does_not_leave_prompt_busy(&connection);
                    Ok(())
                })
                .await?;
            Ok(())
        })
}

#[test]
fn dispatch_validates_permission_and_rejects_unsupported_prompt_before_busy() -> TestResult {
    tokio::runtime::Builder::new_current_thread().enable_all().build()?.block_on(async {
        let (transport, _peer) = Channel::duplex();
        Client.builder().connect_with(transport, async move |connection| {
            let pending = PendingPermissions::default();
            let (sender, receiver) = tokio::sync::oneshot::channel();
            super::super::state::insert_permission(&pending, 9, sender)?;
            let session = ("unit".into(), SessionConfigState::default());
            let busy = Arc::new(AtomicBool::new(false));
            let (events, _received) = mpsc::channel(1);
            let (config_queue, _config_requests) = mpsc::channel(1);
            let context = CommandContext {
                connection: &connection, pending: &pending,
                capabilities: AcpPromptCapabilities::default(), session: &session,
                busy: &busy, events: &events, config_queue: &config_queue,
            };
            assert!(dispatch(&context, AcpTransportCommand::RespondPermission { request_id: 9, decision: AcpPermissionDecision::Cancelled }).is_ok());
            assert_eq!(receiver.await.map_err(|_| agent_client_protocol::Error::internal_error())?, AcpPermissionDecision::Cancelled);
            let rejected = dispatch(&context, AcpTransportCommand::RespondPermission { request_id: 9, decision: AcpPermissionDecision::Cancelled }).err().ok_or_else(agent_client_protocol::Error::internal_error)?;
            assert!(matches!(*rejected, AcpTransportEvent::CommandRejected { reason, .. } if reason == "permission request is no longer pending"));
            let unsupported = crate::AcpContentBlock::Image(crate::AcpImageContent::new("image/png", "data:image/png;base64,aA=="));
            assert!(start_prompt(&context, vec![unsupported]).err().ok_or_else(agent_client_protocol::Error::internal_error)?.contains("image"));
            assert!(!busy.load(Ordering::Acquire));
            assert!(dispatch(&context, AcpTransportCommand::Close).is_ok());
            Ok(())
        }).await?;
        Ok(())
    })
}

#[test]
fn prompt_error_is_reported_without_a_completion_event() -> TestResult {
    tokio::runtime::Builder::new_current_thread().enable_all().build()?.block_on(async {
        let (events, mut received) = mpsc::channel(1);
        send_prompt_result(Err(agent_client_protocol::Error::internal_error()), "unit".into(), events).await;
        assert!(matches!(received.recv().await, Some(AcpTransportEvent::TransportError { message }) if !message.is_empty()));
        assert!(received.recv().await.is_none());
        Ok(())
    })
}
