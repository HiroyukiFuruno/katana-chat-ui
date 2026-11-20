#![cfg(target_os = "linux")]

use katana_chat_ui::kuc::{
    ChatUiRuntime, ChatUiRuntimeError, ChatUiRuntimeFrame, ChatUiRuntimeViewport,
};
use katana_chat_ui::{ChatOutputKind, ChatSession, ChatUiSurface, CodeOutput};
use katana_ui_core::raster_host::{UiTreeCanvasRenderer, UiTreeRenderArea};
use katana_ui_core::theme::ThemeSnapshot;
use serde::Serialize;
use std::time::Instant;

#[path = "ui_document_extent_contracts/cases.rs"]
mod cases;
#[path = "ui_document_extent_contracts/metrics.rs"]
mod metrics;

#[test]
fn completed_thinking_one_row_has_bounded_public_extent() -> cases::TestResult {
    cases::run(1)
}

#[test]
fn completed_thinking_ten_rows_have_bounded_public_extent() -> cases::TestResult {
    cases::run(10)
}

#[test]
fn completed_thinking_hundred_rows_have_bounded_public_extent() -> cases::TestResult {
    cases::run(100)
}

#[test]
fn code_only_document_font_thousand_preserves_blank_lines() -> cases::TestResult {
    let observation = code_font_probe(1000.0)?;
    assert_eq!(observation.outcome.result_kind, "Ok");
    assert!(observation.outcome.actual_error.is_none());
    assert_eq!(observation.outcome.code_height, Some(4635));
    assert!(
        observation
            .outcome
            .input_document_y
            .is_some_and(|y| y > 4635)
    );
    Ok(())
}

#[test]
fn extreme_code_only_document_font_rejects_unrepresentable_layout() -> cases::TestResult {
    let observation = code_font_probe(500_000_000.0)?;
    assert!(matches!(observation.outcome.actual_error,
        Some(ChatUiRuntimeError::MissingMessageGeometry { message_id, component })
        if message_id == "chat.root" && component == "flow layout"));
    Ok(())
}

#[derive(Serialize)]
struct CodeOutcome {
    result_kind: &'static str,
    error: Option<String>,
    #[serde(skip)]
    actual_error: Option<ChatUiRuntimeError>,
    code_height: Option<usize>,
    input_document_y: Option<i64>,
}

#[derive(Serialize)]
struct CodeObservation {
    font_size: f32,
    code_bytes: usize,
    code_newlines: usize,
    #[serde(flatten)]
    outcome: CodeOutcome,
    elapsed_ms: u128,
    before: metrics::Memory,
    after: metrics::Memory,
}

fn code_font_probe(font_size: f32) -> cases::TestResult<CodeObservation> {
    let started = Instant::now();
    let before = metrics::memory()?;
    let surface = code_surface()?;
    let theme = code_theme(font_size)?;
    let mut runtime = ChatUiRuntime::new(theme.clone(), &surface)?;
    let outcome = code_outcome(
        runtime.render(&surface, ChatUiRuntimeViewport::new(240, 201, 1.0)),
        theme,
    )?;
    let observation = CodeObservation {
        font_size,
        code_bytes: 2,
        code_newlines: 2,
        outcome,
        elapsed_ms: started.elapsed().as_millis(),
        before,
        after: metrics::memory()?,
    };
    println!("KCU_CODE_FONT {}", serde_json::to_string(&observation)?);
    Ok(observation)
}

fn code_surface() -> cases::TestResult<ChatUiSurface> {
    let mut session = ChatSession::new();
    session.set_provider_configured("code-font-probe");
    let id = session.start_assistant_stream("")?;
    session.finish_assistant_message()?;
    session.add_output(id, ChatOutputKind::Code(CodeOutput::new(None, "\n\n")))?;
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    assert_eq!(surface.output_handoff.outputs.len(), 1);
    let ChatOutputKind::Code(code) = &surface.output_handoff.outputs[0].kind else {
        return Err("code output missing".into());
    };
    assert_eq!(code.code, "\n\n");
    assert!(code.code.chars().all(|character| character == '\n'));
    Ok(surface)
}

fn code_theme(size: f32) -> cases::TestResult<ThemeSnapshot> {
    assert!(size.is_finite() && size > 0.0);
    let mut theme = ThemeSnapshot::light();
    let code = theme.font("code").ok_or("code font missing")?.clone();
    let body = theme.font("body").ok_or("body font missing")?.clone();
    assert!(theme.font("document-code").is_none());
    theme.fonts.push(katana_ui_core::theme::FontToken {
        name: "document-code".to_owned(),
        size,
        ..code.clone()
    });
    assert_eq!(theme.font("code"), Some(&code));
    assert_eq!(theme.font("body"), Some(&body));
    Ok(theme)
}

fn code_outcome(
    result: Result<ChatUiRuntimeFrame, ChatUiRuntimeError>,
    theme: ThemeSnapshot,
) -> cases::TestResult<CodeOutcome> {
    match result {
        Ok(frame) => {
            cases::assert_frame(&frame);
            Ok(CodeOutcome {
                result_kind: "Ok",
                error: None,
                actual_error: None,
                code_height: Some(code_height(&frame, theme)?),
                input_document_y: Some(cases::document_y(&frame)?),
            })
        }
        Err(error) => Ok(CodeOutcome {
            result_kind: "Err",
            error: Some(format!("{error:?}")),
            actual_error: Some(error),
            code_height: None,
            input_document_y: None,
        }),
    }
}

fn code_height(frame: &ChatUiRuntimeFrame, theme: ThemeSnapshot) -> cases::TestResult<usize> {
    let body = cases::find(frame.tree.root(), "chat.output-handoff.output.0.body")
        .ok_or("code body missing")?;
    assert_eq!(body.props().label, "\n\n");
    assert_eq!(body.props().text.spans.len(), 1);
    assert_eq!(body.props().text.spans[0].text, "\n\n");
    assert_eq!(body.props().font_role, "code");
    let hits = UiTreeCanvasRenderer::new(theme).document_node_hit_rects(
        body,
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width: 208,
            height: usize::MAX,
            scroll_y: 0.0,
        },
    );
    hits.iter()
        .find(|hit| hit.node_id == *body.id())
        .map(|hit| hit.rect.height)
        .ok_or_else(|| "code document hit missing".into())
}
