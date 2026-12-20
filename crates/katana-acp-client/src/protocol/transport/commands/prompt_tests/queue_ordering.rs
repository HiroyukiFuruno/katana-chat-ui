use super::super::{TestResult, run_async};
use super::{
    dispatch_prompt_cancel, observe_prompt_cancel, prompt_config_queue, prompt_context,
    prompt_events, prompt_session,
};
use agent_client_protocol::{Channel, Client};
use std::sync::Arc;

async fn wait_for_observer(
    release: tokio::sync::oneshot::Receiver<()>,
) -> Result<(), agent_client_protocol::Error> {
    release
        .await
        .map_err(|_| agent_client_protocol::Error::internal_error())
}

#[test]
fn dropped_observer_does_not_acknowledge_prompt_order() -> TestResult {
    run_async(async {
        let (sender, receiver) = tokio::sync::oneshot::channel();
        drop(sender);
        let error = wait_for_observer(receiver)
            .await
            .err()
            .ok_or("missing error")?;
        assert_eq!(
            error.code,
            agent_client_protocol::Error::internal_error().code
        );
        Ok(())
    })
}

async fn prompt_publication_precedes_cancel_case() -> TestResult {
    let (client_transport, peer) = Channel::duplex();
    let (release, release_rx) = tokio::sync::oneshot::channel();
    let observer = tokio::spawn(observe_prompt_cancel(peer, release));
    let pending = super::super::super::super::state::PendingPermissions::default();
    let busy = Arc::new(std::sync::atomic::AtomicBool::new(false));
    let (events, _received) = prompt_events();
    let (config_queue, _config_requests) = prompt_config_queue();
    let session = prompt_session();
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
            dispatch_prompt_cancel(&context);
            wait_for_observer(release_rx).await
        })
        .await?;
    let methods = observer.await??;
    assert_eq!(methods, ["session/prompt", "session/cancel"]);
    Ok(())
}

#[test]
fn prompt_publication_precedes_cancel_notification() -> TestResult {
    run_async(prompt_publication_precedes_cancel_case())
}
