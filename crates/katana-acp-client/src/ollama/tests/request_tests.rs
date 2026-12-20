use super::super::{
    request::OllamaChatRequestBuilder,
    types::{OllamaChatRequest, OllamaThink},
};
use super::COMPLETION_PREFIX_LENGTH;
use crate::{AiIntent, AiRequest, ChatRole, ChatTurn, DocumentContext};

#[test]
fn chat_request_builds_model_stream_and_thinking_effort() {
    let request = request_with_history();

    let chat = request_with_low_effort(&request);

    assert_eq!(chat.model, "gemma4:e4b");
    assert!(chat.stream);
    assert!(matches!(chat.think, Some(OllamaThink::Effort(value)) if value == "low"));
}

#[test]
fn chat_request_builds_system_context() {
    let request = request_with_history();

    let chat = request_with_low_effort(&request);

    assert_eq!(chat.messages.len(), 4);
    assert_eq!(chat.messages[0].role, "system");
    assert!(chat.messages[0].content.contains("System guardrail"));
    assert!(chat.messages[0].content.contains("selected document"));
}

#[test]
fn chat_request_builds_history_and_user_prompt() {
    let request = request_with_history();

    let chat = request_with_low_effort(&request);

    assert_eq!(chat.messages[1].role, "user");
    assert_eq!(chat.messages[2].role, "assistant");
    assert_eq!(chat.messages[3].content, "Summarize this");
}

#[test]
fn chat_request_maps_thinking_false_to_boolean() {
    let request = request_with_history();

    let chat = OllamaChatRequestBuilder::build(
        "llama3",
        &request,
        "context".to_string(),
        false,
        Some("false".to_string()),
    );

    assert!(!chat.stream);
    assert!(matches!(chat.think, Some(OllamaThink::Enabled(false))));
}

#[test]
fn chat_request_filters_system_history_from_regular_messages() {
    let request = request_with_history();

    let chat =
        OllamaChatRequestBuilder::build("llama3", &request, "context".to_string(), true, None);

    assert_eq!(
        chat.messages
            .iter()
            .filter(|message| message.role == "system")
            .count(),
        1
    );
}

pub(super) fn request_with_history() -> AiRequest {
    AiRequest {
        intent: AiIntent::Create,
        context: DocumentContext {
            uri: "file:///tmp/sample.md".to_string(),
            content: "# Sample".to_string(),
            cursor_offset: COMPLETION_PREFIX_LENGTH,
            diagnostics: vec!["missing title".to_string()],
        },
        prompt: "Summarize this".to_string(),
        history: vec![
            ChatTurn {
                role: ChatRole::System,
                content: "System guardrail".to_string(),
            },
            ChatTurn {
                role: ChatRole::User,
                content: "hello".to_string(),
            },
            ChatTurn {
                role: ChatRole::Assistant,
                content: "hi".to_string(),
            },
        ],
    }
}

fn request_with_low_effort(request: &AiRequest) -> OllamaChatRequest {
    OllamaChatRequestBuilder::build(
        "gemma4:e4b",
        request,
        "selected document".to_string(),
        true,
        Some("low".to_string()),
    )
}
