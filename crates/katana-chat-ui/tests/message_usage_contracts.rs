use katana_chat_ui::usage::AccountUsageDetails;
use katana_chat_ui::{
    AccountUsageSnapshot, AgentActivity, AgentActivityKind, ChatMessage, ChatSession,
    ChatUiSurface, ContextUsageSnapshot, MessageRole, MessageStatus, ThinkingLog, UsageStatus,
};

#[test]
fn thinking_chunks_skip_empty_and_initialize_empty_entry_lists() {
    let mut log = ThinkingLog::running("thinking", vec![]);
    log.append_chunk("");
    assert!(log.entries.is_empty());
    log.append_chunk("first");
    log.append_chunk(" second");
    assert_eq!(log.entries, ["first second"]);
    let mut message = ChatMessage::new(1, MessageRole::Assistant, "");
    message.append_thinking("Thinking", "one");
    message.append_thinking("unused", "two");
    message.finish_thinking();
    assert!(
        message
            .thinking
            .as_ref()
            .is_some_and(|thinking| thinking.completed
                && !thinking.expanded
                && thinking.entries == ["onetwo"])
    );
}

#[test]
fn role_and_activity_projection_covers_system_tool_and_agent_states() {
    let mut model = ChatSession::new().render_model();
    for role in [
        MessageRole::System,
        MessageRole::Tool,
        MessageRole::Assistant,
        MessageRole::User,
    ] {
        for kind in [
            AgentActivityKind::Editing,
            AgentActivityKind::Generating,
            AgentActivityKind::Reading,
            AgentActivityKind::Searching,
            AgentActivityKind::WebSearching,
            AgentActivityKind::Executing,
        ] {
            let message = ChatMessage::new(1, role, "")
                .with_status(MessageStatus::Sending)
                .with_activity(AgentActivity::new(kind));
            model.messages = vec![katana_chat_ui::MessageRenderModel::from_message(&message)];
            let surface = ChatUiSurface::from_render_model(&model);
            assert!(!surface.message_list.messages[0].role_label.is_empty());
            assert!(
                surface.message_list.messages[0]
                    .activity
                    .as_ref()
                    .is_some_and(|activity| !activity.label.is_empty())
            );
        }
    }
}

#[test]
fn usage_limits_handle_zero_overflow_and_all_threshold_edges() {
    assert_eq!(ContextUsageSnapshot::new(5, 0).percentage, 0);
    assert_eq!(ContextUsageSnapshot::new(u64::MAX, 1).percentage, 100);
    for (percentage, expected) in [
        (0, UsageStatus::Normal),
        (69, UsageStatus::Normal),
        (70, UsageStatus::Warning),
        (89, UsageStatus::Warning),
        (90, UsageStatus::Critical),
        (100, UsageStatus::Critical),
    ] {
        assert_eq!(UsageStatus::from_percentage(percentage), expected);
    }
    let details = AccountUsageDetails {
        auth_method: "fixture".into(),
        account_label: "account".into(),
        organization_label: String::new(),
        plan_label: "local".into(),
        quota_rows: vec![],
    };
    let available = AccountUsageSnapshot::available(details);
    assert!(available.is_available());
    assert_eq!(available.unavailable_reason(), "");
    let unavailable = AccountUsageSnapshot::unavailable("unknown quota");
    assert!(!unavailable.is_available());
    assert_eq!(unavailable.unavailable_reason(), "unknown quota");
}
