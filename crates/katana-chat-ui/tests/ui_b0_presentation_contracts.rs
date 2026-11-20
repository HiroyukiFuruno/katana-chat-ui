#[path = "ui_b0_presentation_contracts/support.rs"]
mod ui_b0_support;

use katana_chat_ui::kuc::{ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeViewport};
use katana_chat_ui::{ChatSession, ChatUiSurface};
use katana_ui_core::render_model::{UiNode, UiTextWrapMode};
use katana_ui_core::theme::ThemeSnapshot;
use ui_b0_support::{find, paint, span_source};

type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;
const TITLE_ID: &str = "chat.chrome.title";
const INPUT_ID: &str = "chat.composer.input";
const DRAFT: &str = "保持する😀draft";
const PREEDIT: &str = "変換";
const INPUT_HEIGHT: u32 = 88;
const NORMAL: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(640, 900, 1.0);

#[test]
fn wrapped_title_uses_real_bold_glyphs_and_keeps_full_source() -> TestResult {
    let mut surface = surface();
    surface.chrome.title = "日本語の会話 title\n保持する見出し".into();
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, NORMAL)?;
    let title = find(frame.tree.root(), TITLE_ID)?;
    assert_title_information(title, &surface.chrome.title);
    let mut plain = title.props().text.clone();
    for span in &mut plain.spans {
        span.style.bold = false;
    }
    for theme in [ThemeSnapshot::light(), ThemeSnapshot::dark()] {
        let regular = title.clone().text(plain.clone());
        assert_ne!(paint(title, theme.clone()), paint(&regular, theme));
    }
    assert_frame_clipped(&frame);
    Ok(())
}

#[test]
fn narrow_short_composer_keeps_ime_cancel_and_input_bounds() -> TestResult {
    for viewport in [
        NORMAL,
        ChatUiRuntimeViewport::new(120, 201, 1.0),
        ChatUiRuntimeViewport::new(120, 201, 2.0),
        ChatUiRuntimeViewport::new(240, 201, 1.0),
        ChatUiRuntimeViewport::new(240, 201, 2.0),
    ] {
        for settings in [false, true] {
            let mut source = surface();
            source.chrome.title = "長い日本語の会話を折り返して保持".into();
            source.usage.account_label = "長いaccountの全文を保持する".into();
            if !settings {
                source.vendor_bar.controls.clear();
            }
            ui_b0_support::assert_ime_case(&source, viewport)?;
        }
    }
    Ok(())
}

fn surface() -> ChatUiSurface {
    let mut session = ChatSession::new();
    session.set_provider_configured("b0-contract");
    session.draft_mut().set_text(DRAFT);
    session.set_vendor_ui_state(
        katana_chat_ui::VendorUiState::for_vendor("claude-code")
            .with_models(vec!["model/raw".into()], "model/raw"),
    );
    ChatUiSurface::from_render_model(&session.render_model())
}

fn assert_frame_clipped(frame: &ChatUiRuntimeFrame) {
    for rect in frame
        .node_hits
        .iter()
        .map(|hit| hit.rect)
        .chain(frame.action_hits.iter().map(|hit| hit.rect))
    {
        assert!(rect.x + rect.width <= frame.rgba.width as usize);
        assert!(rect.y + rect.height <= frame.rgba.height as usize);
    }
}

fn assert_title_information(title: &UiNode, source: &str) {
    assert_eq!(title.props().label, source);
    assert_eq!(span_source(title), source);
    assert_eq!(title.props().text.wrap, UiTextWrapMode::Wrap);
    assert!(title.props().text.spans.iter().all(|span| span.style.bold));
}
