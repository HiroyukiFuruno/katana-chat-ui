use katana_chat_ui::ChatSessionError;

pub(crate) type StorybookResult<T> = Result<T, String>;

pub(crate) fn session_step<T>(result: Result<T, ChatSessionError>) -> StorybookResult<T> {
    result.map_err(|error| error.to_string())
}

pub(crate) fn capture_error(slot: &mut Option<String>, result: StorybookResult<()>) {
    *slot = result.err();
}
