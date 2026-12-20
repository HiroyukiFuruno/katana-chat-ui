#[path = "state_contract_tests/bidi_selection.rs"]
mod bidi_selection;
#[path = "state_contract_tests/code_raster.rs"]
mod code_raster;
#[path = "state_contract_tests/glyph_bounds.rs"]
mod glyph_bounds;

const WIDTH: usize = 640;
const HEIGHT: usize = 160;
const LINK: &str = "https://example.test/bidi-code";
const SELECTION_COLOR: u32 = 0x00ff00;
