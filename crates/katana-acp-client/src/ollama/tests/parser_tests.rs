use super::super::{OllamaProvider, stream::OllamaStreamDecoder};
use crate::{AcpError, AiStreamEvent};

#[test]
fn test_endpoint_normalization() -> Result<(), AcpError> {
    let default_provider = OllamaProvider::new(None, None)?;
    assert_eq!(default_provider.endpoint, "http://localhost:11434");

    let custom_provider = OllamaProvider::new(Some("http://127.0.0.1:11434/".to_string()), None)?;
    assert_eq!(custom_provider.endpoint, "http://127.0.0.1:11434");
    Ok(())
}

#[test]
fn stream_parser_emits_each_message_content_chunk() -> Result<(), AcpError> {
    let mut pending = Vec::new();
    let mut chunks = Vec::new();

    OllamaStreamDecoder::append(
        &mut pending,
        br#"{"message":{"role":"assistant","content":"Hel"}}"#,
        &mut |chunk| {
            chunks.push(chunk);
            Ok(())
        },
    )?;
    OllamaStreamDecoder::append(
        &mut pending,
        b"\n{\"message\":{\"role\":\"assistant\",\"content\":\"lo\"}}\n{\"done\":true}\n",
        &mut |chunk| {
            chunks.push(chunk);
            Ok(())
        },
    )?;

    assert_eq!(chunks, vec!["Hel".to_string(), "lo".to_string()]);
    assert!(pending.is_empty());
    Ok(())
}

#[test]
fn stream_parser_emits_thinking_and_content_separately() -> Result<(), AcpError> {
    let mut pending = Vec::new();
    let mut events = Vec::new();

    append_event(&mut pending, &mut events, "", "検討")?;
    append_event(&mut pending, &mut events, "結果", "")?;

    assert_eq!(
        events,
        vec![
            AiStreamEvent::Thinking("検討".to_string()),
            AiStreamEvent::Content("結果".to_string())
        ]
    );
    Ok(())
}

#[test]
fn stream_parser_handles_utf8_split_at_every_byte() -> Result<(), AcpError> {
    let payload = "{\"message\":{\"role\":\"assistant\",\"content\":\"検討😀\"}}\n".as_bytes();
    let mut pending = Vec::new();
    let mut chunks = Vec::new();
    for byte in payload {
        OllamaStreamDecoder::append(&mut pending, std::slice::from_ref(byte), &mut |chunk| {
            chunks.push(chunk);
            Ok(())
        })?;
    }
    assert_eq!(chunks, vec!["検討😀".to_string()]);
    assert!(pending.is_empty());
    Ok(())
}

#[test]
fn stream_parser_handles_multiple_lines_and_trailing_line() -> Result<(), AcpError> {
    let mut pending = Vec::new();
    let mut chunks = Vec::new();
    OllamaStreamDecoder::append(
        &mut pending,
        b"{\"message\":{\"role\":\"assistant\",\"content\":\"one\"}}\n{\"message\":{\"role\":\"assistant\",\"content\":\"two\"}}",
        &mut |chunk| {
            chunks.push(chunk);
            Ok(())
        },
    )?;
    assert_eq!(chunks, vec!["one".to_string()]);
    OllamaStreamDecoder::finish_event(&pending, &mut |event| {
        if let AiStreamEvent::Content(content) = event {
            chunks.push(content);
        }
        Ok(())
    })?;
    assert_eq!(chunks, vec!["one".to_string(), "two".to_string()]);
    Ok(())
}

pub(super) fn append_event(
    pending: &mut Vec<u8>,
    events: &mut Vec<AiStreamEvent>,
    content: &str,
    thinking: &str,
) -> Result<(), AcpError> {
    let event_json = format!(
        "{{\"message\":{{\"role\":\"assistant\",\"content\":\"{content}\",\"thinking\":\"{thinking}\"}}}}\n"
    );
    OllamaStreamDecoder::append_event(pending, event_json.as_bytes(), &mut |event| {
        events.push(event);
        Ok(())
    })
}
