use crate::{ChatSession, ChatUiMessageSurface, ChatUiSurface};
use katana_ui_core::render_model::{UiDimension, UiNode, UiNodeKind, UiTextProps};

mod copy;
mod raster;

const WIDTH: u16 = 88;
const MINIMUM_ROW_HEIGHT: u16 = 44;
const BODY: &str = "source 日本語\n\n```rust\nfn main() {}\n```\n";

fn surface() -> Result<ChatUiMessageSurface, Box<dyn std::error::Error>> {
    let mut session = ChatSession::new();
    session.set_provider_configured("fixture");
    session.start_assistant_stream(BODY)?;
    let surface = ChatUiSurface::from_render_model(&session.render_model());
    Ok(surface
        .message_list
        .messages
        .first()
        .ok_or("message missing")?
        .clone())
}

#[test]
fn missing_row_measurements_preserve_message_identity_body_and_minimum_height()
-> Result<(), Box<dyn std::error::Error>> {
    let messages = [surface()?];
    let original = serde_json::to_vec(&messages)?;
    let heights = super::minimum_message_heights(&messages, WIDTH);
    let fallback = super::thread_for_width(&messages, WIDTH, &[])?;
    let measured = super::thread_for_width(&messages, WIDTH, &heights)?;
    assert_eq!(fallback.children().len(), 1);
    let row = &fallback.children()[0];
    assert_eq!(
        row.id().as_str(),
        format!("chat.message.{}.row", messages[0].id)
    );
    assert_eq!(row.props().common.height, UiDimension::px(heights[0]));
    let body = body_projection(&fallback)?;
    assert_eq!(body, body_projection(&measured)?);
    assert!(body.iter().any(|node| node.label.contains("source 日本語")));
    assert!(body.iter().any(|node| node.label.contains("fn main() {}")));
    assert_eq!(serde_json::to_vec(&messages)?, original);
    Ok(())
}

#[test]
fn role_is_visible_bold_and_precedes_unchanged_body_source()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = surface()?;
    let first = super::message_for_width(&surface, WIDTH)?;
    let original = serde_json::to_vec(&surface)?;
    let original_body = surface.body.clone();
    let role = find_suffix(&first, ".role").ok_or("role missing")?;
    assert_eq!(role.kind(), UiNodeKind::Text);
    assert_eq!(role.props().label, surface.role_label);
    assert!(role.props().text.spans[0].style.bold);
    assert_eq!(serde_json::to_vec(&surface)?, original);
    surface.role_label = "別のrole 日本語".into();
    let changed = super::message_for_width(&surface, WIDTH)?;
    assert_eq!(body_projection(&first)?, body_projection(&changed)?);
    assert_eq!(surface.body, original_body);
    assert_eq!(
        first.children()[0].id().as_str(),
        format!("chat.message.{}.meta-scope", surface.id)
    );
    Ok(())
}

#[test]
fn empty_body_has_role_and_preserves_activity_and_thinking()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = surface()?;
    surface.body.clear();
    surface.blocks.clear();
    add_states(&mut surface);
    let tree = super::message_for_width(&surface, WIDTH)?;
    assert!(find_suffix(&tree, ".body-scope").is_none());
    assert_eq!(
        find_suffix(&tree, ".activity")
            .ok_or("activity missing")?
            .props()
            .label,
        "Working"
    );
    assert_eq!(
        find_suffix(&tree, ".thinking.entries")
            .ok_or("thinking missing")?
            .props()
            .label,
        "detail"
    );
    assert!(find_suffix(&tree, ".role").is_some());
    Ok(())
}

fn find_suffix<'a>(node: &'a UiNode, suffix: &str) -> Option<&'a UiNode> {
    if node.id().as_str().ends_with(suffix) {
        return Some(node);
    }
    node.children()
        .iter()
        .find_map(|child| find_suffix(child, suffix))
}

#[derive(Debug, PartialEq)]
struct BodyText {
    id: String,
    label: String,
    text: UiTextProps,
}

fn body_projection(tree: &UiNode) -> Result<Vec<BodyText>, Box<dyn std::error::Error>> {
    let body = find_suffix(tree, ".body-scope").ok_or("body missing")?;
    let mut texts = Vec::new();
    collect_body(body, &mut texts);
    Ok(texts)
}

fn collect_body(node: &UiNode, output: &mut Vec<BodyText>) {
    output.push(BodyText {
        id: node.id().as_str().into(),
        label: node.props().label.clone(),
        text: node.props().text.clone(),
    });
    for child in node.children() {
        collect_body(child, output);
    }
}

fn add_states(surface: &mut ChatUiMessageSurface) {
    surface.activity = Some(crate::ChatUiActivitySurface {
        kind: crate::AgentActivityKind::Generating,
        label: "Working".into(),
    });
    surface.thinking = Some(crate::ChatUiThinkingSurface {
        label: "Thinking".into(),
        entries: vec!["detail".into()],
        expanded: true,
        completed: false,
    });
}

#[test]
fn empty_role_only_message_does_not_reserve_a_phantom_body_line()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = surface()?;
    surface.body.clear();
    surface.blocks.clear();
    surface.status_label.clear();
    surface.activity = None;
    surface.thinking = None;
    assert_eq!(
        super::minimum_message_heights(&[surface], WIDTH),
        [MINIMUM_ROW_HEIGHT]
    );
    Ok(())
}
