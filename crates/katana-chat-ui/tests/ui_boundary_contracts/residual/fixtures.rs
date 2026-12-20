use super::residual_helpers::TestResult;
use katana_chat_ui::{
    ChatOutputKind, ChatSession, ChatUiHistorySessionSurface, ChatUiOutputSurface,
    ChatUiPermissionOptionSurface, ChatUiPermissionRequestSurface, ChatUiSurface, HostActionIntent,
    HostActionKind, OutputStatus, TextOutput, ThinkingLog, VendorOption,
};

pub(super) fn thinking() -> TestResult<ChatUiSurface> {
    let mut session = ChatSession::new();
    session.set_provider_configured("fixture");
    session.start_assistant_stream_with_thinking(
        "visible body",
        ThinkingLog::running("思考 raw", vec!["entry 日本語🦀".into()]),
    )?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

pub(super) fn history() -> TestResult<ChatUiSurface> {
    let mut source = thinking()?;
    source.history_panel.visible = true;
    source.history_panel.sessions = (0..3)
        .map(|index| ChatUiHistorySessionSurface {
            session_id: format!("raw-session/{index} 日本語"),
            title: format!("履歴 {index}"),
            provider_id: "fixture".into(),
            provider_label: "表示名".into(),
            updated_at_label: "時刻".into(),
            preview: format!("preview {index} raw"),
        })
        .collect();
    Ok(source)
}

pub(super) fn output() -> ChatUiOutputSurface {
    ChatUiOutputSurface {
        id: 9,
        source_message_id: 1,
        kind: ChatOutputKind::Text(TextOutput::new("handoff raw 日本語🦀")),
        status: OutputStatus::PendingHost,
        actions: vec![HostActionIntent::new(9, HostActionKind::Copy)],
    }
}

pub(super) fn permission() -> ChatUiPermissionRequestSurface {
    ChatUiPermissionRequestSurface {
        request_id: 7,
        tool_call_id: None,
        title: Some("実行要求 raw".into()),
        details: vec!["tool payload".into()],
        options: vec![ChatUiPermissionOptionSurface {
            id: "allow/raw".into(),
            label: "許可".into(),
        }],
    }
}

pub(super) fn advertised_options() -> ChatUiSurface {
    let mut source = super::helpers::surface();
    source
        .vendor_bar
        .vendor_options
        .extend((0..24).map(|index| {
            VendorOption::new(
                format!("advertised-vendor-{index}"),
                format!("公開候補 {index} 日本語"),
            )
        }));
    source
}
