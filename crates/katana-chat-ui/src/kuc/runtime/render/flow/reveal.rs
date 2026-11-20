use crate::kuc::runtime::{ChatUiRuntime, ChatUiRuntimeFrame};
use katana_ui_core::render_model::{UiNode, UiScrollAreaProps};

pub(in crate::kuc::runtime::render) fn reveal_caret(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
) -> bool {
    if !std::mem::take(&mut runtime.reveal_composer) {
        return false;
    }
    if runtime.permission_open || !runtime.composer.state().text_area.focused {
        return false;
    }
    let Some(scroll) = outer_scroll(frame.tree.root()) else {
        return false;
    };
    let props = &scroll.props().scroll_area;
    let next = next_offset(frame, props);
    if next == props.offset_y {
        return false;
    }
    runtime.frame_scroll_y = Some(next);
    true
}

fn next_offset(frame: &ChatUiRuntimeFrame, props: &UiScrollAreaProps) -> u32 {
    let caret = frame
        .composer
        .text_surface
        .preedit
        .as_ref()
        .map_or(frame.composer.text_surface.selection.caret, |preedit| {
            preedit.caret
        });
    let height = i64::from(frame.viewport.height);
    let top = i64::from(caret.y);
    let bottom = top.saturating_add(i64::from(caret.height));
    let delta = if top < 0 || i64::from(caret.height) > height {
        top
    } else {
        bottom.saturating_sub(height).max(0)
    };
    let maximum = props.content_height.saturating_sub(props.viewport_height);
    i64::from(props.offset_y)
        .saturating_add(delta)
        .clamp(0, i64::from(maximum)) as u32
}

fn outer_scroll(node: &UiNode) -> Option<&UiNode> {
    if node.id().as_str() == "chat.frame.scroll" {
        return Some(node);
    }
    node.children().iter().find_map(outer_scroll)
}
