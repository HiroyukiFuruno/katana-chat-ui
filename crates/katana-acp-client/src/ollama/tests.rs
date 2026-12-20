const COMPLETION_PREFIX_LENGTH: usize = 3;

mod boundaries;
mod error_tests;
mod parser_tests;
mod request_tests;

use super::{request::OllamaChatRequestBuilder, stream::OllamaStreamDecoder, types::OllamaThink};
use crate::{AcpError, AiIntent, AiStreamEvent, ChatRole, ChatTurn};
use request_tests::request_with_history;
