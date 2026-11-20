use super::super::{ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, ChatUiRuntimeInput};
use super::helpers::{VIEWPORT, dropdown_surface, find_node, hit};
use crate::{ChatUiAction, ChatUiSurface, VendorOption};
use katana_ui_core::render_model::UiDimension;

const SETTINGS: &str = "chat.composer.settings";
const PROVIDER: &str = "chat.chrome.provider-selector";
const SCROLL: &str = "chat.dropdown.scroll";
const LARGE_SCROLL: i32 = 100_000;

#[test]
fn settings_and_composer_scroll_independently_without_scrolling_the_conversation()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = dropdown_surface();
    surface.composer.text = "long draft\n".repeat(80);
    let control = surface.vendor_bar.controls[0].clone();
    surface.vendor_bar.controls = vec![control; 20];
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let before = open(&mut runtime, &surface, SETTINGS)?;
    assert!(find_node(before.tree.root(), "chat.thread").is_none());
    let (x, y) = panel_center(&before)?;
    scroll(&mut runtime, &before, x, y, LARGE_SCROLL)?;
    let after = runtime.render(&surface, VIEWPORT)?;
    assert!(runtime.dropdown_scroll_y > 0);
    assert_eq!(runtime.tree_scroll_y, 0);
    assert!(hit(&after.node_hits, "chat.composer.control.19").is_some());
    assert_composer_scroll(&mut runtime, &surface, &after)?;
    Ok(())
}

fn assert_composer_scroll(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    before: &ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    let panel_offset = runtime.dropdown_scroll_y;
    let x = before.composer.bounds.x as f32 + 4.0;
    let y = before.composer.bounds.y as f32 + 4.0;
    scroll(runtime, before, x, y, 48)?;
    let after = runtime.render(surface, VIEWPORT)?;
    assert!(
        after.composer.text_surface.viewport.scroll_y
            > before.composer.text_surface.viewport.scroll_y
    );
    assert_eq!(runtime.dropdown_scroll_y, panel_offset);
    assert_eq!(runtime.tree_scroll_y, 0);
    Ok(())
}

#[test]
fn selection_scroll_reaches_the_last_long_provider_and_keeps_its_raw_id()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = dropdown_surface();
    surface.vendor_bar.vendor_options = (0..40)
        .map(|index| {
            VendorOption::new(
                format!("raw-{index}"),
                format!("プロバイダー {index} 日本語🦀 {}", "long ".repeat(12)),
            )
        })
        .collect();
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let opened = open(&mut runtime, &surface, PROVIDER)?;
    let (x, y) = panel_center(&opened)?;
    scroll(&mut runtime, &opened, x, y, LARGE_SCROLL)?;
    let last = runtime.render(&surface, VIEWPORT)?;
    let action = last
        .action_hits
        .iter()
        .find(|hit| hit.action.target.as_str() == "chat.chrome.provider-option.39")
        .ok_or("last provider must be reachable")?;
    let effects = press(&mut runtime, &last, action.center_point())?;
    assert!(effects.iter().any(|effect| matches!(effect,
        ChatUiRuntimeEffect::Action(ChatUiAction::SelectVendor { vendor_id }) if vendor_id == "raw-39")));
    assert!(runtime.open_dropdown.is_none());
    assert_eq!(runtime.dropdown_scroll_y, 0);
    Ok(())
}

fn open(
    runtime: &mut ChatUiRuntime,
    surface: &ChatUiSurface,
    id: &str,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let frame = runtime.render(surface, VIEWPORT)?;
    let trigger = hit(&frame.node_hits, id).ok_or("selection trigger missing")?;
    let effects = press(runtime, &frame, trigger.rect.center_point())?;
    assert!(
        !effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Action(_)))
    );
    runtime.render(surface, VIEWPORT).map_err(Into::into)
}

fn panel_center(frame: &ChatUiRuntimeFrame) -> Result<(f32, f32), Box<dyn std::error::Error>> {
    let scroll = find_node(frame.tree.root(), SCROLL).ok_or("selection viewport missing")?;
    let margin = &scroll.props().common.margin;
    let (UiDimension::Px(left), UiDimension::Px(top)) = (&margin.left, &margin.top) else {
        return Err("selection viewport must have fixed origin".into());
    };
    let area = &scroll.props().scroll_area;
    Ok((
        f32::from(*left) + area.viewport_width as f32 / 2.0,
        f32::from(*top) + area.viewport_height as f32 / 2.0,
    ))
}

fn press(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    (x, y): (f32, f32),
) -> Result<Vec<ChatUiRuntimeEffect>, Box<dyn std::error::Error>> {
    runtime
        .dispatch(
            frame,
            ChatUiRuntimeInput::PointerPress {
                x,
                y,
                extend_selection: false,
            },
        )
        .map_err(Into::into)
}

fn scroll(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    x: f32,
    y: f32,
    delta_y: i32,
) -> Result<(), Box<dyn std::error::Error>> {
    let _ = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::Scroll {
            x,
            y,
            delta_x: 0,
            delta_y,
        },
    )?;
    Ok(())
}
