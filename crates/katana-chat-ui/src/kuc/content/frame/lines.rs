use crate::ChatUiMessageSurface;

const ESTIMATED_WRAP_CHARACTER_WIDTH: u16 = 8;

pub(super) fn thinking_line_count(surface: &ChatUiMessageSurface, width: u16) -> usize {
    let Some(thinking) = &surface.thinking else {
        return 0;
    };
    let label_lines = wrapped_line_count(&thinking.label, width);
    if !thinking.expanded {
        return label_lines;
    }
    thinking.entries.iter().fold(label_lines, |lines, entry| {
        lines.saturating_add(wrapped_line_count(entry, width))
    })
}

pub(super) fn wrapped_line_count(content: &str, width: u16) -> usize {
    let characters_per_line = usize::from(width / ESTIMATED_WRAP_CHARACTER_WIDTH).max(1);
    content
        .lines()
        .fold(0_usize, |count, line| {
            let characters = line.chars().count().max(1);
            count.saturating_add(
                characters
                    .saturating_add(characters_per_line.saturating_sub(1))
                    .saturating_div(characters_per_line),
            )
        })
        .max(1)
}

pub(super) fn status_line_count(surface: &ChatUiMessageSurface) -> usize {
    if surface.status_label.trim().is_empty() {
        return 0;
    }
    surface.status_label.lines().count().max(1)
}
pub(super) fn visible_body_lines(surface: &ChatUiMessageSurface, width: u16) -> usize {
    if surface.body.trim().is_empty() {
        surface
            .activity
            .as_ref()
            .map_or(0, |activity| wrapped_line_count(&activity.label, width))
    } else {
        wrapped_line_count(&surface.body, width)
    }
}
