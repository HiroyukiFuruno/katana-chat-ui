use super::composer;
use katana_ui_core::render_model::UiRect;

const GUTTER: u16 = 16;
const MIN_ACTION_WIDTH: u16 = 44;
const MAX_BODY_WIDTH: u16 = 560;

#[derive(Clone, Copy)]
pub(in crate::kuc) struct FrameGeometry {
    pub(in crate::kuc) viewport_width: u16,
    pub(in crate::kuc) viewport_height: u16,
    pub(in crate::kuc) body_width: u16,
    pub(in crate::kuc) side_margin: u16,
    pub(in crate::kuc) header_top: u16,
    pub(in crate::kuc) header_height: u16,
    pub(in crate::kuc) thread_top: u16,
    pub(in crate::kuc) thread_height: u16,
    pub(in crate::kuc) composer_height: u16,
    composer_top: u16,
}

impl FrameGeometry {
    pub(in crate::kuc) fn from_viewport(
        width: u32,
        height: u32,
        control_count: usize,
        header_height: u16,
    ) -> Self {
        let body_width = body_width(width);
        let composer_height = composer::height(control_count, body_width);
        Self::measured(width, height, header_height, composer_height)
    }

    pub(in crate::kuc) fn with_composer_height(self, height: u32, composer_height: u16) -> Self {
        Self::measured(
            u32::from(self.viewport_width),
            height,
            self.header_height,
            composer_height.max(self.composer_height),
        )
    }

    fn measured(width: u32, height: u32, header_height: u16, composer_height: u16) -> Self {
        let viewport_width = clamp_dimension(width).max(1);
        let body_width = body_width(width);
        let thread_top = GUTTER.saturating_add(header_height).saturating_add(GUTTER);
        let minimum_height = thread_top
            .saturating_add(composer_height)
            .saturating_add(GUTTER)
            .saturating_add(1);
        let viewport_height = clamp_dimension(height).max(minimum_height);
        let composer_top = viewport_height.saturating_sub(GUTTER.saturating_add(composer_height));
        Self {
            viewport_width,
            viewport_height,
            body_width,
            side_margin: viewport_width.saturating_sub(body_width) / 2,
            header_top: GUTTER,
            header_height,
            thread_top,
            thread_height: composer_top.saturating_sub(thread_top),
            composer_height,
            composer_top,
        }
    }

    pub(in crate::kuc) fn composer_top(self) -> u16 {
        self.composer_top
    }

    pub(in crate::kuc) fn composer_input_bounds(self) -> UiRect {
        UiRect::new(
            i32::from(self.side_margin),
            i32::from(self.composer_top),
            u32::from(self.body_width),
            u32::from(composer::INPUT_HEIGHT),
        )
    }
}

pub(in crate::kuc) fn body_width(width: u32) -> u16 {
    let width = clamp_dimension(width).max(1);
    let gutter = GUTTER.min(width.saturating_sub(MIN_ACTION_WIDTH) / 2);
    width.saturating_sub(gutter * 2).min(MAX_BODY_WIDTH)
}

fn clamp_dimension(value: u32) -> u16 {
    u16::try_from(value.min(u32::from(u16::MAX))).unwrap_or(u16::MAX)
}
