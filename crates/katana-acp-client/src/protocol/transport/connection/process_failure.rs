use super::super::run;
use super::{EVENT_BUFFER, TestResult, run_test};
use crate::protocol::transport::types::{AcpStdioTransportConfig, AcpTransportEvent};
use tokio::sync::mpsc;

#[test]
fn nonexistent_executable_reports_transport_error_then_closed() -> TestResult {
    run_test(async {
        let (_commands, command_rx) = mpsc::channel(1);
        let (events, mut received) = mpsc::channel(EVENT_BUFFER);
        run(
            AcpStdioTransportConfig::new("/nonexistent-kcu-unit-agent", "/unit-workspace"),
            command_rx,
            events,
        )
        .await;
        assert!(
            matches!(received.recv().await, Some(AcpTransportEvent::TransportError { message }) if !message.is_empty())
        );
        assert_eq!(received.recv().await, Some(AcpTransportEvent::Closed));
        assert!(received.recv().await.is_none());
        Ok(())
    })
}
