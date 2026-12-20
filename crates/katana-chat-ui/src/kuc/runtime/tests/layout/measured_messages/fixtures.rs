use crate::ChatSession;
use crate::{ChatUiHistorySessionSurface, ChatUiSurface};

pub(super) fn long_wrapped_history_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
    let mut surface = surface_with_history(&long_storybook_surface()?, 20);
    for (index, session) in surface.history_panel.sessions.iter_mut().enumerate() {
        session.title = format!("Short history {index}");
        session.provider_label = "fixture".to_string();
        session.updated_at_label = "now".to_string();
        session.preview = format!("Preview {index}");
    }
    for index in [0, 19] {
        let session = &mut surface.history_panel.sessions[index];
        session.title = format!(
            "Long wrapped history title {index} that takes multiple lines in a narrow viewport"
        );
        session.provider_label = "A long provider label for wrapped metadata".to_string();
        session.updated_at_label = "updated in the long fixture timestamp".to_string();
        session.preview =
            "A long preview that must remain clickable at the bottom of the row".to_string();
    }
    Ok(surface)
}

pub(super) fn surface_with_history(surface: &ChatUiSurface, session_count: usize) -> ChatUiSurface {
    let mut surface = surface.clone();
    surface.history_panel.visible = true;
    surface.history_panel.sessions = (0..session_count)
        .map(|index| ChatUiHistorySessionSurface {
            session_id: format!("storybook-history-{index}"),
            title: format!("KCU Storybook reference {index}"),
            provider_id: surface.vendor_bar.active_vendor_id.clone(),
            provider_label: surface.vendor_bar.active_vendor_label.clone(),
            updated_at_label: "fixture".to_string(),
            preview: "KUC 共通 runtime の基準会話".to_string(),
        })
        .collect();
    surface
}

pub(super) fn storybook_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
    let mut session = ChatSession::new();
    session.set_title("KCU Storybook");
    session.set_provider_configured("Storybook fixture");
    session
        .draft_mut()
        .set_text("KCU Storybook では何を確認できますか？");
    session.submit_draft()?;
    session.start_assistant_stream("# KCU Storybook\n\n共通 runtime を通る対話確認面です。")?;
    session.finish_assistant_message()?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

pub(super) fn long_storybook_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>> {
    let paragraphs = (0..72)
        .map(|index| {
            format!(
                "## Storybook section {index}\n\nThis long deterministic Storybook fixture keeps history below the visible thread until the user scrolls."
            )
        })
        .collect::<Vec<_>>()
        .join("\n\n");
    let mut session = ChatSession::new();
    session.set_title("KCU Storybook");
    session.set_provider_configured("Storybook fixture");
    session.start_assistant_stream(format!("# Long Storybook conversation\n\n{paragraphs}"))?;
    session.finish_assistant_message()?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}

pub(super) fn narrow_japanese_markdown_surface() -> Result<ChatUiSurface, Box<dyn std::error::Error>>
{
    let mut session = ChatSession::new();
    session.set_provider_configured("Storybook fixture");
    session
        .draft_mut()
        .set_text("日本語の長い依頼です。表示幅が狭い場合にも本文のすべての行を確認できますか？");
    session.submit_draft()?;
    session.start_assistant_stream(
        "# 日本語の回答\n\n本文を複数行で表示します。\n\n## 次の見出し\n\nこちらも折り返される長い説明です。",
    )?;
    session.finish_assistant_message()?;
    Ok(ChatUiSurface::from_render_model(&session.render_model()))
}
