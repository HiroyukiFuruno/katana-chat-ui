use super::*;
use agent_client_protocol::schema::v1::{
    AgentCapabilities, InitializeResponse, NewSessionResponse, PromptCapabilities,
    SessionConfigOption, SessionConfigSelectOption,
};
use agent_client_protocol::{Channel, Responder};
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
        .builder()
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
        .builder()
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

#[test]
fn initialized_session_projects_capabilities_config_and_close() -> TestResult {
    run_test(async {
        for configured in [false, true] {
            let (result, events) = exchange(Settings {
                fail_initialize: false,
                fail_session: false,
                configured,
            })
            .await?;
            result?;
            assert_session_events(&events, configured)?;
        }
        Ok(())
    })
}

#[test]
fn rejected_initialize_never_starts_session_and_session_error_preserves_initialize() -> TestResult {
    run_test(async {
        let (result, events) = exchange(Settings {
            fail_initialize: true,
            fail_session: false,
            configured: false,
        })
        .await?;
        assert!(result.is_err());
        assert!(events.is_empty());
        let (result, events) = exchange(Settings {
            fail_initialize: false,
            fail_session: true,
            configured: false,
        })
        .await?;
        assert!(result.is_err());
        assert!(matches!(
            events.as_slice(),
            [AcpTransportEvent::Initialized { .. }]
        ));
        Ok(())
    })
}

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

fn assert_session_events(events: &[AcpTransportEvent], configured: bool) -> TestResult {
    assert!(
        matches!(&events[0], AcpTransportEvent::Initialized { protocol_version, image: true, embedded_context: true } if protocol_version == "1")
    );
    let AcpTransportEvent::SessionStarted {
        session_id,
        config_ids,
        config_options,
    } = &events[1]
    else {
        return Err("missing session event".into());
    };
    assert_eq!(session_id, "unit-session");
    assert_eq!(config_ids.len(), usize::from(configured));
    assert_eq!(config_options.len(), usize::from(configured));
    if configured {
        assert_eq!(config_options[0].current_value.as_deref(), Some("unit"));
    }
    assert_eq!(events.len(), 2);
    Ok(())
}

#[path = "v2_rejection_tests.rs"]
mod v2_rejection;
