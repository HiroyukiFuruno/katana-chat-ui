use super::EguiChatController;
use katana_chat_ui::{ChatUiAction, CommandLaunchKind, HostActionKind};

#[derive(Default)]
struct MinimalController {
    draft: String,
    attached: bool,
}

impl EguiChatController for MinimalController {
    fn composer_text_mut(&mut self) -> &mut String {
        &mut self.draft
    }
    fn attach(&mut self) {
        self.attached = true;
    }
    fn submit(&mut self) -> Result<(), String> {
        Err("submit failed".into())
    }
    fn stop(&mut self) -> Result<(), String> {
        Err("stop failed".into())
    }
}

#[test]
fn required_callbacks_and_optional_noops_obey_the_controller_contract() {
    let mut controller = MinimalController {
        draft: "keep draft".into(),
        ..Default::default()
    };
    let actions = [
        ChatUiAction::Attach,
        ChatUiAction::NewChat,
        ChatUiAction::ToggleHistory,
        ChatUiAction::SelectVendor {
            vendor_id: "vendor".into(),
        },
        ChatUiAction::SelectVendorControl {
            key: "model".into(),
            value: "model-id".into(),
        },
    ];
    for action in actions {
        assert_eq!(controller.handle_action(action), Ok(()));
    }
    assert!(controller.attached);
    assert_eq!(controller.composer_text_mut(), "keep draft");
    assert_eq!(
        controller.handle_action(ChatUiAction::Submit),
        Err("submit failed".into())
    );
    assert_eq!(
        controller.handle_action(ChatUiAction::Stop),
        Err("stop failed".into())
    );
}

#[test]
fn unsupported_optional_actions_report_their_specific_errors() {
    let mut controller = MinimalController::default();
    let actions = [
        (
            ChatUiAction::RemoveAttachment { index: 2 },
            "host does not support removing attachments",
        ),
        (
            ChatUiAction::SelectHistory {
                session_id: "old".into(),
            },
            "host does not support restoring history",
        ),
    ];
    for (action, message) in actions {
        assert_eq!(controller.handle_action(action), Err(message.into()));
    }
    assert!(!controller.attached);
}

#[test]
fn unsupported_commands_outputs_and_permissions_report_their_specific_errors() {
    let mut controller = MinimalController::default();
    let actions = [
        (
            ChatUiAction::SelectSlashCommand {
                entry_id: "command".into(),
                kind: CommandLaunchKind::Command,
            },
            "host does not support slash commands",
        ),
        (
            ChatUiAction::Output {
                output_id: 42,
                kind: HostActionKind::UndoChange,
            },
            "host does not support output actions",
        ),
        (
            ChatUiAction::RespondPermission {
                request_id: 7,
                option_id: None,
            },
            "host does not support permission responses",
        ),
    ];
    for (action, message) in actions {
        assert_eq!(controller.handle_action(action), Err(message.into()));
    }
    assert!(!controller.attached);
}
