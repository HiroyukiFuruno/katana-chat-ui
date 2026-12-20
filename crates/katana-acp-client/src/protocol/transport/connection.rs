mod callbacks;

#[cfg(test)]
mod tests;

#[cfg(test)]
mod stdio_tests;

use super::{
    commands,
    config_state::SessionConfigState,
    session_config::project_config_options,
    state::PendingPermissions,
    types::{AcpStdioTransportConfig, AcpTransportCommand, AcpTransportEvent},
};
use crate::{AcpError, protocol::AcpPromptCapabilities};
use agent_client_protocol::schema::ProtocolVersion;
use agent_client_protocol::v1::{
    ConnectionTo,
    schema::{InitializeRequest, NewSessionRequest},
};
use agent_client_protocol::{AcpAgent, AcpAgentConfig, Agent, Client};
use callbacks::ConnectionCallbacks;
use std::{collections::BTreeSet, path::PathBuf};
use tokio::sync::mpsc;

pub(super) async fn run(
    config: AcpStdioTransportConfig,
    commands: mpsc::Receiver<AcpTransportCommand>,
    events: mpsc::Sender<AcpTransportEvent>,
) {
    let result = connect(config, commands, events.clone()).await;
    if let Err(error) = result {
        let _ = events
            .send(AcpTransportEvent::TransportError {
                message: error.to_string(),
            })
            .await;
    }
    let _ = events.send(AcpTransportEvent::Closed).await;
}

async fn connect(
    config: AcpStdioTransportConfig,
    commands: mpsc::Receiver<AcpTransportCommand>,
    events: mpsc::Sender<AcpTransportEvent>,
) -> Result<(), AcpError> {
    let pending = PendingPermissions::default();
    let configs = SessionConfigState::default();
    let callbacks = ConnectionCallbacks::new(events.clone(), pending.clone(), configs.clone());
    let notification_callbacks = callbacks.clone();
    let agent = AcpAgent::new(
        AcpAgentConfig::new(config.command)
            .args(config.args)
            .envs(config.env),
    );
    Client
        .v1()
        .on_receive_notification(
            async move |notification, _| notification_callbacks.notification(notification).await,
            agent_client_protocol::on_receive_notification!(),
        )
        .on_receive_request(
            async move |request, responder, _| callbacks.permission(request, responder).await,
            agent_client_protocol::on_receive_request!(),
        )
        .connect_with(agent, move |connection: ConnectionTo<Agent>| {
            start_session(connection, config.cwd, commands, pending, configs, events)
        })
        .await
        .map_err(|error| AcpError::Transport(error.to_string()))
}

async fn start_session(
    connection: ConnectionTo<Agent>,
    cwd: PathBuf,
    commands: mpsc::Receiver<AcpTransportCommand>,
    pending: PendingPermissions,
    configs: SessionConfigState,
    events: mpsc::Sender<AcpTransportEvent>,
) -> Result<(), agent_client_protocol::Error> {
    let capabilities = initialize(&connection, &events).await?;
    let session = new_session(&connection, cwd, &configs, &events).await?;
    commands::command_loop(connection, commands, pending, capabilities, session, events).await
}

async fn initialize(
    connection: &ConnectionTo<Agent>,
    events: &mpsc::Sender<AcpTransportEvent>,
) -> Result<AcpPromptCapabilities, agent_client_protocol::Error> {
    let response = connection
        .send_request(InitializeRequest::new(ProtocolVersion::V1))
        .block_task()
        .await?;
    if response.protocol_version != ProtocolVersion::V1 {
        return Err(agent_client_protocol::Error::internal_error()
            .data("ACP protocol version is unsupported"));
    }
    let capabilities = AcpPromptCapabilities {
        image: response.agent_capabilities.prompt_capabilities.image,
        embedded_context: response
            .agent_capabilities
            .prompt_capabilities
            .embedded_context,
    };
    let _ = events
        .send(AcpTransportEvent::Initialized {
            protocol_version: response.protocol_version.to_string(),
            image: capabilities.image,
            embedded_context: capabilities.embedded_context,
        })
        .await;
    Ok(capabilities)
}

async fn new_session(
    connection: &ConnectionTo<Agent>,
    cwd: PathBuf,
    configs: &SessionConfigState,
    events: &mpsc::Sender<AcpTransportEvent>,
) -> Result<(String, SessionConfigState), agent_client_protocol::Error> {
    let response = connection
        .send_request(NewSessionRequest::new(cwd))
        .block_task()
        .await?;
    let config_options = response
        .config_options
        .map_or_else(Vec::new, project_config_options);
    let config_ids = config_options
        .iter()
        .map(|option| option.id.clone())
        .collect::<BTreeSet<_>>();
    let session_id = response.session_id.to_string();
    configs
        .publish(
            AcpTransportEvent::SessionStarted {
                session_id: session_id.clone(),
                config_ids: config_ids.iter().cloned().collect(),
                config_options,
            },
            events,
        )
        .await?;
    Ok((session_id, configs.clone()))
}

pub(super) fn validate_config(config: &AcpStdioTransportConfig) -> Result<(), AcpError> {
    if config.cwd.is_absolute() {
        Ok(())
    } else {
        Err(AcpError::Transport(
            "ACP session cwd must be absolute".to_string(),
        ))
    }
}
