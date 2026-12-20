use super::{MODEL_CONTROL, vendor_bar};
use crate::kuc::vendor::{options_with_heights, selector, settings};
use crate::{ChatUiAction, ChatUiActionMapper};
use katana_ui_core::render_model::{UiDimension, UiHostActionPlan, UiNode, UiNodeKind, UiVariant};

#[path = "selection/raster.rs"]
mod raster;

const SETTINGS_WIDTH: u16 = 180;
const FIELD_HEIGHT: u16 = 240;
const OPTION_HEIGHT: u16 = 180;
const TARGET_HEIGHT: u16 = 44;
const LABEL_REPETITIONS: usize = 4;

const TRIGGER: &str = "chat.chrome.provider-selector";

#[test]
fn settings_keep_complete_field_state_and_do_not_issue_commands()
-> Result<(), Box<dyn std::error::Error>> {
    let mut bar = vendor_bar();
    bar.controls[0].label =
        "Model 日本語 / a long localized setting label".repeat(LABEL_REPETITIONS);
    bar.controls[0].value = "arbitrary-long-current-value 日本語 🦀".repeat(LABEL_REPETITIONS);
    for enabled in [true, false] {
        bar.controls[0].enabled = enabled;
        let root = settings(&bar, Some(MODEL_CONTROL), SETTINGS_WIDTH, &[FIELD_HEIGHT])?;
        let button = find_node(&root, MODEL_CONTROL).ok_or("setting trigger missing")?;
        assert_trigger(button, enabled);
        assert!(button.props().interaction.open);
        assert_eq!(button.props().interaction.value, bar.controls[0].value);
        assert_eq!(button.props().interaction.item_count, 1);
        assert_text(
            &root,
            &format!("{MODEL_CONTROL}.value"),
            &bar.controls[0].value,
        )?;
        assert_text(
            &root,
            &format!("{MODEL_CONTROL}.label"),
            &bar.controls[0].label,
        )?;
        assert!(UiHostActionPlan::collect_from_root(&root).is_empty());
        let field = find_node(&root, &format!("{MODEL_CONTROL}.field")).ok_or("field missing")?;
        assert_eq!(field.props().common.height, UiDimension::px(FIELD_HEIGHT));
    }
    Ok(())
}

#[test]
fn provider_trigger_and_wrapped_value_keep_the_selected_provider()
-> Result<(), Box<dyn std::error::Error>> {
    let mut bar = super::unselected_vendor_bar();
    bar.active_vendor_label =
        "provider 日本語 🦀 extremely long provider name".repeat(LABEL_REPETITIONS);
    let root = selector(&bar, Some(TRIGGER), 100)?;
    let button = find_node(&root, TRIGGER).ok_or("provider trigger missing")?;
    assert_trigger(button, true);
    assert!(button.props().interaction.open);
    assert_eq!(
        button.props().interaction.item_count,
        bar.vendor_options.len()
    );
    assert_text(&root, &format!("{TRIGGER}.value"), &bar.active_vendor_label)?;
    assert!(UiHostActionPlan::collect_from_root(&root).is_empty());
    Ok(())
}

#[test]
fn improved_options_keep_raw_value_full_action_label_and_disabled_state()
-> Result<(), Box<dyn std::error::Error>> {
    let mut bar = vendor_bar();
    bar.controls[0].option_labels[0] = "Human label 日本語 🦀 ".repeat(LABEL_REPETITIONS);
    for enabled in [true, false] {
        bar.controls[0].enabled = enabled;
        let rows = options_with_heights(&bar, MODEL_CONTROL, FIELD_HEIGHT, &[OPTION_HEIGHT])?;
        let root = rows.first().ok_or("option row missing")?;
        let id = format!("{MODEL_CONTROL}.option.0");
        let button = find_node(root, &id).ok_or("option button missing")?;
        assert_trigger(button, enabled);
        assert_eq!(
            button.props().accessibility_label,
            bar.controls[0].option_labels[0]
        );
        assert_eq!(root.props().common.height, UiDimension::px(OPTION_HEIGHT));
        assert_text(
            root,
            &format!("{id}.label"),
            &bar.controls[0].option_labels[0],
        )?;
        assert_action(root, &bar.controls[0].option_labels[0], enabled)?;
    }
    Ok(())
}

fn assert_action(
    root: &UiNode,
    full_label: &str,
    enabled: bool,
) -> Result<(), Box<dyn std::error::Error>> {
    let plans = UiHostActionPlan::collect_from_root(root);
    let plan = plans
        .first()
        .ok_or("typed action missing from improved option")?;
    assert_eq!(
        ChatUiActionMapper::from_host_action(plan)?,
        ChatUiAction::SelectVendorControl {
            key: "model".into(),
            value: "claude-sonnet-4-6".into(),
        }
    );
    assert_eq!(plan.label, full_label);
    assert_eq!(plan.enabled, enabled);
    Ok(())
}

#[test]
fn improved_provider_options_preserve_each_vendor_id_and_complete_label()
-> Result<(), Box<dyn std::error::Error>> {
    let mut bar = vendor_bar();
    bar.vendor_options = [
        ("codex-cli", "Codex CLI"),
        ("claude-code", "Claude Code"),
        ("github-copilot", "GitHub Copilot"),
        ("katanagent", "KatanAgent"),
    ]
    .into_iter()
    .map(|(id, label)| crate::VendorOption::new(id, label))
    .collect();
    let rows = options_with_heights(&bar, TRIGGER, FIELD_HEIGHT, &[])?;
    assert_eq!(rows.len(), bar.vendor_options.len());
    for (index, (row, vendor)) in rows.iter().zip(&bar.vendor_options).enumerate() {
        let id = format!("chat.chrome.provider-option.{index}");
        let button = find_node(row, &id).ok_or("provider option button missing")?;
        assert_trigger(button, true);
        assert_text(row, &format!("{id}.label"), &vendor.label)?;
        let plans = UiHostActionPlan::collect_from_root(row);
        let plan = plans.first().ok_or("provider option action missing")?;
        assert_eq!(plan.label, vendor.label);
        assert_eq!(
            ChatUiActionMapper::from_host_action(plan)?,
            ChatUiAction::SelectVendor {
                vendor_id: vendor.id.clone()
            }
        );
    }
    Ok(())
}

fn assert_trigger(node: &UiNode, enabled: bool) {
    assert_eq!(node.kind(), UiNodeKind::Button);
    assert_eq!(node.props().variant, UiVariant::Outline);
    assert_eq!(node.props().common.height, UiDimension::px(TARGET_HEIGHT));
    assert_eq!(node.props().disabled, !enabled);
}

fn assert_text(root: &UiNode, id: &str, value: &str) -> Result<(), Box<dyn std::error::Error>> {
    let text = find_node(root, id).ok_or("full text node missing")?;
    assert_eq!(text.props().label, value);
    assert_eq!(
        text.props().text.wrap,
        katana_ui_core::render_model::UiTextWrapMode::Wrap
    );
    Ok(())
}

pub(super) fn find_node<'a>(root: &'a UiNode, id: &str) -> Option<&'a UiNode> {
    if root.id().as_str() == id {
        return Some(root);
    }
    root.children().iter().find_map(|node| find_node(node, id))
}
