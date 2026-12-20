use super::{AcpError, OllamaProvider, TestResult, fixture, join, request, run};

async fn receive_error((endpoint, task): (String, fixture::ServerTask)) -> TestResult<AcpError> {
    let provider = OllamaProvider::new(Some(endpoint), None)?;
    let mut events = Vec::new();
    let result = provider
        .execute_streaming_with_thinking(&request(), None, |event| {
            events.push(event);
            Ok(())
        })
        .await;
    join(task)?;
    assert!(events.is_empty());
    result.err().ok_or_else(|| "invalid stream accepted".into())
}

async fn receive_wrapper_error(
    (endpoint, task): (String, fixture::ServerTask),
) -> TestResult<AcpError> {
    let provider = OllamaProvider::new(Some(endpoint), None)?;
    let result = provider.execute_streaming(&request(), |_| Ok(())).await;
    join(task)?;
    result.err().ok_or_else(|| "invalid stream accepted".into())
}

#[test]
fn streaming_with_thinking_reports_chunk_transport_failure() -> TestResult {
    run(async {
        let error = receive_error(fixture::truncated_server("{}")?).await?;
        assert!(matches!(error, AcpError::Transport(_)));
        Ok(())
    })
}

#[test]
fn streaming_with_thinking_reports_newline_terminated_invalid_utf8() -> TestResult {
    run(async {
        let error = receive_error(fixture::invalid_utf8_server()?).await?;
        assert!(matches!(error, AcpError::Protocol(_)));
        Ok(())
    })
}

#[test]
fn streaming_wrapper_reports_connection_loss() -> TestResult {
    run(async {
        let error = receive_wrapper_error(fixture::truncated_server("{}")?).await?;
        assert!(matches!(error, AcpError::Transport(_)));
        Ok(())
    })
}

#[test]
fn streaming_wrapper_reports_invalid_utf8() -> TestResult {
    run(async {
        let error = receive_wrapper_error(fixture::invalid_utf8_server()?).await?;
        assert!(matches!(error, AcpError::Protocol(_)));
        Ok(())
    })
}
