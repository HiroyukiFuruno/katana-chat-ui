type TestResult = Result<(), Box<dyn std::error::Error>>;
use super::*;

#[test]
fn custom_thinking_value_is_preserved_as_an_opaque_effort() {
    let request = request_with_history();
    let result = OllamaChatRequestBuilder::build(
        "unit",
        &request,
        "context".into(),
        false,
        Some("custom-effort".into()),
    );
    assert!(matches!(result.think, Some(OllamaThink::Effort(value)) if value == "custom-effort"));
}

#[test]
fn intents_without_system_history_and_tool_history_keep_their_meaning() {
    for (intent, expected) in [
        (AiIntent::Modify, "Modify existing code."),
        (
            AiIntent::Autofix,
            "Automatically fix errors or diagnostics.",
        ),
    ] {
        assert_intent(intent, expected);
    }
}

#[test]
fn empty_stream_records_do_not_emit_and_invalid_json_is_rejected() -> TestResult {
    let mut events = Vec::new();
    OllamaStreamDecoder::append_event(&mut Vec::new(), b"\n{\"done\":true}\n", &mut |event| {
        events.push(event);
        Ok(())
    })?;
    OllamaStreamDecoder::finish_event(b"", &mut |event| {
        events.push(event);
        Ok(())
    })?;
    assert!(events.is_empty());
    assert!(matches!(
        OllamaStreamDecoder::finish_event(b"broken", &mut |_| Ok(())),
        Err(AcpError::Protocol(_))
    ));
    Ok(())
}

#[test]
fn thinking_callback_failure_is_returned_without_publishing_content() {
    let payload =
        b"{\"message\":{\"role\":\"assistant\",\"content\":\"answer\",\"thinking\":\"plan\"}}\n";
    let mut seen = Vec::new();
    let result = OllamaStreamDecoder::append_event(&mut Vec::new(), payload, &mut |event| {
        seen.push(event);
        Err(AcpError::Transport("stop".into()))
    });
    assert!(matches!(result, Err(AcpError::Transport(message)) if message == "stop"));
    assert_eq!(seen, [AiStreamEvent::Thinking("plan".into())]);
}

#[test]
fn content_only_decoder_ignores_thinking_records() -> TestResult {
    let mut chunks = Vec::new();
    OllamaStreamDecoder::append(
        &mut Vec::new(),
        b"{\"message\":{\"role\":\"assistant\",\"content\":\"\",\"thinking\":\"plan\"}}\n",
        &mut |chunk| {
            chunks.push(chunk);
            Ok(())
        },
    )?;
    assert!(chunks.is_empty());
    Ok(())
}

#[test]
fn event_stream_preserves_order_across_split_records_and_protocol_errors() -> TestResult {
    let mut pending = Vec::new();
    let mut events = Vec::new();
    {
        let mut emit = |event| {
            events.push(event);
            Ok(())
        };
        for chunk in split_records() {
            OllamaStreamDecoder::append_event(&mut pending, chunk, &mut emit)?;
        }
        let error = OllamaStreamDecoder::append_event(
            &mut pending,
            b"{\"error\":\"model stopped\"}\n",
            &mut emit,
        );
        assert!(matches!(error, Err(AcpError::Protocol(message)) if message == "model stopped"));
        assert!(pending.is_empty());
        OllamaStreamDecoder::finish_event(&pending, &mut emit)?;
        OllamaStreamDecoder::append_event(&mut pending, recovery_record(), &mut emit)?;
        OllamaStreamDecoder::finish_event(&pending, &mut emit)?;
    }
    assert_eq!(
        events,
        [
            AiStreamEvent::Content("first".into()),
            AiStreamEvent::Thinking("plan".into()),
            AiStreamEvent::Content("recovered".into()),
        ]
    );
    Ok(())
}

#[test]
fn content_only_stream_retains_answers_and_ignores_interleaved_thinking() -> TestResult {
    let mut pending = Vec::new();
    let mut chunks = Vec::new();
    {
        let mut emit = |chunk| {
            chunks.push(chunk);
            Ok(())
        };
        for chunk in split_records() {
            OllamaStreamDecoder::append(&mut pending, chunk, &mut emit)?;
        }
        OllamaStreamDecoder::append(&mut pending, b"\n", &mut emit)?;
    }
    assert!(pending.is_empty());
    assert_eq!(chunks, ["first"]);
    Ok(())
}

fn split_records() -> [&'static [u8]; 3] {
    [
        br#"{"message":{"role":"assistant","content":"fir"#,
        b"st\"}}\n",
        b"{\"message\":{\"role\":\"assistant\",\"content\":\"\",\"thinking\":\"plan\"}}\n\n{\"done\":true}\n",
    ]
}

fn recovery_record() -> &'static [u8] {
    br#"{"message":{"role":"assistant","content":"recovered"}}"#
}

fn assert_intent(intent: AiIntent, expected: &str) {
    let mut request = request_with_history();
    request.intent = intent;
    request.history = vec![ChatTurn {
        role: ChatRole::Tool,
        content: "tool result".into(),
    }];
    let result = OllamaChatRequestBuilder::build(
        "unit",
        &request,
        "context".into(),
        false,
        Some("true".into()),
    );
    assert!(result.messages[0].content.ends_with(expected));
    assert!(
        result.messages[0]
            .content
            .starts_with("Current Document Context:")
    );
    assert_eq!(result.messages[1].role, "tool");
    assert_eq!(result.messages[1].content, "tool result");
    assert!(matches!(result.think, Some(OllamaThink::Enabled(true))));
}
