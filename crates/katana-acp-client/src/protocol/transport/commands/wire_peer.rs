use super::wire::WireServerState;
use super::{
    AcpTransportEvent, Agent, Arc, CancelNotification, Channel, Client, ConnectionTo, Ordering,
    Responder, SetSessionConfigOptionRequest, SetSessionConfigOptionResponse,
    confirmed_model_response_for,
};

fn model_id(
    option: agent_client_protocol::v1::schema::SessionConfigOptionValue,
) -> Result<String, agent_client_protocol::Error> {
    let agent_client_protocol::v1::schema::SessionConfigOptionValue::ValueId { value } = option
    else {
        return Err(agent_client_protocol::Error::invalid_params());
    };
    Ok(value.to_string())
}

#[test]
fn model_peer_rejects_boolean_instead_of_confirming_a_string_model() {
    use agent_client_protocol::v1::schema::SessionConfigOptionValue;
    assert!(model_id(SessionConfigOptionValue::Boolean { value: false }).is_err());
}

async fn handle_config_request(
    request: SetSessionConfigOptionRequest,
    responder: Responder<SetSessionConfigOptionResponse>,
    connection: ConnectionTo<Client>,
    state: WireServerState,
) -> Result<(), agent_client_protocol::Error> {
    let value = model_id(request.value)?;
    let index = state.seen.fetch_add(1, Ordering::SeqCst);
    let first_received = Arc::clone(&state.first_received);
    let second_received = Arc::clone(&state.second_received);
    let release_first = Arc::clone(&state.release_first);
    connection.spawn(async move {
        if index == 0 {
            let _ = first_received.try_send(());
            release_first.notified().await;
        } else {
            let _ = second_received.try_send(());
        }
        responder.respond(confirmed_model_response_for(value))
    })
}

pub(super) async fn run_wire_server(
    transport: Channel,
    state: WireServerState,
    cancel_received: tokio::sync::mpsc::Sender<()>,
    done: tokio::sync::oneshot::Receiver<()>,
) -> Result<(), agent_client_protocol::Error> {
    Agent
        .v1()
        .on_receive_notification(
            async move |_notification: CancelNotification, _connection| {
                let _ = cancel_received.try_send(());
                Ok(())
            },
            agent_client_protocol::on_receive_notification!(),
        )
        .on_receive_request(
            async move |request: SetSessionConfigOptionRequest,
                        responder: Responder<SetSessionConfigOptionResponse>,
                        connection| {
                handle_config_request(request, responder, connection, state.clone()).await
            },
            agent_client_protocol::on_receive_request!(),
        )
        .connect_with(transport, async move |_| {
            let _ = done.await;
            Ok(())
        })
        .await
}

pub(super) async fn run_wire_client(
    transport: Channel,
    command_rx: tokio::sync::mpsc::Receiver<crate::protocol::transport::types::AcpTransportCommand>,
    configs: super::super::super::config_state::SessionConfigState,
    events: tokio::sync::mpsc::Sender<AcpTransportEvent>,
) -> Result<(), agent_client_protocol::Error> {
    let pending = super::super::super::state::PendingPermissions::default();
    let capabilities = crate::protocol::AcpPromptCapabilities {
        image: false,
        embedded_context: false,
    };
    Client
        .v1()
        .connect_with(transport, async move |connection: ConnectionTo<Agent>| {
            super::super::command_loop(
                connection,
                command_rx,
                pending,
                capabilities,
                ("session-1".into(), configs),
                events,
            )
            .await
        })
        .await
}
