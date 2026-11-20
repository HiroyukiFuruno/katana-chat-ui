use crate::kuc::node;
use katana_ui_core::render_model::{
    UiNode, UiTextProps, UiTextSpan, UiTextSpanStyle, UiTextWrapMode,
};

pub(super) fn heading(label: &str, id: &str, suffix: &str) -> UiNode {
    let node = metadata(label, id, suffix);
    let mut text = node.props().text.clone();
    for span in &mut text.spans {
        span.style.bold = true;
    }
    node.text(text)
}

pub(super) fn metadata(label: &str, id: &str, suffix: &str) -> UiNode {
    node::text(label, &format!("{id}.{suffix}"), "output-body")
}

pub(super) fn source(label: &str, id: &str, suffix: &str, language: Option<&str>) -> UiNode {
    metadata(label, id, suffix)
        .font_role("code")
        .accessibility_label(
            language.map_or_else(|| "Source".into(), |value| format!("Source ({value})")),
        )
        .text(UiTextProps {
            role: "code".into(),
            wrap: UiTextWrapMode::Wrap,
            spans: vec![UiTextSpan {
                text: label.into(),
                style: UiTextSpanStyle {
                    monospace: true,
                    ..UiTextSpanStyle::default()
                },
                link_target: String::new(),
            }],
            ..UiTextProps::default()
        })
}
