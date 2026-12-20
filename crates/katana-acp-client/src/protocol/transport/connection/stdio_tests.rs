use super::super::{
    runtime::AcpStdioTransport,
    types::{AcpPermissionDecision, AcpTransportEvent},
};
use super::AcpStdioTransportConfig;
use crate::{AcpContentBlock, AcpTextContent};
use std::path::Path;
mod fixture;
use fixture::{TestResult, fixture, next, run, transcript};

async fn initialize(transport: &mut AcpStdioTransport) -> TestResult {
    assert!(matches!(
        next(transport).await?,
        AcpTransportEvent::Initialized {
            image: true,
            embedded_context: true,
            ..
        }
    ));
    assert!(
        matches!(next(transport).await?, AcpTransportEvent::SessionStarted { session_id, config_ids, .. } if session_id == "stdio-unit" && config_ids == ["model"])
    );
    Ok(())
}

async fn prompt(transport: &mut AcpStdioTransport) -> TestResult {
    transport
        .prompt(vec![AcpContentBlock::Text(AcpTextContent::new(
            "unit prompt",
        ))])
        .await?;
    let AcpTransportEvent::PermissionRequested {
        request_id,
        context,
        options,
        ..
    } = next(transport).await?
    else {
        return Err("missing unit permission event".into());
    };
    assert_eq!(context.tool_call_id, "unit-call");
    assert_eq!(options[0].option_id, "allow");
    transport
        .respond_permission(request_id, AcpPermissionDecision::Cancelled)
        .await?;
    assert!(
        matches!(next(transport).await?, AcpTransportEvent::PromptCompleted { session_id, stop_reason } if session_id == "stdio-unit" && stop_reason == "EndTurn")
    );
    Ok(())
}

async fn configure(transport: &mut AcpStdioTransport) -> TestResult {
    transport
        .set_config("model".into(), "unit-next".into())
        .await?;
    assert!(
        matches!(next(transport).await?, AcpTransportEvent::SessionConfigOptionsUpdated { config_options, .. } if config_options[0].current_value.as_deref() == Some("unit-next"))
    );
    assert!(
        matches!(next(transport).await?, AcpTransportEvent::ConfigUpdated { config_id } if config_id == "model")
    );
    Ok(())
}

async fn cancel_and_observe_process_exit(transport: &mut AcpStdioTransport) -> TestResult {
    transport.cancel().await?;
    assert!(
        matches!(next(transport).await?, AcpTransportEvent::SessionUpdate { session_id, .. } if session_id == "stdio-unit")
    );
    close_and_observe_event_end(transport).await
}

async fn close_and_observe_event_end(transport: &mut AcpStdioTransport) -> TestResult {
    transport.close().await?;
    assert_eq!(next(transport).await?, AcpTransportEvent::Closed);
    assert!(transport.recv().await.is_none());
    assert_closed_helper(transport).await?;
    Ok(())
}

async fn assert_closed_helper(transport: &mut AcpStdioTransport) -> TestResult {
    let error = next(transport)
        .await
        .err()
        .ok_or("closed helper must report an error")?;
    assert_eq!(error.to_string(), "unit event stream closed early");
    Ok(())
}

fn assert_success_trace(trace: &Path, expected_cwd: &Path) -> TestResult {
    let rows = transcript(trace)?;
    assert!(rows.iter().any(|row| row["fixture"] == "finished"));
    let session = rows
        .iter()
        .find(|row| row["method"] == "session/new")
        .ok_or("missing session request")?;
    assert_eq!(
        session["params"]["cwd"],
        expected_cwd.to_str().ok_or("non-UTF8 cwd")?
    );
    let methods: Vec<_> = rows
        .iter()
        .filter_map(|row| row["method"].as_str())
        .collect();
    assert_eq!(
        methods,
        [
            "initialize",
            "session/new",
            "session/prompt",
            "session/set_config_option",
            "session/cancel"
        ]
    );
    Ok(())
}

#[test]
fn stdio_unit_process_initializes_projects_config_prompts_cancels_and_exits() -> TestResult {
    run(async {
        let (config, trace) = fixture("success")?;
        let expected_cwd = config.cwd.clone();
        let mut transport = AcpStdioTransport::spawn(config)?;
        initialize(&mut transport).await?;
        prompt(&mut transport).await?;
        configure(&mut transport).await?;
        cancel_and_observe_process_exit(&mut transport).await?;
        assert_success_trace(&trace, &expected_cwd)
    })
}

async fn assert_rejected(mode: &str) -> TestResult {
    let (config, trace) = fixture(mode)?;
    let mut transport = AcpStdioTransport::spawn(config)?;
    observe_session_initialization(&mut transport, mode).await?;
    observe_error_and_close(&mut transport).await?;
    assert_rejected_trace(&trace, mode)
}

async fn observe_session_initialization(
    transport: &mut AcpStdioTransport,
    mode: &str,
) -> TestResult {
    if mode == "session-error" {
        assert!(matches!(
            next(transport).await?,
            AcpTransportEvent::Initialized { .. }
        ));
    }
    Ok(())
}

async fn observe_error_and_close(transport: &mut AcpStdioTransport) -> TestResult {
    assert!(
        matches!(next(transport).await?, AcpTransportEvent::TransportError { message } if !message.is_empty())
    );
    assert_eq!(next(transport).await?, AcpTransportEvent::Closed);
    assert!(transport.recv().await.is_none());
    Ok(())
}

fn assert_rejected_trace(trace: &Path, mode: &str) -> TestResult {
    let rows = transcript(trace)?;
    assert!(!rows.iter().any(|row| row["method"] == "session/prompt"));
    assert_eq!(
        rows.iter()
            .filter(|row| row["method"] == "session/new")
            .count(),
        usize::from(mode == "session-error")
    );
    Ok(())
}

#[test]
fn stdio_unit_rejections_report_error_and_close_without_prompting() -> TestResult {
    run(async {
        for mode in ["auth-error", "session-error", "wrong-version"] {
            assert_rejected(mode).await?;
        }
        Ok(())
    })
}
