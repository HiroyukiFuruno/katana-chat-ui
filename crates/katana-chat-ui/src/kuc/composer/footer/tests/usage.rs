use crate::ChatUiSurface;
use crate::kuc::{ChatUiRuntime, ChatUiRuntimeFrame, ChatUiRuntimeViewport};
use katana_ui_core::raster_host::UiTreeHitRect;

const HEIGHT: u32 = 900;
const USAGE_ID: &str = "chat.composer.usage";

#[test]
fn runtime_usage_text_never_paints_over_primary_action() -> Result<(), Box<dyn std::error::Error>> {
    for width in [44, 52, 64, 76, 84, 85, 92, 96, 128, 640] {
        for stopping in [false, true] {
            let mut surface = super::visual::enabled_surface();
            surface.composer.stop_enabled = stopping;
            surface.usage.context_percentage = 0;
            let before = frame(&surface, width)?;
            surface.usage.context_percentage = 100;
            let after = frame(&surface, width)?;
            let primary = primary_rect(&after, stopping)?;
            assert_usage_separated(&after, primary, width);
            assert_same_primary_pixels(&before, &after, primary);
        }
    }
    Ok(())
}

fn frame(
    surface: &ChatUiSurface,
    width: u32,
) -> Result<ChatUiRuntimeFrame, Box<dyn std::error::Error>> {
    let mut runtime = ChatUiRuntime::light(surface)?;
    Ok(runtime.render(surface, ChatUiRuntimeViewport::new(width, HEIGHT, 1.0))?)
}

fn primary_rect(
    frame: &ChatUiRuntimeFrame,
    stopping: bool,
) -> Result<UiTreeHitRect, Box<dyn std::error::Error>> {
    let id = if stopping {
        "chat.composer.stop"
    } else {
        "chat.composer.submit"
    };
    Ok(frame
        .action_hits
        .iter()
        .find(|hit| hit.action.target.as_str() == id)
        .ok_or("primary action hit missing")?
        .rect)
}

fn assert_usage_separated(frame: &ChatUiRuntimeFrame, primary: UiTreeHitRect, width: u32) {
    assert_eq!(primary.height, usize::from(super::super::ACTION_HEIGHT));
    assert!(
        frame
            .node_hits
            .iter()
            .any(|hit| hit.node_id.as_str() == USAGE_ID),
        "usage text missing at width {width}"
    );
    if let Some(usage) = frame
        .node_hits
        .iter()
        .find(|hit| hit.node_id.as_str() == USAGE_ID)
    {
        assert!(
            usage.rect.y + usage.rect.height <= primary.y,
            "usage text overlaps primary at width {width}"
        );
        assert!(usage.rect.x + usage.rect.width <= width as usize);
    } else {
        assert_ne!(width, 640, "normal usage missing");
    }
}

fn assert_same_primary_pixels(
    before: &ChatUiRuntimeFrame,
    after: &ChatUiRuntimeFrame,
    rect: UiTreeHitRect,
) {
    assert_eq!(
        after.composer.bounds.height,
        u32::from(crate::kuc::composer::INPUT_HEIGHT)
    );
    let width = after.rgba.width as usize;
    for y in rect.y..rect.y + rect.height {
        for x in rect.x..rect.x + rect.width {
            assert_eq!(
                before.rgba.pixels[y * width + x],
                after.rgba.pixels[y * width + x]
            );
        }
    }
}

#[test]
fn full_width_usage_text_retains_exact_raw_information_without_actions()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = super::visual::enabled_surface();
    surface.usage.used_tokens = 17;
    surface.usage.max_tokens = 29;
    surface.usage.context_percentage = 58;
    surface.usage.context_status = "状態\r\n保留".into();
    surface.usage.account_label = "account 日本語\rraw".into();
    let original = surface.usage.clone();
    let expected = "17 / 29 (58%) 状態\r\n保留 account 日本語\rraw";
    for width in [44, 52, 64, 320, 560] {
        let footer = crate::kuc::composer::composer(
            &surface.composer,
            &surface.vendor_bar,
            &surface.usage,
            None,
            width,
        )?;
        let usage = super::find_node(&footer, USAGE_ID).ok_or("usage text missing")?;
        assert_usage_information(usage, expected);
    }
    assert_eq!(surface.usage, original);
    Ok(())
}

#[test]
fn usage_information_has_real_public_text_glyphs() -> Result<(), Box<dyn std::error::Error>> {
    let surface = super::visual::enabled_surface();
    let original = surface.clone();
    let footer = crate::kuc::composer::composer(
        &surface.composer,
        &surface.vendor_bar,
        &surface.usage,
        None,
        320,
    )?;
    let usage = super::find_node(&footer, USAGE_ID).ok_or("usage Text missing")?;
    let mut text = usage.props().text.clone();
    for span in &mut text.spans {
        span.text.clear();
    }
    let empty = katana_ui_core::render_model::UiNode::new(usage.kind(), "")
        .common(usage.props().common.clone())
        .font_role(usage.props().font_role.clone())
        .text(text);
    assert_eq!(empty.props().common, usage.props().common);
    assert_eq!(empty.props().text.wrap, usage.props().text.wrap);
    assert_ne!(paint_usage(usage), paint_usage(&empty));
    assert_eq!(surface, original);
    Ok(())
}

fn paint_usage(node: &katana_ui_core::render_model::UiNode) -> Vec<u32> {
    use katana_ui_core::raster_host::{Canvas, UiTreeCanvasRenderer, UiTreeRenderArea};
    use katana_ui_core::theme::ThemeSnapshot;
    const WIDTH: usize = 320;
    const HEIGHT: usize = 100;
    let mut canvas = Canvas::new(WIDTH, HEIGHT, 0);
    UiTreeCanvasRenderer::new(ThemeSnapshot::light()).render(
        &mut canvas,
        node,
        UiTreeRenderArea {
            x: 0,
            y: 0,
            width: WIDTH,
            height: HEIGHT,
            scroll_y: 0.0,
        },
    );
    canvas.pixels().to_vec()
}

fn assert_usage_information(usage: &katana_ui_core::render_model::UiNode, expected: &str) {
    assert_eq!(usage.kind(), katana_ui_core::render_model::UiNodeKind::Text);
    assert_eq!(usage.props().label, expected);
    assert_eq!(usage.props().accessibility_label, expected);
    assert_eq!(
        usage
            .props()
            .text
            .spans
            .iter()
            .map(|span| span.text.as_str())
            .collect::<String>(),
        expected
    );
    assert!(katana_ui_core::render_model::UiHostActionPlan::collect_from_root(usage).is_empty());
}
