use super::metrics::{self, Observation};
use katana_chat_ui::kuc::{ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeViewport};
use katana_chat_ui::{ChatSession, ChatUiSurface, MessageRole, MessageStatus, ThinkingLog};
use katana_ui_core::render_model::{UiDimension, UiNode};
use std::{collections::HashSet, time::Instant};

pub(super) type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;
const LINE_COUNT: usize = 3000;
const VIEWPORT: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(240, 201, 1.0);

pub(super) fn run(rows: usize) -> TestResult {
    let started = Instant::now();
    let memory_before = metrics::memory()?;
    let label = format!("{}x", "\n".repeat(LINE_COUNT - 1));
    let source = source(rows, &label)?;
    let source_elapsed = started.elapsed().as_millis();
    assert_source(&source, rows, &label);
    let mut runtime = ChatUiRuntime::light(&source)?;
    let render_started = Instant::now();
    let frame = runtime.render(&source, VIEWPORT)?;
    let render_elapsed = render_started.elapsed().as_millis();
    let mut observation = Observation::default();
    visit(frame.tree.root(), &label, &mut observation);
    assert_eq!((observation.rows, observation.labels), (rows, rows));
    assert_frame(&frame);
    let timing = [
        source_elapsed,
        render_elapsed,
        started.elapsed().as_millis(),
    ];
    report(&frame, &observation, timing, memory_before)?;
    Ok(())
}

fn report(
    frame: &ChatUiRuntimeFrame,
    observation: &Observation,
    timing: [u128; 3],
    before: metrics::Memory,
) -> TestResult {
    metrics::emit(
        observation,
        document_y(frame)?,
        timing,
        before,
        metrics::memory()?,
    )
}

pub(super) fn document_y(frame: &ChatUiRuntimeFrame) -> TestResult<i64> {
    let scroll = find(frame.tree.root(), "chat.frame.scroll").ok_or("short flow missing")?;
    Ok(i64::from(frame.composer.text_surface.surface_bounds.y)
        + i64::from(scroll.props().scroll_area.offset_y))
}

fn source(rows: usize, label: &str) -> TestResult<ChatUiSurface> {
    let mut session = ChatSession::new();
    session.set_provider_configured("extent-probe");
    for _ in 0..rows {
        session.start_assistant_stream_with_thinking(
            "",
            ThinkingLog {
                label: label.to_owned(),
                entries: vec![],
                expanded: false,
                completed: false,
            },
        )?;
        session.finish_assistant_message()?;
    }
    let model = session.render_model();
    let surface = ChatUiSurface::from_render_model(&model);
    drop(model);
    drop(session);
    Ok(surface)
}

fn assert_source(source: &ChatUiSurface, rows: usize, label: &str) {
    assert_eq!(source.message_list.messages.len(), rows);
    let mut ids = HashSet::new();
    for message in &source.message_list.messages {
        assert!(ids.insert(message.id));
        assert_eq!(message.role, MessageRole::Assistant);
        assert_eq!(message.status, MessageStatus::Complete);
        assert!(message.body.is_empty() && message.blocks.is_empty());
        assert!(message.thinking.as_ref().is_some_and(|thinking| {
            thinking.label == label
                && thinking.entries.is_empty()
                && !thinking.expanded
                && thinking.completed
        }));
    }
}

fn visit(node: &UiNode, label: &str, observation: &mut Observation) {
    observation.nodes += 1;
    let id = node.id().as_str();
    if id.starts_with("chat.message.") && id.ends_with(".row") {
        assert!(matches!(node.props().common.height, UiDimension::Px(height) if height > 0));
        if let UiDimension::Px(height) = node.props().common.height {
            observation.row(height);
        }
    }
    if id.starts_with("chat.message.") && id.ends_with(".thinking") {
        assert_eq!(node.props().label, label);
        observation.labels += 1;
    }
    for child in node.children() {
        visit(child, label, observation);
    }
}

pub(super) fn assert_frame(frame: &ChatUiRuntimeFrame) {
    let input = frame.composer.bounds;
    assert_eq!(input.height, 88);
    assert!(input.y >= 0 && input.y.saturating_add_unsigned(input.height) <= 201);
    let hit = frame
        .node_hits
        .iter()
        .find(|hit| hit.node_id.as_str() == "chat.composer.input");
    assert!(hit.is_some_and(|hit| hit.rect.x as i32 == input.x
        && hit.rect.y as i32 == input.y
        && hit.rect.width as u32 == input.width
        && hit.rect.height as u32 == input.height));
    assert_eq!(frame.composer.text_surface.viewport_bounds, input);
    for hit in &frame.node_hits {
        assert!(hit.rect.x + hit.rect.width <= 240 && hit.rect.y + hit.rect.height <= 201);
    }
    for hit in &frame.action_hits {
        assert!(hit.rect.x + hit.rect.width <= 240 && hit.rect.y + hit.rect.height <= 201);
    }
}

pub(super) fn find<'a>(node: &'a UiNode, id: &str) -> Option<&'a UiNode> {
    if node.id().as_str() == id {
        return Some(node);
    }
    node.children().iter().find_map(|child| find(child, id))
}
