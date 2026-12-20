use super::{ChatUiActionError, node};
use crate::{ChatUiComposerSurface, ChatUiUsageSurface, ChatUiVendorBarSurface};
use katana_ui_core::render_model::{
    UiCommonProps, UiDimension, UiDisplay, UiInteractionState, UiLayoutAxis, UiNode, UiNodeKind,
    UiPosition, UiTextAreaNewlineKey, UiTextAreaProps, UiTextAreaSubmitKey,
};

mod attachments;
mod footer;

pub(super) const INPUT_HEIGHT: u16 = 88;
const MIN_COMPOSER_HEIGHT: u16 = 160;
pub(super) const DEFAULT_COMPOSER_WIDTH: u16 = 560;

pub(super) fn composer(
    surface: &ChatUiComposerSurface,
    vendor: &ChatUiVendorBarSurface,
    usage_surface: &ChatUiUsageSurface,
    open_dropdown: Option<&str>,
    available_width: u16,
) -> Result<UiNode, ChatUiActionError> {
    let composer = base_composer(surface, usage_surface);
    let composer = attachments::append(composer, surface, available_width)?;
    let composer = composer.child(footer::footer(
        surface,
        vendor,
        open_dropdown,
        available_width,
    )?);
    Ok(composer)
}

pub(super) fn height(control_count: usize, available_width: u16) -> u16 {
    INPUT_HEIGHT
        .saturating_add(footer::height(control_count, available_width))
        .max(MIN_COMPOSER_HEIGHT)
}

fn base_composer(surface: &ChatUiComposerSurface, usage_surface: &ChatUiUsageSurface) -> UiNode {
    composer_panel()
        .child(footer::usage(usage_surface))
        .child(composer_input(surface))
}

fn composer_panel() -> UiNode {
    node::container(UiNodeKind::Stack, "", "chat.composer")
        .accessibility_label("Composer")
        .common(
            UiCommonProps::default()
                .display(UiDisplay::Flex)
                .layout_axis(UiLayoutAxis::Vertical)
                .position(UiPosition::Sticky),
        )
}

fn composer_input(surface: &ChatUiComposerSurface) -> UiNode {
    let input = UiNode::new(UiNodeKind::TextArea, &surface.placeholder)
        .stable_node_id("chat.composer.input")
        .placeholder(&surface.placeholder)
        .interaction(UiInteractionState {
            value: surface.text.clone(),
            ..UiInteractionState::default()
        })
        .text_area(UiTextAreaProps {
            ime_enabled: surface.ime_enabled,
            submit_key: UiTextAreaSubmitKey::ModEnter,
            newline_key: UiTextAreaNewlineKey::Enter,
            ..UiTextAreaProps::default()
        });
    node::container(UiNodeKind::Stack, "", "chat.composer.input-slot")
        .common(UiCommonProps::default().height(UiDimension::px(INPUT_HEIGHT)))
        .child(input)
}
