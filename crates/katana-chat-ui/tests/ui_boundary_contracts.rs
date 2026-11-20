use katana_chat_ui::kuc::{ChatUiRuntime, ChatUiRuntimeInput, ChatUiRuntimeViewport};

const VIEWPORT: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(640, 480, 1.0);
const PROVIDER: &str = "chat.chrome.provider-selector";
const SETTINGS: &str = "chat.composer.settings";
const OVERFLOW_LINES: usize = 4096;
const DRAFT: &str = "保持する draft";
const INSERT: &str = "追加";

#[path = "ui_boundary_contracts/helpers.rs"]
mod helpers;

#[path = "ui_boundary_contracts/residual/attachments.rs"]
mod residual_attachments;
#[path = "ui_boundary_contracts/residual/fixtures.rs"]
mod residual_fixtures;
#[path = "ui_boundary_contracts/residual/group_modes.rs"]
mod residual_group_modes;
#[path = "ui_boundary_contracts/residual/helpers.rs"]
mod residual_helpers;
#[path = "ui_boundary_contracts/residual/panels.rs"]
mod residual_panels;
#[path = "ui_boundary_contracts/residual/public_bounds.rs"]
mod residual_public_bounds;
#[path = "ui_boundary_contracts/residual/scroll.rs"]
mod residual_scroll;
#[path = "ui_boundary_contracts/residual/surfaces.rs"]
mod residual_surfaces;
#[path = "ui_boundary_contracts/residual/unsupported.rs"]
mod residual_unsupported;

use helpers::{assert_edit_closes_panel, assert_geometry_error, press, surface};

#[test]
fn japanese_title_above_header_measurement_limit_returns_explicit_error()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = surface();
    surface.chrome.title = "日本語の会話\n".repeat(OVERFLOW_LINES);
    let mut runtime = ChatUiRuntime::light(&surface)?;
    assert_geometry_error(
        runtime.render(&surface, VIEWPORT),
        "header",
        "measured header bounds",
    );
    Ok(())
}

#[test]
fn oversized_provider_and_settings_rows_return_explicit_measurement_errors()
-> Result<(), Box<dyn std::error::Error>> {
    for trigger in [PROVIDER, SETTINGS] {
        let mut surface = surface();
        let mut runtime = ChatUiRuntime::light(&surface)?;
        let frame = runtime.render(&surface, VIEWPORT)?;
        press(&mut runtime, &frame, trigger)?;
        let expected = if trigger == PROVIDER {
            surface.vendor_bar.vendor_options[0].label = "日本語の候補\n".repeat(OVERFLOW_LINES);
            "chat.chrome.provider-option.0.row"
        } else {
            surface.vendor_bar.controls[0].label = "日本語の設定\n".repeat(OVERFLOW_LINES);
            "chat.composer.control.0.field"
        };
        assert_geometry_error(
            runtime.render(&surface, VIEWPORT),
            expected,
            "selection row",
        );
    }
    Ok(())
}

#[test]
fn typing_and_pasting_close_each_local_panel_and_preserve_existing_draft()
-> Result<(), Box<dyn std::error::Error>> {
    for trigger in [PROVIDER, SETTINGS] {
        for input in [
            ChatUiRuntimeInput::Text(INSERT.into()),
            ChatUiRuntimeInput::ClipboardPaste(INSERT.into()),
        ] {
            assert_edit_closes_panel(trigger, input)?;
        }
    }
    Ok(())
}

#[test]
fn zero_and_tiny_viewports_keep_hits_inside_the_physical_raster()
-> Result<(), Box<dyn std::error::Error>> {
    const SMALL_VIEWPORTS: [(u32, u32); 4] = [(0, 0), (1, 1), (16, 8), (44, 32)];
    let surface = surface();
    for (width, height) in SMALL_VIEWPORTS {
        let mut runtime = ChatUiRuntime::light(&surface)?;
        let frame = runtime.render(&surface, ChatUiRuntimeViewport::new(width, height, 1.0))?;
        assert_eq!((frame.rgba.width, frame.rgba.height), (width, height));
        assert_eq!(
            frame.rgba.pixels.len(),
            frame.rgba.width as usize * frame.rgba.height as usize
        );
        for hit in &frame.node_hits {
            assert!(
                hit.rect.x.saturating_add(hit.rect.width) <= frame.rgba.width as usize,
                "node {} exceeds physical width at {width}x{height}",
                hit.node_id.as_str()
            );
            assert!(
                hit.rect.y.saturating_add(hit.rect.height) <= frame.rgba.height as usize,
                "node {} exceeds physical height at {width}x{height}",
                hit.node_id.as_str()
            );
        }
        for hit in &frame.action_hits {
            assert!(hit.rect.x.saturating_add(hit.rect.width) <= frame.rgba.width as usize);
            assert!(hit.rect.y.saturating_add(hit.rect.height) <= frame.rgba.height as usize);
        }
    }
    Ok(())
}
