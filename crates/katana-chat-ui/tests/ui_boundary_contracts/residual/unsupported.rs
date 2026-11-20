use super::{
    PROVIDER, helpers, residual_fixtures,
    residual_helpers::{self as h, NORMAL, TestResult},
};
use katana_chat_ui::kuc::{
    ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, ChatUiRuntimeInput,
};
use katana_chat_ui::{ChatUiActionMapper, ChatUiSurface};
use katana_ui_core::render_model::{UiDimension, UiHostActionPlan, UiNode, UiTree};
use serde_json::Value;

#[test]
fn unsupported_public_menu_offsets_ignore_wheel_without_mutating_draft_or_actions() -> TestResult {
    let source = residual_fixtures::advertised_options();
    let mut runtime = ChatUiRuntime::light(&source)?;
    let first = runtime.render(&source, NORMAL)?;
    helpers::press(&mut runtime, &first, PROVIDER)?;
    let open = runtime.render(&source, NORMAL)?;
    let scrolled = supported_scroll(&mut runtime, &source, &open)?;
    for left_axis in [true, false] {
        let negative = unsupported_frame(&scrolled, left_axis)?;
        assert_ignored(&mut runtime, &source, &scrolled, &negative)?;
    }
    Ok(())
}

fn supported_scroll(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
    open: &ChatUiRuntimeFrame,
) -> TestResult<ChatUiRuntimeFrame> {
    let scroll = &h::node(open.tree.root(), "chat.dropdown.scroll")
        .ok_or("menu missing")?
        .props()
        .scroll_area;
    assert!(scroll.content_height > scroll.viewport_height);
    let effects = menu_wheel(runtime, open, menu_point(open)?)?;
    assert!(
        effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Repaint))
    );
    assert!(
        effects
            .iter()
            .all(|effect| matches!(effect, ChatUiRuntimeEffect::Repaint))
    );
    let after = runtime.render(source, NORMAL)?;
    assert_supported(open, &after, source)?;
    Ok(after)
}

fn assert_supported(
    open: &ChatUiRuntimeFrame,
    after: &ChatUiRuntimeFrame,
    source: &ChatUiSurface,
) -> TestResult {
    let before = h::node(open.tree.root(), "chat.dropdown.scroll")
        .ok_or("original menu missing")?
        .props()
        .scroll_area
        .offset_y;
    let actual = h::node(after.tree.root(), "chat.dropdown.scroll")
        .ok_or("scrolled menu missing")?
        .props()
        .scroll_area
        .offset_y;
    assert!(actual > before);
    eprintln!("supported menu offset {before} -> {actual}");
    assert_eq!(after.composer.layout.text(), source.composer.text);
    assert_eq!(typed_plans(after)?, typed_plans(open)?);
    h::clipped(after);
    Ok(())
}

fn typed_plans(frame: &ChatUiRuntimeFrame) -> TestResult<Vec<UiHostActionPlan>> {
    let plans = UiHostActionPlan::collect_from_root(frame.tree.root());
    for plan in &plans {
        let _ = ChatUiActionMapper::from_host_action(plan)?;
    }
    Ok(plans)
}

fn menu_point(frame: &ChatUiRuntimeFrame) -> TestResult<(f32, f32)> {
    frame
        .action_hits
        .iter()
        .find(|hit| {
            hit.action
                .target
                .as_str()
                .starts_with("chat.chrome.provider-option.")
                && hit.rect.height == 44
        })
        .map(|hit| hit.center_point())
        .ok_or_else(|| "visible full option missing".into())
}

fn unsupported_frame(open: &ChatUiRuntimeFrame, left_axis: bool) -> TestResult<ChatUiRuntimeFrame> {
    let mut negative = open.clone();
    let menu = h::node(open.tree.root(), "chat.dropdown.scroll").ok_or("public menu missing")?;
    let replacement = unsupported(menu, left_axis);
    let mut tree = serde_json::to_value(open.tree.root())?;
    assert!(replace_menu(&mut tree, &serde_json::to_value(replacement)?));
    negative.tree = UiTree::new(serde_json::from_value::<UiNode>(tree)?);
    let mut restored = serde_json::to_value(negative.tree.root())?;
    assert!(replace_menu(&mut restored, &serde_json::to_value(menu)?));
    assert_eq!(restored, serde_json::to_value(open.tree.root())?);
    Ok(negative)
}

fn assert_ignored(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
    open: &ChatUiRuntimeFrame,
    negative: &ChatUiRuntimeFrame,
) -> TestResult {
    assert_wheel_ignored(runtime, negative, menu_point(open)?)?;
    let after = runtime.render(source, NORMAL)?;
    assert_eq!(after.composer.layout.text(), source.composer.text);
    let after_menu =
        h::node(after.tree.root(), "chat.dropdown.scroll").ok_or("menu disappeared")?;
    let before_menu =
        h::node(open.tree.root(), "chat.dropdown.scroll").ok_or("original menu missing")?;
    assert_eq!(
        after_menu.props().scroll_area.offset_y,
        before_menu.props().scroll_area.offset_y
    );
    assert_eq!(after.action_hits, open.action_hits);
    assert_eq!(typed_plans(&after)?, typed_plans(open)?);
    eprintln!(
        "unsupported menu retains offset {}",
        after_menu.props().scroll_area.offset_y
    );
    h::clipped(&after);
    Ok(())
}

fn assert_wheel_ignored(
    runtime: &mut ChatUiRuntime,
    negative: &ChatUiRuntimeFrame,
    point: (f32, f32),
) -> TestResult {
    let effects = menu_wheel(runtime, negative, point)?;
    assert!(
        effects.is_empty(),
        "unsupported coordinate must not scroll or issue actions"
    );
    Ok(())
}

fn menu_wheel(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    point: (f32, f32),
) -> TestResult<Vec<ChatUiRuntimeEffect>> {
    runtime
        .dispatch(
            frame,
            ChatUiRuntimeInput::Scroll {
                x: point.0,
                y: point.1,
                delta_x: 0,
                delta_y: 80,
            },
        )
        .map_err(Into::into)
}

fn unsupported(menu: &UiNode, left_axis: bool) -> UiNode {
    let mut common = menu.props().common.clone();
    if left_axis {
        common.margin.left = UiDimension::Auto;
    } else {
        common.margin.top = UiDimension::Auto;
    }
    let changed = menu.clone().common(common);
    assert_eq!(changed.clone().common(menu.props().common.clone()), *menu);
    changed
}

fn replace_menu(root: &mut Value, replacement: &Value) -> bool {
    if root.get("id").and_then(Value::as_str) == Some("chat.dropdown.scroll") {
        *root = replacement.clone();
        return true;
    }
    root.get_mut("children")
        .and_then(Value::as_array_mut)
        .is_some_and(|children| {
            children
                .iter_mut()
                .any(|child| replace_menu(child, replacement))
        })
}
