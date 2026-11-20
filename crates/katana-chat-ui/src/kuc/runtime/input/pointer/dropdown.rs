use super::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, hit};

const PROVIDER_SELECTOR: &str = "chat.chrome.provider-selector";
const SETTINGS_TRIGGER: &str = "chat.composer.settings";
const CONTROL_PREFIX: &str = "chat.composer.control.";

pub(super) fn toggle_dropdown(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    x: f32,
    y: f32,
    effects: &mut Vec<ChatUiRuntimeEffect>,
) {
    let Some(node_id) = dropdown_node(frame, x, y) else {
        close_dropdown(runtime, effects);
        return;
    };
    if !hit::target_enabled(frame, node_id) {
        return;
    }
    runtime.open_dropdown =
        (runtime.open_dropdown.as_deref() != Some(node_id)).then(|| node_id.to_string());
    runtime.frame_scroll_y = None;
    runtime.dropdown_scroll_y = 0;
    effects.push(ChatUiRuntimeEffect::Repaint);
}

pub(super) fn close_dropdown(runtime: &mut ChatUiRuntime, effects: &mut Vec<ChatUiRuntimeEffect>) {
    if runtime.open_dropdown.take().is_some() {
        runtime.dropdown_scroll_y = 0;
        effects.push(ChatUiRuntimeEffect::Repaint);
    }
}

fn dropdown_node(frame: &ChatUiRuntimeFrame, x: f32, y: f32) -> Option<&str> {
    frame
        .node_hits
        .iter()
        .filter(|hit| hit.contains_point(x, y))
        .map(|hit| hit.node_id.as_str())
        .find(|node_id| is_dropdown(node_id))
}

fn is_dropdown(node_id: &str) -> bool {
    node_id == PROVIDER_SELECTOR
        || node_id == SETTINGS_TRIGGER
        || node_id
            .strip_prefix(CONTROL_PREFIX)
            .and_then(|index| index.parse::<usize>().ok())
            .is_some()
}
