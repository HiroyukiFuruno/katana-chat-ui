pub(in crate::kuc::runtime::input) fn scroll_offset(current: u32, delta: i32) -> u32 {
    if delta.is_negative() {
        current.saturating_sub(delta.unsigned_abs())
    } else {
        current.saturating_add(delta as u32)
    }
}
