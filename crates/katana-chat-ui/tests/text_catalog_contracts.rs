use katana_chat_ui::{ChatLocale, ChatTextKey, ChatTextSet, TextCatalog, TextCatalogError};

const KEYS: [ChatTextKey; 26] = [
    ChatTextKey::ComposerPlaceholder,
    ChatTextKey::SendButton,
    ChatTextKey::StopButton,
    ChatTextKey::AttachButton,
    ChatTextKey::NewChatButton,
    ChatTextKey::HistoryButton,
    ChatTextKey::SettingsButton,
    ChatTextKey::VendorSelector,
    ChatTextKey::ModelSelector,
    ChatTextKey::ModeSelector,
    ChatTextKey::ThinkingSelector,
    ChatTextKey::ProcessingStatus,
    ChatTextKey::GeneratingStatus,
    ChatTextKey::EditingStatus,
    ChatTextKey::ReadingStatus,
    ChatTextKey::SearchingStatus,
    ChatTextKey::WebSearchingStatus,
    ChatTextKey::ExecutingStatus,
    ChatTextKey::PermissionModeSelector,
    ChatTextKey::UserRole,
    ChatTextKey::AssistantRole,
    ChatTextKey::ToolRole,
    ChatTextKey::SystemRole,
    ChatTextKey::EndpointLabel,
    ChatTextKey::OutputHandoff,
    ChatTextKey::RemoveAttachmentButton,
];

#[test]
fn every_supported_locale_resolves_all_builtin_labels() -> Result<(), TextCatalogError> {
    for locale in ChatLocale::SUPPORTED {
        let catalog = TextCatalog::for_locale_code(locale.code())?;
        assert_eq!(catalog.locale(), locale);
        for key in KEYS {
            assert!(
                !catalog.resolve(key).trim().is_empty(),
                "{locale:?}/{key:?}"
            );
        }
    }
    assert!(
        matches!(ChatLocale::from_code("xx"), Err(TextCatalogError::UnsupportedLocale(code)) if code == "xx")
    );
    Ok(())
}

#[test]
fn override_roundtrip_and_merge_preserve_every_requested_label()
-> Result<(), Box<dyn std::error::Error>> {
    let mut catalog = TextCatalog::english();
    for (index, key) in KEYS.into_iter().enumerate() {
        catalog = catalog.with_text(key, format!("custom-{index}"));
    }
    let serialized = serde_json::to_value(&catalog)?;
    let overrides = serde_json::to_string(&serialized["overrides"])?;
    let mut merged = TextCatalog::for_locale(ChatLocale::It).with_override_json(&overrides)?;
    merged.apply_override_json(r#"{"send_button":"replaced"}"#)?;
    for (index, key) in KEYS.into_iter().enumerate() {
        let expected = if key == ChatTextKey::SendButton {
            "replaced".to_string()
        } else {
            format!("custom-{index}")
        };
        assert_eq!(merged.resolve(key), expected);
    }
    assert_eq!(ChatTextSet::from_catalog(&merged).locale, "it");
    Ok(())
}
