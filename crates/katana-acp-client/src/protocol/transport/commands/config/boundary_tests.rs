type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;
use super::*;
use agent_client_protocol::{Channel, Client};

#[test]
fn unadvertised_config_rejection_is_delivered_without_stopping_worker() -> TestResult {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?
        .block_on(async {
            let (transport, _peer) = Channel::duplex();
            Client
                .builder()
                .connect_with(transport, async move |connection| {
                    assert_unadvertised_config(&connection).await
                })
                .await?;
            Ok(())
        })
}

async fn assert_unadvertised_config(
    connection: &ConnectionTo<Agent>,
) -> Result<(), agent_client_protocol::Error> {
    let (events, mut received) = mpsc::channel(1);
    let (queue, mut requests) = mpsc::channel(1);
    let configs = SessionConfigState::default();
    assert!(
        set_config(
            &queue,
            connection,
            "unit",
            &configs,
            "unknown".into(),
            "a".into(),
            &events
        )
        .is_ok()
    );
    let request = requests
        .recv()
        .await
        .ok_or_else(agent_client_protocol::Error::internal_error)?;
    assert!(process_config_request(request).await.is_ok());
    assert!(
        matches!(received.recv().await, Some(AcpTransportEvent::ConfigRejected { config_id, message }) if config_id == "unknown" && message == "session configuration was not advertised")
    );
    Ok(())
}

#[test]
fn rejected_config_publication_reports_ui_disconnect() -> TestResult {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?
        .block_on(async {
            let (events, received) = mpsc::channel(1);
            drop(received);
            let configs = SessionConfigState::default();
            let result = publish_config_result(
                Err(agent_client_protocol::Error::invalid_params()),
                "unit".into(),
                "model".into(),
                &configs,
                &events,
            )
            .await;
            let error = result
                .err()
                .ok_or("disconnected UI must reject publication")?;
            assert_eq!(error.code, agent_client_protocol::ErrorCode::InternalError);
            assert_eq!(
                error
                    .data
                    .and_then(|value| value.as_str().map(str::to_owned)),
                Some("channel closed".into())
            );
            Ok(())
        })
}

#[test]
fn bounded_config_queue_rejects_overflow_and_worker_stops_when_ui_disconnects() -> TestResult {
    tokio::runtime::Builder::new_current_thread().enable_all().build()?.block_on(async {
        let (transport, _peer) = Channel::duplex();
        Client.builder().connect_with(transport, async move |connection| {
            let configs = SessionConfigState::default();
            let (events, received) = mpsc::channel(1);
            let (queue, _requests) = mpsc::channel(1);
            assert!(set_config(&queue, &connection, "unit", &configs, "first".into(), "a".into(), &events).is_ok());
            let rejected = set_config(&queue, &connection, "unit", &configs, "second".into(), "b".into(), &events).err().ok_or_else(agent_client_protocol::Error::internal_error)?;
            assert!(matches!(*rejected, AcpTransportEvent::ConfigRejected { config_id, message } if config_id == "second" && message == "configuration request queue is full; retry later"));
            let (queue, requests) = mpsc::channel(2);
            for id in ["first", "second"] {
                assert!(set_config(&queue, &connection, "unit", &configs, id.into(), "a".into(), &events).is_ok());
            }
            drop(received);
            config_worker(requests).await;
            assert!(queue.is_closed());
            Ok(())
        }).await?;
        Ok(())
    })
}
