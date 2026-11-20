use super::super::super::{
    ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeInput, ChatUiRuntimeViewport,
};
use super::super::helpers::{find_node, hit};
use crate::{ChatUiAction, ChatUiActionMapper, ChatUiSurface, ChatUiVendorControlSurface};
use katana_ui_core::raster_host::{UiTreeHitRect, UiTreeRenderArea};
use katana_ui_core::render_model::{UiDimension, UiHostActionPlan, UiNode, UiTextWrapMode};

pub(super) fn assert_reachable_controls(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
) -> Result<Vec<UiTreeHitRect>, Box<dyn std::error::Error>> {
    let mut targets = Vec::new();
    for (index, control) in surface.vendor_bar.controls.iter().enumerate() {
        let frame = runtime.render(surface, viewport)?;
        if find_node(frame.tree.root(), "chat.frame.scroll").is_some() {
            let _ = reveal_node(runtime, &frame, "chat.composer.settings")?;
        }
        let frame = runtime.render(surface, viewport)?;
        press(runtime, &frame, "chat.composer.settings")?;
        let id = format!("chat.composer.control.{index}");
        assert_full_field(runtime, surface, viewport, &id, control)?;
        let settings = runtime.render(surface, viewport)?;
        let measured = reveal_node(runtime, &settings, &id)?;
        assert_eq!(
            (usize::try_from(settings.composer.bounds.width)?, 44),
            (measured.width, measured.height)
        );
        let visible = runtime.render(surface, viewport)?;
        targets.push(assert_visible_target(&visible, &id)?);
        press(runtime, &visible, &id)?;
        let options = runtime.render(surface, viewport)?;
        assert_typed_option(&options, &id, control)?;
    }
    Ok(targets)
}

fn assert_visible_target(
    frame: &ChatUiRuntimeFrame,
    id: &str,
) -> Result<UiTreeHitRect, Box<dyn std::error::Error>> {
    let target = hit(&frame.node_hits, id).ok_or("control is not reachable")?;
    assert_eq!(44, target.rect.height);
    assert_eq!(usize::try_from(frame.composer.bounds.x)?, target.rect.x);
    assert_eq!(
        usize::try_from(frame.composer.bounds.width)?,
        target.rect.width
    );
    assert!(target.rect.y + target.rect.height <= usize::try_from(frame.viewport.height)?);
    Ok(target.rect)
}

fn assert_full_field(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
    id: &str,
    control: &ChatUiVendorControlSurface,
) -> Result<(), Box<dyn std::error::Error>> {
    for (suffix, text) in [("label", &control.label), ("value", &control.value)] {
        let frame = runtime.render(surface, viewport)?;
        let text_id = format!("{id}.{suffix}");
        let node = tree_node(&frame, &text_id)?;
        assert_eq!(text, &node.props().label);
        assert_eq!(UiTextWrapMode::Wrap, node.props().text.wrap);
        let spans: String = node
            .props()
            .text
            .spans
            .iter()
            .map(|span| span.text.as_str())
            .collect();
        assert_eq!(text, &spans);
        let document = reveal_node(runtime, &frame, &text_id)?;
        let visible = runtime.render(surface, viewport)?;
        let rendered =
            hit(&visible.node_hits, &text_id).ok_or("full setting text is unreachable")?;
        assert_eq!(document.height, rendered.rect.height);
        assert_eq!(document.width, rendered.rect.width);
    }
    Ok(())
}

fn reveal_node(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    id: &str,
) -> Result<UiTreeHitRect, Box<dyn std::error::Error>> {
    let (panel, content, x, y) = scroll_context(frame)?;
    let width = px(&content.props().common.width)?;
    let measured = runtime.renderer.document_node_hit_rects(
        content,
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width,
            height: usize::MAX,
            scroll_y: 0.0,
        },
    );
    let target = hit(&measured, id).ok_or("missing document control bounds")?;
    let scroll = &panel.props().scroll_area;
    let delta = i32::try_from(target.rect.y)? - i32::try_from(scroll.offset_y)?;
    let _ = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::Scroll {
            x,
            y,
            delta_x: 0,
            delta_y: delta,
        },
    )?;
    Ok(target.rect)
}

fn scroll_context(
    frame: &ChatUiRuntimeFrame,
) -> Result<(&UiNode, &UiNode, f32, f32), Box<dyn std::error::Error>> {
    if let Some(outer) = find_node(frame.tree.root(), "chat.frame.scroll") {
        return Ok((outer, tree_node(frame, "chat.root")?, 0.0, 0.0));
    }
    let panel = tree_node(frame, "chat.dropdown.scroll")?;
    let scroll = &panel.props().scroll_area;
    let x = (px(&panel.props().common.margin.left)? + scroll.viewport_width as usize / 2) as f32;
    let y = (px(&panel.props().common.margin.top)? + scroll.viewport_height as usize / 2) as f32;
    Ok((panel, tree_node(frame, "chat.dropdown.menu")?, x, y))
}

fn assert_typed_option(
    frame: &ChatUiRuntimeFrame,
    id: &str,
    control: &ChatUiVendorControlSurface,
) -> Result<(), Box<dyn std::error::Error>> {
    let plans = UiHostActionPlan::collect_from_root(frame.tree.root());
    assert!(!control.options.is_empty());
    for (index, value) in control.options.iter().enumerate() {
        let option_id = format!("{id}.option.{index}");
        let action = plans
            .iter()
            .find(|action| action.target.as_str() == option_id)
            .ok_or("missing original typed option ID")?;
        assert_eq!(
            ChatUiAction::SelectVendorControl {
                key: control.key.clone(),
                value: value.clone(),
            },
            ChatUiActionMapper::from_host_action(action)?
        );
        let label = control.option_labels.get(index).unwrap_or(value);
        assert_eq!(
            label,
            &tree_node(frame, &format!("{option_id}.label"))?
                .props()
                .label
        );
    }
    Ok(())
}

fn press(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    id: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let (x, y) = hit(&frame.node_hits, id)
        .ok_or("missing press target")?
        .rect
        .center_point();
    let _ = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection: false,
        },
    )?;
    Ok(())
}

fn tree_node<'a>(
    frame: &'a ChatUiRuntimeFrame,
    id: &str,
) -> Result<&'a UiNode, Box<dyn std::error::Error>> {
    find_node(frame.tree.root(), id).ok_or_else(|| format!("missing tree node: {id}").into())
}

fn px(value: &UiDimension) -> Result<usize, Box<dyn std::error::Error>> {
    match value {
        UiDimension::Px(value) => Ok(usize::from(*value)),
        _ => Err("expected measured pixel bounds".into()),
    }
}
