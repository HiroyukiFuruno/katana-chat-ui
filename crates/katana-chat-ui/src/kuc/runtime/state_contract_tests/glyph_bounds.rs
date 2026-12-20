use katana_ui_core::raster_host::{Canvas, SelectableTextRun, UiTreeHitRect};
use katana_ui_core::theme::ThemeSnapshot;

const RED_SHIFT: u32 = 16;
const GREEN_SHIFT: u32 = 8;

pub(super) fn assert_hit_matches_glyphs(
    canvas: &Canvas,
    rect: UiTreeHitRect,
    run: &SelectableTextRun,
) {
    assert!(rect.width > 0 && rect.height > 0);
    let (left, right) = glyph_x_bounds(canvas, run);
    assert_eq!(left, rect.x);
    assert_eq!(right - left, rect.width);
    assert!(run.x() <= rect.x && rect.x + rect.width <= run.right());
    assert!(run.y() <= rect.y && rect.y + rect.height <= run.bottom());
}

fn glyph_x_bounds(canvas: &Canvas, run: &SelectableTextRun) -> (usize, usize) {
    let theme = ThemeSnapshot::dark();
    let backgrounds: Vec<u32> = ["background", "code-background", "inline-code-background"]
        .into_iter()
        .filter_map(|token| theme.color(token))
        .map(|rgba| {
            u32::from(rgba[0]) << RED_SHIFT | u32::from(rgba[1]) << GREEN_SHIFT | u32::from(rgba[2])
        })
        .collect();
    let mut left = run.right();
    let mut right = run.x();
    for y in run.y()..run.bottom().min(canvas.height()) {
        for x in run.x()..run.right().min(canvas.width()) {
            let pixel = canvas.pixels()[y * canvas.width() + x];
            if pixel != 0 && !backgrounds.contains(&pixel) {
                left = left.min(x);
                right = right.max(x + 1);
            }
        }
    }
    assert!(left < right, "code run must contain visible glyphs");
    (left, right)
}
