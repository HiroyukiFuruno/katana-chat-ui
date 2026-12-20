use super::pixel::document_hits;
use super::pixel::px;
use crate::kuc::ChatUiRuntime;
use crate::kuc::ChatUiRuntimeFrame;
use crate::kuc::runtime::tests::helpers::find_node;

pub(super) fn assert_message_content_fits_row(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    message_id: u64,
) -> Result<(), Box<dyn std::error::Error>> {
    let row_id = format!("chat.message.{message_id}.row");
    let row = find_node(frame.tree.root(), &row_id).ok_or("missing message row")?;
    let row_height = px(&row.props().common.height)?;
    let (top_padding, bottom_padding) = message_card_padding(frame, message_id)?;
    let row_top = row_top_for(frame, message_id)?;
    let (first_y, content_bottom) = message_content_extent(runtime, frame, message_id)?;
    assert_message_extent_in_row(
        &row_id,
        row_top,
        row_height,
        top_padding,
        bottom_padding,
        first_y,
        content_bottom,
    );
    Ok(())
}

fn message_card_padding(
    frame: &ChatUiRuntimeFrame,
    message_id: u64,
) -> Result<(usize, usize), Box<dyn std::error::Error>> {
    let card = find_node(frame.tree.root(), &format!("chat.message.{message_id}"))
        .ok_or("missing message card")?;
    Ok((
        px(&card.props().common.padding.top)?,
        px(&card.props().common.padding.bottom)?,
    ))
}

pub(super) fn message_content_extent(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    message_id: u64,
) -> Result<(usize, usize), Box<dyn std::error::Error>> {
    let content_prefix = format!("chat.message.{message_id}.");
    let measured_hits = document_hits(runtime, frame);
    let content_hits = measured_hits
        .iter()
        .filter(|hit| hit.node_id.as_str().starts_with(&content_prefix))
        .collect::<Vec<_>>();
    let first_y = content_hits
        .iter()
        .map(|hit| hit.rect.y)
        .min()
        .ok_or("message must have a rendered descendant")?;
    let content_bottom = content_hits
        .iter()
        .map(|hit| hit.rect.y.saturating_add(hit.rect.height))
        .max()
        .ok_or("message must have a rendered descendant")?;
    Ok((first_y, content_bottom))
}

fn assert_message_extent_in_row(
    row_id: &str,
    row_top: usize,
    row_height: usize,
    top_padding: usize,
    bottom_padding: usize,
    first_y: usize,
    content_bottom: usize,
) {
    let row_bottom = row_top.saturating_add(row_height);
    assert!(first_y >= row_top.saturating_add(top_padding));
    assert!(
        content_bottom.saturating_add(bottom_padding) <= row_bottom,
        "{row_id} ends at {row_bottom}, but content ends at {content_bottom} with {bottom_padding}px bottom padding"
    );
}

fn row_top_for(
    frame: &ChatUiRuntimeFrame,
    message_id: u64,
) -> Result<usize, Box<dyn std::error::Error>> {
    let thread = find_node(frame.tree.root(), "chat.frame.thread").ok_or("missing thread frame")?;
    let mut top = px(&thread.props().common.margin.top)?;
    for id in 1..message_id {
        let row = find_node(frame.tree.root(), &format!("chat.message.{id}.row"))
            .ok_or("missing preceding message row")?;
        top = top.saturating_add(px(&row.props().common.height)?);
    }
    Ok(top)
}

pub(super) fn assert_thread_content_covers_rows(
    frame: &ChatUiRuntimeFrame,
    message_ids: &[u64],
) -> Result<(), Box<dyn std::error::Error>> {
    let expected_height = message_ids.iter().try_fold(0_usize, |height, id| {
        let row = find_node(frame.tree.root(), &format!("chat.message.{id}.row"))
            .ok_or("missing message row")?;
        Ok::<_, Box<dyn std::error::Error>>(height.saturating_add(px(&row.props().common.height)?))
    })?;
    let thread = find_node(frame.tree.root(), "chat.thread").ok_or("missing thread scroll area")?;
    let required_height = u32::try_from(expected_height)?;

    let expected_height = required_height.max(thread.props().scroll_area.viewport_height);
    assert_eq!(expected_height, thread.props().scroll_area.content_height);
    Ok(())
}
