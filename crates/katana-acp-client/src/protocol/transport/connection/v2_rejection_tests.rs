use super::*;
use agent_client_protocol::schema::v2;

fn reply_with_v2(
    responder: Responder<InitializeResponse>,
) -> Result<(), agent_client_protocol::Error> {
    let response = v2::InitializeResponse::new(
        ProtocolVersion::V2,
        v2::Implementation::new("unit-v2-peer", "1"),
    );
    let value = serde_json::to_value(response)?;
    responder.erase_to_json().respond(value)
}

async fn v2_peer(
    transport: Channel,
    finished: tokio::sync::oneshot::Receiver<()>,
) -> Result<(), agent_client_protocol::Error> {
    agent_client_protocol::Builder::new(Agent)
        .without_acp_version_guard()
        .on_receive_request(
            async |_: InitializeRequest, responder, _| reply_with_v2(responder),
            agent_client_protocol::on_receive_request!(),
        )
        .connect_with(transport, async move |_| {
            let _ = finished.await;
            Ok(())
        })
        .await
}

async fn assert_v2_rejected(
    connection: &ConnectionTo<Agent>,
) -> Result<(), agent_client_protocol::Error> {
    let (events, mut received) = mpsc::channel(1);
    let error = initialize(connection, &events)
        .await
        .err()
        .ok_or_else(agent_client_protocol::Error::internal_error)?;
    assert_eq!(
        error.data,
        Some(serde_json::Value::String(
            "ACP protocol version is unsupported".into()
        ))
    );
    assert!(received.try_recv().is_err());
    Ok(())
}

#[test]
fn formal_v2_response_is_rejected_by_v1_initialize_boundary() -> TestResult {
    run_test(async {
        let (client_transport, server_transport) = Channel::duplex();
        let (done, finished) = tokio::sync::oneshot::channel();
        let server = tokio::spawn(v2_peer(server_transport, finished));
        /* WHY: SDKのwire guardと独立したinitialize自身の防御を正式V2型で検証する。 */
        agent_client_protocol::Builder::new(Client)
            .without_acp_version_guard()
            .connect_with(client_transport, async move |connection| {
                let result = assert_v2_rejected(&connection).await;
                let _ = done.send(());
                result
            })
            .await?;
        server.await??;
        Ok(())
    })
}
