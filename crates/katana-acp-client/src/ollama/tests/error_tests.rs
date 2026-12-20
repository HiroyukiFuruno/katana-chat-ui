use super::super::stream::OllamaStreamDecoder;
use super::parser_tests::append_event;
use crate::{AcpError, AiStreamEvent};

const FIRST_CHUNK: &[u8] = br#"
{"done":false}
{"message":{"role":"assistant","content":"","thinking":""}}
{"message":{"role":"assistant","thinking":"plan","content":"first"}}
"#;

#[test]
fn malformed_chunk_stops_after_completed_events_and_keeps_the_tail() -> Result<(), AcpError> {
    let mut pending = Vec::new();
    let mut events = Vec::new();
    let mut push = |event| {
        events.push(event);
        Ok(())
    };
    OllamaStreamDecoder::append_event(&mut pending, FIRST_CHUNK, &mut push)?;
    let malformed = OllamaStreamDecoder::append_event(&mut pending, b"\xff\ntrailing", &mut push);
    assert!(matches!(malformed, Err(AcpError::Protocol(_))));
    assert_eq!(pending, b"trailing");
    assert!(matches!(
        OllamaStreamDecoder::finish_event(&pending, &mut push),
        Err(AcpError::Protocol(_))
    ));
    let closed = OllamaStreamDecoder::finish_event(br#"{"error":"closed"}"#, &mut push);
    assert!(matches!(closed, Err(AcpError::Protocol(e)) if e == "closed"));
    assert_eq!(
        events,
        vec![
            AiStreamEvent::Thinking("plan".into()),
            AiStreamEvent::Content("first".into())
        ]
    );
    Ok(())
}

#[test]
fn stream_parser_rejects_invalid_utf8_and_incomplete_finish() {
    let mut pending = Vec::new();
    let mut events = Vec::new();
    let invalid = OllamaStreamDecoder::append_event(
        &mut pending,
        b"{\"message\":{\"content\":\"ok\"}}\xff\n",
        &mut |event| {
            events.push(event);
            Ok(())
        },
    );
    assert!(matches!(invalid, Err(AcpError::Protocol(_))));
    assert!(events.is_empty());

    let incomplete = OllamaStreamDecoder::finish_event(b"\xe6\xa4", &mut |_| Ok(()));
    assert!(matches!(incomplete, Err(AcpError::Protocol(_))));
}

#[test]
fn stream_parser_propagates_error_records_after_partial_content() {
    let mut pending = Vec::new();
    let mut events = Vec::new();
    assert!(append_event(&mut pending, &mut events, "partial", "").is_ok());
    let error = OllamaStreamDecoder::append_event(
        &mut pending,
        br#"{"error":"model stopped"}
"#,
        &mut |event| {
            events.push(event);
            Ok(())
        },
    );
    assert!(matches!(error, Err(AcpError::Protocol(message)) if message == "model stopped"));
    assert_eq!(events, vec![AiStreamEvent::Content("partial".to_string())]);
}
