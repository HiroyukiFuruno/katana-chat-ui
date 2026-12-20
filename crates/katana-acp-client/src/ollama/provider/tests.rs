mod fixture;
mod stream_error_tests;
use super::*;
use fixture::{TestResult, join, request, run, server};

#[test]
fn incomplete_http_stream_is_transport_error_and_invalid_final_json_is_protocol_error() -> TestResult
{
    run(async {
        let (endpoint, task) = fixture::truncated_server("{}")?;
        let provider = OllamaProvider::new(Some(endpoint), None)?;
        assert!(matches!(
            provider.execute_streaming(&request(), |_| Ok(())).await,
            Err(AcpError::Transport(_))
        ));
        join(task)?;
        let (endpoint, task) = server("200 OK", "incomplete-json")?;
        let provider = OllamaProvider::new(Some(endpoint), None)?;
        assert!(matches!(
            provider.execute_streaming(&request(), |_| Ok(())).await,
            Err(AcpError::Protocol(_))
        ));
        join(task)?;
        Ok(())
    })
}

#[test]
fn identity_and_capability_are_provider_specific() -> TestResult {
    let provider = OllamaProvider::new(None, None)?;
    assert_eq!(provider.id(), "ollama");
    assert_eq!(provider.display_name(), "Ollama");
    assert_eq!(provider.capabilities()[0].id, "chat");
    Ok(())
}

#[test]
fn model_discovery_preserves_server_names_and_handles_empty_list() -> TestResult {
    run(async {
        for body in [
            r#"{"models":[{"name":"unit-a"},{"name":"unit-b"}]}"#,
            r#"{"models":[]}"#,
        ] {
            let (endpoint, task) = server("200 OK", body)?;
            let provider = OllamaProvider::new(Some(endpoint), None)?;
            let models = provider.list_models().await?;
            assert_eq!(models.len(), if body.contains("unit-a") { 2 } else { 0 });
            if let Some(model) = models.first() {
                assert_eq!((&*model.id, &*model.name), ("unit-a", "unit-a"));
            }
            assert!(join(task)?.starts_with("GET /api/tags HTTP/1.1"));
        }
        Ok(())
    })
}

#[test]
fn availability_distinguishes_http_failure_and_transport_failure() -> TestResult {
    run(async {
        for (status, expected) in [("200 OK", true), ("503 Unavailable", false)] {
            let (endpoint, task) = server(status, "{}")?;
            assert_eq!(
                OllamaProvider::new(Some(endpoint), None)?
                    .is_available()
                    .await,
                expected
            );
            join(task)?;
        }
        assert!(
            !OllamaProvider::new(Some(":invalid".into()), None)?
                .is_available()
                .await
        );
        Ok(())
    })
}

#[test]
fn execute_encodes_model_context_and_non_streaming_request() -> TestResult {
    run(async {
        let (endpoint, task) = server(
            "200 OK",
            r#"{"message":{"role":"assistant","content":"answer"}}"#,
        )?;
        let provider = OllamaProvider::new(Some(endpoint), Some("unit-model".into()))?;
        assert_eq!(provider.execute(&request()).await?.content, "answer");
        let raw = join(task)?;
        assert!(raw.starts_with("POST /api/chat HTTP/1.1"));
        let body: serde_json::Value = serde_json::from_str(
            raw.split_once("\r\n\r\n")
                .ok_or("missing HTTP request body")?
                .1,
        )?;
        assert_eq!(body["model"], "unit-model");
        assert_eq!(body["stream"], false);
        assert!(
            body["messages"][0]["content"]
                .as_str()
                .ok_or("missing context string")?
                .contains("file:///unit.rs")
        );
        Ok(())
    })
}

#[test]
fn streaming_routes_thinking_and_finishes_trailing_content() -> TestResult {
    run(async {
        let body = "{\"message\":{\"role\":\"assistant\",\"content\":\"\",\"thinking\":\"plan\"}}\n{\"message\":{\"role\":\"assistant\",\"content\":\"answer\"}}";
        let (endpoint, task) = server("200 OK", body)?;
        let provider = OllamaProvider::new(Some(endpoint), None)?;
        let mut events = Vec::new();
        provider
            .execute_streaming_with_thinking(&request(), Some("low".into()), |event| {
                events.push(event);
                Ok(())
            })
            .await?;
        assert_eq!(
            events,
            [
                AiStreamEvent::Thinking("plan".into()),
                AiStreamEvent::Content("answer".into())
            ]
        );
        let raw = join(task)?;
        assert!(raw.contains("\"stream\":true"));
        assert!(raw.contains("\"think\":\"low\""));
        Ok(())
    })
}

#[test]
fn streaming_wrapper_discards_thinking_and_propagates_callback_failure() -> TestResult {
    run(async {
        let body = "{\"message\":{\"role\":\"assistant\",\"content\":\"\",\"thinking\":\"plan\"}}\n{\"message\":{\"role\":\"assistant\",\"content\":\"answer\"}}\n";
        let (endpoint, task) = server("200 OK", body)?;
        let mut chunks = Vec::new();
        let result = OllamaProvider::new(Some(endpoint), None)?
            .execute_streaming(&request(), |chunk| {
                chunks.push(chunk);
                Err(AcpError::Protocol("consumer stopped".into()))
            })
            .await;
        assert!(
            matches!(result, Err(AcpError::Protocol(message)) if message == "consumer stopped")
        );
        assert_eq!(chunks, ["answer"]);
        join(task)?;
        Ok(())
    })
}

#[test]
fn http_json_and_transport_failures_keep_their_error_category() -> TestResult {
    run(async {
        for (status, body) in [("503 Unavailable", "{}"), ("200 OK", "invalid json")] {
            check_http_failure(status, body).await?;
        }
        let provider = OllamaProvider::new(Some(":invalid".into()), None)?;
        assert!(matches!(
            provider.list_models().await,
            Err(AcpError::Transport(_))
        ));
        assert!(matches!(
            provider.execute(&request()).await,
            Err(AcpError::Transport(_))
        ));
        Ok(())
    })
}

async fn check_http_failure(status: &str, body: &str) -> TestResult {
    let (endpoint, task) = server(status, body)?;
    assert!(matches!(
        OllamaProvider::new(Some(endpoint), None)?
            .list_models()
            .await,
        Err(AcpError::Protocol(_))
    ));
    join(task)?;
    let (endpoint, task) = server(status, body)?;
    assert!(matches!(
        OllamaProvider::new(Some(endpoint), None)?
            .execute(&request())
            .await,
        Err(AcpError::Protocol(_))
    ));
    join(task)?;
    Ok(())
}
