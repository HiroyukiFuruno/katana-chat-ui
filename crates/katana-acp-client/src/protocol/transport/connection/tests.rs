#[path = "event_assertions.rs"]
mod event_assertions;
#[path = "lifecycle.rs"]
mod lifecycle;
#[path = "process_failure.rs"]
mod process_failure;
#[path = "v2_rejection_tests.rs"]
mod v2_rejection;

use super::{initialize, start_session};
use crate::protocol::transport::{
    config_state::SessionConfigState,
    state::PendingPermissions,
    types::{AcpTransportCommand, AcpTransportEvent},
};
use agent_client_protocol::schema::ProtocolVersion;
use agent_client_protocol::v1::schema::{
    AgentCapabilities, InitializeRequest, InitializeResponse, NewSessionRequest,
    NewSessionResponse, PromptCapabilities, SessionConfigOption, SessionConfigSelectOption,
};
use agent_client_protocol::v1::{ConnectionTo, Responder};
use agent_client_protocol::{Agent, Channel, Client};
use std::path::PathBuf;
use tokio::sync::mpsc;

type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;
const EVENT_BUFFER: usize = 8;
type ExchangeResult = (
    Result<(), agent_client_protocol::Error>,
    Vec<AcpTransportEvent>,
);

#[derive(Clone, Copy)]
struct Settings {
    fail_initialize: bool,
    fail_session: bool,
    configured: bool,
}

fn run_test(future: impl std::future::Future<Output = TestResult>) -> TestResult {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?
        .block_on(future)
}

fn initialize_response(
    settings: Settings,
    request: InitializeRequest,
    responder: Responder<InitializeResponse>,
) -> Result<(), agent_client_protocol::Error> {
    assert_eq!(request.protocol_version, ProtocolVersion::V1);
    if settings.fail_initialize {
        return responder.respond_with_error(agent_client_protocol::Error::auth_required());
    }
    responder.respond(
        InitializeResponse::new(ProtocolVersion::V1).agent_capabilities(
            AgentCapabilities::new()
                .prompt_capabilities(PromptCapabilities::new().image(true).embedded_context(true)),
        ),
    )
}

fn session_response(
    settings: Settings,
    request: NewSessionRequest,
    responder: Responder<NewSessionResponse>,
) -> Result<(), agent_client_protocol::Error> {
    assert_eq!(request.cwd, PathBuf::from("/unit-workspace"));
    if settings.fail_session {
        return responder.respond_with_error(agent_client_protocol::Error::invalid_params());
    }
    let response = NewSessionResponse::new("unit-session");
    let response = if settings.configured {
        response.config_options(vec![SessionConfigOption::select(
            "model",
            "Model",
            "unit",
            vec![SessionConfigSelectOption::new("unit", "Unit")],
        )])
    } else {
        response
    };
    responder.respond(response)
}

async fn server(
    transport: Channel,
    finished: tokio::sync::oneshot::Receiver<()>,
    settings: Settings,
) -> Result<(), agent_client_protocol::Error> {
    Agent
        .v1()
        .on_receive_request(
            async move |request, responder, _| initialize_response(settings, request, responder),
            agent_client_protocol::on_receive_request!(),
        )
        .on_receive_request(
            async move |request, responder, _| session_response(settings, request, responder),
            agent_client_protocol::on_receive_request!(),
        )
        .connect_with(transport, async move |_| {
            let _ = finished.await;
            Ok(())
        })
        .await
}

async fn exchange(settings: Settings) -> TestResult<ExchangeResult> {
    let (client_transport, server_transport) = Channel::duplex();
    let (done, finished) = tokio::sync::oneshot::channel();
    let server = tokio::spawn(server(server_transport, finished, settings));
    let (commands, command_rx) = mpsc::channel(1);
    commands.send(AcpTransportCommand::Close).await?;
    let (events, mut received) = mpsc::channel(EVENT_BUFFER);
    let client = Client
        .v1()
        .connect_with(client_transport, async move |connection| {
            let result = start_session(
                connection,
                PathBuf::from("/unit-workspace"),
                command_rx,
                PendingPermissions::default(),
                SessionConfigState::default(),
                events,
            )
            .await;
            let _ = done.send(());
            result
        });
    let result = client.await;
    server.await??;
    let mut output = Vec::new();
    while let Some(event) = received.recv().await {
        output.push(event);
    }
    Ok((result, output))
}
