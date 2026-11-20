use super::composer;
use super::types::{
    ChatUiRuntimeEffect, ChatUiRuntimeError, ChatUiRuntimeFrame, ChatUiRuntimeInput,
    ChatUiRuntimeViewport,
};
use crate::{ChatUiHistorySessionSurface, ChatUiSurface, ChatUiVendorBarSurface};
use katana_ui_core::facade::UiCoreFacade;
use katana_ui_core::raster_host::UiTreeCanvasRenderer;
use katana_ui_core::text_raster::{
    PlatformTextFaceSelection, PlatformTextRasterConfig, PlatformTextRasterizer,
};
use katana_ui_core::text_surface::TextSurface;
use katana_ui_core::theme::{FontToken, ThemeSnapshot};

const RGBA_CHANNELS: usize = 4;
pub(super) type Rgba = [u8; RGBA_CHANNELS];
const COMPOSER_BACKGROUND_FALLBACK: Rgba = [37, 37, 38, 255];
const COMPOSER_TEXT_FALLBACK: Rgba = [212, 212, 212, 255];
const COMPOSER_SELECTION_FALLBACK: Rgba = [38, 79, 120, 255];
const CANVAS_BACKGROUND_FALLBACK: Rgba = [30, 30, 30, 255];

pub struct ChatUiRuntime {
    pub(super) renderer: UiTreeCanvasRenderer,
    pub(super) canvas_background: u32,
    pub(super) composer_background: u32,
    pub(super) composer_text: Rgba,
    pub(super) composer_selection: u32,
    pub(super) rasterizer: PlatformTextRasterizer,
    pub(super) composer: TextSurface,
    pub(super) font: FontToken,
    pub(super) open_dropdown: Option<String>,
    pub(super) dropdown_scroll_y: u32,
    pub(super) vendor_bar: ChatUiVendorBarSurface,
    pub(super) frame_scroll_y: Option<u32>,
    pub(super) flow_panel: Option<String>,
    pub(super) reveal_composer: bool,
    pub(super) permission_open: bool,
    pub(super) permission_request_id: Option<u64>,
    pub(super) tree_scroll_y: u32,
    pub(super) permission_scroll_y: u32,
    pub(super) history_scroll_y: u32,
    history_session_ids: Vec<String>,
}

impl ChatUiRuntime {
    pub fn light(surface: &ChatUiSurface) -> Result<Self, ChatUiRuntimeError> {
        Self::new(ThemeSnapshot::light(), surface)
    }

    pub fn new(theme: ThemeSnapshot, surface: &ChatUiSurface) -> Result<Self, ChatUiRuntimeError> {
        let canvas_background = background_color(&theme);
        let composer_background = packed_color(&theme, "surface", COMPOSER_BACKGROUND_FALLBACK);
        let composer_text = theme_color(&theme, "text", COMPOSER_TEXT_FALLBACK);
        let composer_selection = packed_color(&theme, "selection", COMPOSER_SELECTION_FALLBACK);
        let font = body_font(&theme)?;
        let text_raster_config = PlatformTextRasterConfig::default();
        Ok(Self {
            renderer: chat_renderer(theme, text_raster_config.clone()),
            canvas_background,
            composer_background,
            composer_text,
            composer_selection,
            rasterizer: PlatformTextRasterizer::new(text_raster_config),
            composer: composer::text_surface(surface),
            font,
            open_dropdown: None,
            dropdown_scroll_y: 0,
            vendor_bar: surface.vendor_bar.clone(),
            frame_scroll_y: None,
            flow_panel: None,
            reveal_composer: false,
            permission_open: false,
            permission_request_id: None,
            tree_scroll_y: 0,
            permission_scroll_y: 0,
            history_scroll_y: 0,
            history_session_ids: Vec::new(),
        })
    }

    pub fn render(
        &mut self,
        surface: &ChatUiSurface,
        viewport: ChatUiRuntimeViewport,
    ) -> Result<ChatUiRuntimeFrame, ChatUiRuntimeError> {
        self.vendor_bar.clone_from(&surface.vendor_bar);
        let _ = self.composer.synchronize_value(&surface.composer.text);
        let request_id = surface
            .vendor_bar
            .permission_request
            .as_ref()
            .map(|request| request.request_id);
        if self.permission_request_id != request_id {
            self.permission_scroll_y = 0;
        }
        self.permission_request_id = request_id;
        self.permission_open = request_id.is_some();
        super::render::frame(self, surface, viewport)
    }

    pub(super) fn sync_history_scroll(
        &mut self,
        visible: bool,
        sessions: &[ChatUiHistorySessionSurface],
        content_height: u32,
        viewport_height: u32,
    ) {
        let session_ids = sessions
            .iter()
            .map(|session| session.session_id.clone())
            .collect::<Vec<_>>();
        if !visible || self.history_session_ids != session_ids {
            self.history_scroll_y = 0;
        }
        self.history_session_ids = session_ids;
        self.history_scroll_y = self
            .history_scroll_y
            .min(content_height.saturating_sub(viewport_height));
    }

    pub fn dispatch(
        &mut self,
        frame: &ChatUiRuntimeFrame,
        input: ChatUiRuntimeInput,
    ) -> Result<Vec<ChatUiRuntimeEffect>, ChatUiRuntimeError> {
        super::input::dispatch(self, frame, input)
    }
}

fn chat_renderer(
    mut theme: ThemeSnapshot,
    config: PlatformTextRasterConfig,
) -> UiTreeCanvasRenderer {
    /* WHY: KUCの文書描画にも、呼び出し元が指定したcode字体のサイズを渡す。 */
    if theme.font("document-code").is_none()
        && let Some(font) = theme.font("code").cloned()
    {
        theme.fonts.push(FontToken {
            name: "document-code".to_owned(),
            ..font
        });
    }
    UiTreeCanvasRenderer::with_text_raster_config(theme, config, PlatformTextFaceSelection::System)
        .with_code_text_raster_config(
            PlatformTextRasterConfig::default(),
            PlatformTextFaceSelection::CandidateChain,
        )
}

fn body_font(theme: &ThemeSnapshot) -> Result<FontToken, ChatUiRuntimeError> {
    UiCoreFacade::new(theme.clone())
        .font("body")
        .cloned()
        .ok_or(ChatUiRuntimeError::MissingBodyFont)
}

fn background_color(theme: &ThemeSnapshot) -> u32 {
    packed_color(theme, "background", CANVAS_BACKGROUND_FALLBACK)
}

fn packed_color(theme: &ThemeSnapshot, name: &str, fallback: Rgba) -> u32 {
    pack_rgb(theme_color(theme, name, fallback))
}

pub(super) fn pack_rgb([red, green, blue, _alpha]: Rgba) -> u32 {
    u32::from_be_bytes([0, red, green, blue])
}

fn theme_color(theme: &ThemeSnapshot, name: &str, fallback: Rgba) -> Rgba {
    theme.color(name).unwrap_or(fallback)
}

#[cfg(test)]
#[path = "state_contract_tests.rs"]
mod state_contract_tests;

#[cfg(test)]
#[path = "state_geometry_tests.rs"]
mod state_geometry_tests;

#[cfg(test)]
#[path = "state_wrap_tests.rs"]
mod state_wrap_tests;

#[cfg(test)]
#[path = "state_code_tests.rs"]
mod state_code_tests;
