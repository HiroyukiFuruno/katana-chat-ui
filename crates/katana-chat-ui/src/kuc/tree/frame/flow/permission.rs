use super::{ChatUiActionError, ChatUiSurface, ChatUiTreeViewport};
use katana_ui_core::render_model::UiNode;

const DETAIL_HEIGHT: u16 = 124;

pub(super) fn panel(
    surface: &ChatUiSurface,
    viewport: &ChatUiTreeViewport<'_>,
) -> Result<UiNode, ChatUiActionError> {
    /* WHY: 短高では全承認操作の自然高を外側のscrollへ含める。 */
    crate::kuc::permission::panel(
        &surface.vendor_bar,
        viewport.permission_scroll_y,
        viewport.geometry.body_width,
        0,
        DETAIL_HEIGHT,
        viewport.permission_content_height,
    )
}
