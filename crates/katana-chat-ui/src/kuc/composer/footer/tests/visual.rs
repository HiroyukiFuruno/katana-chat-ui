use crate::{ChatSession, ChatUiSurface};
use katana_ui_core::raster_host::{Canvas, UiTreeCanvasRenderer, UiTreeRenderArea};
use katana_ui_core::theme::ThemeSnapshot;

const ACTION_SIZE: u16 = 44;
const ALTERNATE_SVG: &str = r##"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3" fill="#000000"/></svg>"##;

#[test]
fn compact_send_and_stop_paint_svg_instead_of_label() -> Result<(), Box<dyn std::error::Error>> {
    for stopping in [false, true] {
        let mut surface = enabled_surface();
        surface.composer.stop_enabled = stopping;
        let original = paint(&surface, ACTION_SIZE)?;
        surface.composer.send.label = "different localized send label 日本語".into();
        surface.composer.stop.label = "different localized stop label 日本語".into();
        assert_eq!(original.pixels(), paint(&surface, ACTION_SIZE)?.pixels());
        surface.composer.send.icon.svg = ALTERNATE_SVG.into();
        surface.composer.stop.icon.svg = ALTERNATE_SVG.into();
        assert_ne!(original.pixels(), paint(&surface, ACTION_SIZE)?.pixels());
    }
    Ok(())
}

#[test]
fn disabled_normal_send_is_outline_and_visibly_differs() -> Result<(), Box<dyn std::error::Error>> {
    let mut surface = enabled_surface();
    let enabled = paint(&surface, super::super::ACTION_WIDTH)?;
    for disabled_flag in [0, 1, 2] {
        surface.composer.send_available = disabled_flag != 0;
        surface.composer.send_enabled = disabled_flag != 1;
        surface.composer.send.enabled = disabled_flag != 2;
        let button =
            super::super::action::primary_action(&surface.composer, super::super::ACTION_WIDTH)?;
        assert!(button.props().disabled);
        assert_eq!(
            button.props().variant,
            katana_ui_core::render_model::UiVariant::Outline
        );
        assert_ne!(
            enabled.pixels(),
            paint(&surface, super::super::ACTION_WIDTH)?.pixels()
        );
    }
    Ok(())
}

pub(super) fn enabled_surface() -> ChatUiSurface {
    let mut surface = ChatUiSurface::from_render_model(&ChatSession::new().render_model());
    surface.composer.send_available = true;
    surface.composer.send_enabled = true;
    surface.composer.send.enabled = true;
    surface.composer.stop.enabled = true;
    surface
}

fn paint(surface: &ChatUiSurface, width: u16) -> Result<Canvas, Box<dyn std::error::Error>> {
    let button = super::super::action::primary_action(&surface.composer, width)?;
    let renderer = UiTreeCanvasRenderer::new(ThemeSnapshot::light());
    let area = UiTreeRenderArea {
        x: 0,
        y: 0,
        width: usize::from(width),
        height: usize::from(ACTION_SIZE),
        scroll_y: 0.0,
    };
    let mut canvas = Canvas::new(area.width, area.height, 0);
    renderer.render(&mut canvas, &button, area);
    Ok(canvas)
}
