use katana_chat_ui::{
    AccountUsageSnapshot, ChatSession, ChatSessionError, ChatSettingsError, ChatSettingsReference,
    ChatSettingsRenderModel, ChatUiConfig, ChatUiOptions, ContextUsageSnapshot, SvgIcon,
    TextCatalog, VendorFactRegistry, VendorUiCapabilities, VendorUiProfile, VendorUiState,
};

#[test]
fn configuration_applies_options_and_rejects_empty_path_without_partial_mutation()
-> Result<(), Box<dyn std::error::Error>> {
    let mut session = configured_session()?;
    let invalid = ChatUiConfig {
        settings_path: "  ".into(),
        options: ChatUiOptions::default(),
    };
    assert_eq!(
        session.apply_config(invalid.clone()),
        Err(ChatSettingsError::EmptyPath)
    );
    assert!(ChatSession::with_config(invalid).is_err());
    assert!(ChatUiConfig::new(" ", ChatUiOptions::default()).is_err());
    assert_eq!(
        session.render_model().settings.reference.path,
        "custom.json"
    );
    assert!(session.render_model().ui_options.debug);
    Ok(())
}

fn configured_session() -> Result<ChatSession, ChatSettingsError> {
    let config = ChatUiConfig::new("custom.json", ChatUiOptions::new())?
        .with_options(ChatUiOptions::new().with_debug(true));
    ChatSession::with_config(config)
}

#[test]
fn configuration_projects_debug_options_and_closed_settings()
-> Result<(), Box<dyn std::error::Error>> {
    let mut session = configured_session()?;
    assert_eq!(
        session.render_model().settings.reference.path,
        "custom.json"
    );
    assert!(session.render_model().ui_options.debug);
    session.set_debug_enabled(false);
    assert!(!session.render_model().ui_options.debug);
    let closed = ChatSettingsRenderModel::closed(ChatSettingsReference::new("other.json")?);
    assert!(!closed.visible);
    assert!(closed.sections.is_empty());
    Ok(())
}

#[test]
fn session_customization_projects_settings_catalog_icons_usage_and_vendor_state() {
    let mut session = ChatSession::new();
    session.set_text_catalog(TextCatalog::english());
    session.set_account_usage(AccountUsageSnapshot::unavailable("offline"));
    session.set_context_usage(ContextUsageSnapshot::new(10, 100));
    session.override_icon(SvgIcon::new("send", "<svg id='custom'/>"));
    session.set_vendor_fact_registry(VendorFactRegistry::default());
    assert_initial_vendor_profile(&mut session);
    session.open_settings();
    assert!(session.render_model().settings.visible);
    session.toggle_settings();
    assert!(!session.render_model().settings.visible);
    session.open_settings();
    session.close_settings();
    let model = session.render_model();
    assert!(!model.settings.visible);
    assert_eq!(model.icons.send.svg, "<svg id='custom'/>");
    assert_eq!(model.context_usage.percentage, 10);
    assert_eq!(model.account_usage.unavailable_reason(), "offline");
    assert_runtime_vendor_override(&mut session);
}

fn assert_initial_vendor_profile(session: &mut ChatSession) {
    session.set_vendor_ui_capabilities(capabilities());
    assert_eq!(session.vendor_ui_state().active_vendor_id, "default");
    session.set_vendor_ui_profile(VendorUiProfile::new("custom", "Custom", capabilities()));
    assert_eq!(
        session.vendor_ui_state().selected_mode.as_deref(),
        Some("mode")
    );
    assert_eq!(
        session.vendor_ui_state().selected_permission.as_deref(),
        Some("ask")
    );
}

fn assert_runtime_vendor_override(session: &mut ChatSession) {
    let state = VendorUiState::for_vendor("custom")
        .with_permission_modes(vec!["allow".into()], "allow")
        .with_available_vendors(vec!["other".into()]);
    assert_eq!(state.available_vendor_ids, ["other", "custom"]);
    session.set_vendor_ui_state(state.clone());
    assert_eq!(session.vendor_ui_state(), &state);
    assert_eq!(VendorUiProfile::default().vendor_id, "default");
}

fn capabilities() -> VendorUiCapabilities {
    VendorUiCapabilities::default()
        .with_models(vec!["model".into()])
        .with_modes(vec!["mode".into()])
        .with_thinking_levels(vec!["high".into()])
        .with_permission_modes(vec!["ask".into()])
        .with_tool_approval()
        .with_web_search()
}

#[test]
fn rejected_submission_preserves_draft_and_localization_errors_are_explicit()
-> Result<(), Box<dyn std::error::Error>> {
    let mut session = ChatSession::new();
    assert_eq!(
        session.submit_draft(),
        Err(ChatSessionError::ProviderMissing)
    );
    session.set_provider_configured("fixture");
    assert_eq!(session.submit_draft(), Err(ChatSessionError::DraftEmpty));
    session.set_locale_code("ja")?;
    session.apply_text_override_json(r#"{"send_button":"実行"}"#)?;
    assert_eq!(session.render_model().texts.send_button, "実行");
    assert!(session.set_locale_code("invalid").is_err());
    assert!(session.apply_text_override_json("{").is_err());
    assert_eq!(session.render_model().texts.send_button, "実行");
    assert_eq!(session.draft().text, "");
    session.draft_mut().set_text("a user message");
    session.submit_draft()?;
    assert_eq!(
        session.append_assistant_chunk("orphan"),
        Err(ChatSessionError::StreamingMessageNotFound)
    );
    Ok(())
}
