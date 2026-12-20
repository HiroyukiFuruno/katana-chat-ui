use crate::protocol::{AcpPromptCapabilities, AcpTransportEvent};
use agent_client_protocol::v1::ConnectionTo;
use agent_client_protocol::{Agent, Channel, RawJsonRpcMessage, TransportFrame};
use std::sync::Arc;
use std::time::Duration;

#[path = "prompt_tests/cancellation.rs"]
mod cancellation;
#[path = "prompt_tests/queue_ordering.rs"]
mod queue_ordering;
#[path = "prompt_tests/terminated.rs"]
mod terminated;

pub(super) async fn next_raw_frame(peer: &mut Channel) -> Result<TransportFrame, std::io::Error> {
    tokio::time::timeout(Duration::from_secs(1), async {
        loop {
            match peer.rx.try_recv() {
                Ok(frame) => return Ok(frame),
                Err(error) if error.is_empty() => tokio::task::yield_now().await,
                Err(error) => return Err(std::io::Error::other(error)),
            }
        }
    })
    .await
    .map_err(std::io::Error::other)?
}

pub(super) async fn next_method(peer: &mut Channel) -> Result<String, std::io::Error> {
    let frame = next_raw_frame(peer).await?;
    match frame {
        TransportFrame::Single(RawJsonRpcMessage::Request(request)) => {
            Ok(request.method.to_string())
        }
        TransportFrame::Single(RawJsonRpcMessage::Notification(notification)) => {
            Ok(notification.method.to_string())
        }
        _ => Err(std::io::Error::other("unexpected raw frame")),
    }
}

pub(super) async fn observe_prompt_cancel(
    mut peer: Channel,
    release: tokio::sync::oneshot::Sender<()>,
) -> Result<[String; 2], std::io::Error> {
    let methods = [next_method(&mut peer).await?, next_method(&mut peer).await?];
    release
        .send(())
        .map_err(|_| std::io::Error::other("client stopped"))?;
    Ok(methods)
}

pub(super) fn dispatch_prompt_cancel(context: &super::super::CommandContext<'_>) {
    assert!(
        super::super::dispatch(
            context,
            crate::protocol::transport::types::AcpTransportCommand::Prompt(Vec::new())
        )
        .is_ok()
    );
    assert!(
        super::super::dispatch(
            context,
            crate::protocol::transport::types::AcpTransportCommand::Cancel
        )
        .is_ok()
    );
}

pub(super) fn prompt_events() -> (
    tokio::sync::mpsc::Sender<AcpTransportEvent>,
    tokio::sync::mpsc::Receiver<AcpTransportEvent>,
) {
    tokio::sync::mpsc::channel(2)
}

pub(super) fn prompt_config_queue() -> (
    tokio::sync::mpsc::Sender<super::super::ConfigRequest>,
    tokio::sync::mpsc::Receiver<super::super::ConfigRequest>,
) {
    tokio::sync::mpsc::channel(1)
}

pub(super) fn prompt_session() -> (
    String,
    super::super::super::config_state::SessionConfigState,
) {
    (
        "session-1".to_string(),
        super::super::super::config_state::SessionConfigState::default(),
    )
}

pub(super) fn prompt_context<'a>(
    connection: &'a ConnectionTo<Agent>,
    pending: &'a super::super::super::state::PendingPermissions,
    session: &'a (
        String,
        super::super::super::config_state::SessionConfigState,
    ),
    busy: &'a Arc<std::sync::atomic::AtomicBool>,
    events: &'a tokio::sync::mpsc::Sender<AcpTransportEvent>,
    config_queue: &'a tokio::sync::mpsc::Sender<super::super::ConfigRequest>,
) -> super::super::CommandContext<'a> {
    super::super::CommandContext {
        connection,
        pending,
        capabilities: AcpPromptCapabilities {
            image: false,
            embedded_context: false,
        },
        session,
        busy,
        events,
        config_queue,
    }
}
