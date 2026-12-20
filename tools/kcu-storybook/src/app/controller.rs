use super::{STORYBOOK_ATTACHMENT, StorybookApp};
use crate::error::{StorybookResult, capture_error, session_step};
use crate::scenario::{STORYBOOK_HISTORY_ID, provider_label, vendor_state};
use katana_chat_ui::{Attachment, CommandLaunchKind, HostActionKind};
use katana_chat_ui_egui::EguiChatController;

impl EguiChatController for StorybookApp {
    fn composer_text_mut(&mut self) -> &mut String {
        &mut self.session.draft_mut().text
    }

    fn attach(&mut self) {
        self.session.draft_mut().add_attachment(Attachment::text(
            STORYBOOK_ATTACHMENT,
            "# Storybook attachment\n\nprovider-free fixture",
        ));
    }

    fn submit(&mut self) -> StorybookResult<()> {
        self.submit_fixture_reply()
    }

    fn stop(&mut self) -> Result<(), String> {
        session_step(self.session.finish_assistant_message())
    }

    fn new_chat(&mut self) {
        let result = self.reset();
        capture_error(&mut self.error, result);
    }

    fn history(&mut self) {
        self.history_visible = !self.history_visible;
    }

    fn select_vendor(&mut self, vendor_id: String) {
        let result = (|| {
            self.session
                .set_provider_configured(provider_label(&vendor_id)?);
            self.session.set_vendor_ui_state(vendor_state(&vendor_id)?);
            Ok(())
        })();
        capture_error(&mut self.error, result);
    }

    fn select_control(&mut self, key: String, value: String) {
        let result = self.select_control_value(key, value);
        capture_error(&mut self.error, result);
    }

    fn remove_attachment(&mut self, index: usize) -> Result<(), String> {
        self.session
            .draft_mut()
            .remove_attachment(index)
            .map(|_| ())
            .ok_or_else(|| format!("missing Storybook attachment: {index}"))
    }

    fn select_history(&mut self, session_id: String) -> Result<(), String> {
        if session_id != STORYBOOK_HISTORY_ID {
            return Err(format!("unknown Storybook history: {session_id}"));
        }
        self.reset()
    }

    fn select_slash_command(
        &mut self,
        entry_id: String,
        _: CommandLaunchKind,
    ) -> Result<(), String> {
        Err(format!(
            "Storybook does not define slash command: {entry_id}"
        ))
    }

    fn output(&mut self, output_id: u64, _: HostActionKind) -> Result<(), String> {
        Err(format!(
            "Storybook does not define output action: {output_id}"
        ))
    }
}
