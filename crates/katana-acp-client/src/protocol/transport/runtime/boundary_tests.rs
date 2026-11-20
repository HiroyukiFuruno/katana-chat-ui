use super::*;
type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;
const COMMAND_BUFFER: usize = 8;
const PERMISSION_REQUEST_ID: u64 = 17;

fn run(future: impl std::future::Future<Output = TestResult>) -> TestResult {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?
        .block_on(future)
}

#[test]
fn spawn_requires_absolute_cwd_and_an_active_runtime() {
    assert!(matches!(
        AcpStdioTransport::spawn(AcpStdioTransportConfig::new("unit", "relative")),
        Err(AcpError::Transport(_))
    ));
    assert!(matches!(
        AcpStdioTransport::spawn(AcpStdioTransportConfig::new("unit", "/unit")),
        Err(AcpError::Transport(_))
    ));
}

#[test]
fn spawn_surfaces_launch_failure_and_closes_event_stream() -> TestResult {
    run(async {
        let mut transport = AcpStdioTransport::spawn(AcpStdioTransportConfig::new(
            "/nonexistent-kcu-runtime-unit-agent",
            "/unit",
        ))?;
        assert!(
            matches!(transport.recv().await, Some(AcpTransportEvent::TransportError { message }) if !message.is_empty())
        );
        assert_eq!(transport.recv().await, Some(AcpTransportEvent::Closed));
        assert!(transport.recv().await.is_none());
        assert!(transport.try_recv().is_none());
        assert!(
            matches!(transport.close().await, Err(AcpError::Transport(message)) if message == "ACP transport is closed")
        );
        Ok(())
    })
}

fn fixture() -> (
    AcpStdioTransport,
    mpsc::Receiver<AcpTransportCommand>,
    mpsc::Sender<AcpTransportEvent>,
) {
    let (commands, received) = mpsc::channel(COMMAND_BUFFER);
    let (events, event_rx) = mpsc::channel(2);
    let task = tokio::spawn(std::future::pending());
    (
        AcpStdioTransport {
            commands,
            events: event_rx,
            task,
        },
        received,
        events,
    )
}

async fn send_commands(transport: &AcpStdioTransport) -> TestResult {
    transport.prompt(Vec::new()).await?;
    transport.cancel().await?;
    transport
        .set_config("model".into(), "unit-model".into())
        .await?;
    transport
        .respond_permission(PERMISSION_REQUEST_ID, AcpPermissionDecision::Cancelled)
        .await?;
    transport.close().await?;
    Ok(())
}

async fn assert_commands(received: &mut mpsc::Receiver<AcpTransportCommand>) {
    assert!(
        matches!(received.recv().await, Some(AcpTransportCommand::Prompt(blocks)) if blocks.is_empty())
    );
    assert!(matches!(
        received.recv().await,
        Some(AcpTransportCommand::Cancel)
    ));
    assert_config_and_permission_commands(received).await;
    assert_close_command(received).await;
}

async fn assert_close_command(received: &mut mpsc::Receiver<AcpTransportCommand>) {
    assert!(matches!(
        received.recv().await,
        Some(AcpTransportCommand::Close)
    ));
}

async fn assert_config_and_permission_commands(received: &mut mpsc::Receiver<AcpTransportCommand>) {
    assert!(
        matches!(received.recv().await, Some(AcpTransportCommand::SetConfig { config_id, value }) if config_id == "model" && value == "unit-model")
    );
    assert!(matches!(
        received.recv().await,
        Some(AcpTransportCommand::RespondPermission {
            request_id: 17,
            decision: AcpPermissionDecision::Cancelled
        })
    ));
}

#[test]
fn commands_preserve_payloads_and_events_are_consumed_once() -> TestResult {
    run(async {
        let (mut transport, mut received, events) = fixture();
        assert!(transport.try_recv().is_none());
        send_commands(&transport).await?;
        assert_commands(&mut received).await;
        events.send(AcpTransportEvent::Closed).await?;
        assert_eq!(transport.try_recv(), Some(AcpTransportEvent::Closed));
        assert!(transport.try_recv().is_none());
        drop(events);
        assert!(transport.recv().await.is_none());
        drop(received);
        assert!(transport.prompt(Vec::new()).await.is_err());
        Ok(())
    })
}

#[test]
fn dropping_transport_aborts_its_owned_task() -> TestResult {
    run(async {
        let (transport, _received, _events) = fixture();
        let abort = transport.task.abort_handle();
        drop(transport);
        tokio::task::yield_now().await;
        assert!(abort.is_finished());
        Ok(())
    })
}
