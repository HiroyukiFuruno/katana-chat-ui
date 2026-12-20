use super::code_text_node;
use katana_ui_core::atom::Text;
use katana_ui_core::raster_host::{Canvas, UiTreeCanvasRenderer, UiTreeRenderArea};
use katana_ui_core::theme::ThemeSnapshot;

#[test]
fn fenced_code_keeps_source_identity_language_and_core_semantics() {
    for language in ["rust", "plain", "日本語"] {
        let code = "fn main() {\n    println!(\"日本語 😀\");\n}";
        let node = code_text_node(code, "chat.message.7.body.2.text", language);
        assert_eq!("chat.message.7.body.2.text", node.id().as_str());
        assert_eq!(code, node.props().label);
        assert_eq!("code", node.props().text.role);
        assert_eq!("code", node.props().font_role);
        assert_eq!(
            format!("Code block ({language})"),
            node.props().common.accessibility_label
        );
        assert_eq!(code, node.props().text.spans[0].text);
        assert!(node.props().text.spans[0].style.monospace);
        assert!(node.props().common.host_actions.is_empty());
    }
}

#[test]
fn fenced_code_receives_core_background_in_both_themes() {
    for theme in [ThemeSnapshot::light(), ThemeSnapshot::dark()] {
        let renderer = UiTreeCanvasRenderer::new(theme);
        let code = code_text_node("fn main() {}", "code", "rust");
        let mut canvas = Canvas::new(320, 100, 0x12_34_56);
        let area = UiTreeRenderArea {
            x: 0,
            y: 0,
            width: 320,
            height: 100,
            scroll_y: 0.0,
        };
        renderer.render(&mut canvas, &code, area);
        let mut body_canvas = Canvas::new(320, 100, 0x12_34_56);
        renderer.render(&mut body_canvas, &Text::new("fn main() {}").into(), area);
        assert_ne!(body_canvas.pixels()[319], canvas.pixels()[319]);
        assert!(!canvas.text_runs().is_empty());
    }
}
