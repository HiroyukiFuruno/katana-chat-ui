use super::{
    MODEL_CONTROL, TRIGGER, find_node, options_with_heights, selector, settings, vendor_bar,
};
use katana_ui_core::raster_host::{Canvas, UiTreeCanvasRenderer, UiTreeHitRect, UiTreeRenderArea};
use katana_ui_core::theme::ThemeSnapshot;

const DOCUMENT_HEIGHT: usize = 4096;
const TARGET_HEIGHT: usize = 44;
const LABEL_REPETITIONS: usize = 6;
const VALUE_WIDTHS: [u16; 3] = [44, 160, 320];
const OPTION_WIDTHS: [u16; 4] = [44, 95, 96, 240];
const LONG_LABEL: &str = "complete model label 日本語 🦀 / long-endpoint-value ";

#[test]
fn provider_and_settings_render_full_wrapped_values_beside_real_targets()
-> Result<(), Box<dyn std::error::Error>> {
    let mut bar = vendor_bar();
    bar.active_vendor_label = LONG_LABEL.repeat(LABEL_REPETITIONS);
    bar.controls[0].value = LONG_LABEL.repeat(LABEL_REPETITIONS);
    for width in VALUE_WIDTHS {
        for theme in [ThemeSnapshot::light(), ThemeSnapshot::dark()] {
            let renderer = UiTreeCanvasRenderer::new(theme);
            for (root, id, value_id) in [
                (
                    selector(&bar, None, width)?,
                    TRIGGER,
                    format!("{TRIGGER}.value"),
                ),
                (
                    settings(&bar, None, width, &[])?,
                    MODEL_CONTROL,
                    format!("{MODEL_CONTROL}.value"),
                ),
            ] {
                assert_value_geometry(&renderer, &root, width, id, &value_id)?;
            }
        }
    }
    Ok(())
}

#[test]
fn option_measurement_preserves_full_text_and_44px_action_after_final_height()
-> Result<(), Box<dyn std::error::Error>> {
    let mut bar = vendor_bar();
    bar.controls[0].option_labels[0] = LONG_LABEL.repeat(LABEL_REPETITIONS);
    for width in OPTION_WIDTHS {
        let renderer = UiTreeCanvasRenderer::new(ThemeSnapshot::light());
        let rows = options_with_heights(&bar, MODEL_CONTROL, width, &[])?;
        let row = rows.first().ok_or("option missing")?;
        let hits = renderer.document_node_hit_rects(row, area(width));
        let bottom = hits
            .iter()
            .map(|hit| hit.rect.y + hit.rect.height)
            .max()
            .ok_or("natural option bounds missing")?;
        let height = u16::try_from(bottom)?;
        let final_rows = options_with_heights(&bar, MODEL_CONTROL, width, &[height])?;
        let final_row = final_rows.first().ok_or("final option missing")?;
        assert_option_geometry(
            &renderer,
            final_row,
            width,
            bottom,
            &bar.controls[0].option_labels[0],
        )?;
    }
    Ok(())
}

fn assert_value_geometry(
    renderer: &UiTreeCanvasRenderer,
    root: &katana_ui_core::render_model::UiNode,
    width: u16,
    id: &str,
    value_id: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let hits = renderer.document_node_hit_rects(root, area(width));
    let button = hits
        .iter()
        .find(|hit| hit.node_id.as_str() == id)
        .ok_or("real button geometry missing")?;
    let text = hits
        .iter()
        .find(|hit| hit.node_id.as_str() == value_id)
        .ok_or("wrapped value geometry missing")?;
    assert_eq!(button.rect.width, usize::from(width));
    assert_eq!(button.rect.height, TARGET_HEIGHT);
    assert!(
        text.rect.height > TARGET_HEIGHT,
        "long value must occupy multiple lines"
    );
    assert!(text.rect.x + text.rect.width <= usize::from(width));
    assert_paints(renderer, root, width, button.rect)
}

fn assert_option_geometry(
    renderer: &UiTreeCanvasRenderer,
    final_row: &katana_ui_core::render_model::UiNode,
    width: u16,
    bottom: usize,
    label: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let action_hits = renderer.viewport_host_action_hit_rects(final_row, area(width));
    let action = action_hits
        .first()
        .ok_or("real option action hit missing")?;
    assert_eq!(action.rect.width, TARGET_HEIGHT);
    assert_eq!(action.rect.height, TARGET_HEIGHT);
    assert!(action.rect.x + action.rect.width <= usize::from(width));
    assert!(action.rect.y + action.rect.height <= bottom);
    let id = format!("{MODEL_CONTROL}.option.0.label");
    let text = find_node(final_row, &id).ok_or("complete label missing")?;
    assert_eq!(text.props().label, label);
    assert_paints(renderer, final_row, width, action.rect)
}

fn area(width: u16) -> UiTreeRenderArea {
    UiTreeRenderArea {
        x: 0,
        y: 0,
        width: usize::from(width),
        height: DOCUMENT_HEIGHT,
        scroll_y: 0.0,
    }
}

fn assert_paints(
    renderer: &UiTreeCanvasRenderer,
    root: &katana_ui_core::render_model::UiNode,
    width: u16,
    button: UiTreeHitRect,
) -> Result<(), Box<dyn std::error::Error>> {
    let mut canvas = Canvas::new(usize::from(width), DOCUMENT_HEIGHT, 0);
    renderer.render(&mut canvas, root, area(width));
    for y in [button.y, button.y + button.height - 1] {
        let offset = y * usize::from(width) + button.x;
        let border = canvas
            .pixels()
            .get(offset..offset + button.width)
            .ok_or("paint border missing")?;
        assert!(border.iter().all(|pixel| *pixel != 0));
    }
    Ok(())
}
