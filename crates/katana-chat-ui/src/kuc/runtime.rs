mod composer;
mod input;
mod render;
mod state;
mod types;

pub use state::ChatUiRuntime;
pub use types::{
    ChatUiRuntimeClipboard, ChatUiRuntimeCompositionPhase, ChatUiRuntimeEffect, ChatUiRuntimeError,
    ChatUiRuntimeFrame, ChatUiRuntimeInput, ChatUiRuntimeKey, ChatUiRuntimeRgba,
    ChatUiRuntimeViewport,
};

#[cfg(test)]
#[path = "runtime/tests.rs"]
mod tests;
