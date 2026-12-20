use super::fixtures::{long_storybook_surface, long_wrapped_history_surface};
use super::history_geometry::full_history_content_height;
use super::pixel::{has_non_background_ink, history_scroll_rect};
use super::scroll::scroll_history_to_end;
use crate::kuc::runtime::tests::helpers::{find_node, hit};
use crate::kuc::{
    ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, ChatUiRuntimeInput,
    ChatUiRuntimeViewport,
};
use crate::{ChatUiAction, ChatUiHistorySessionSurface};

#[test]
fn narrow_history_rows_wrap_all_visible_fields_without_clipping()
-> Result<(), Box<dyn std::error::Error>> {
    let mut surface = long_storybook_surface()?;
    surface.history_panel.visible = true;
    surface.history_panel.sessions = vec![ChatUiHistorySessionSurface {
        session_id: "long-history".to_string(),
        title: "A deliberately long history title that must wrap inside the narrow selection row"
            .to_string(),
        provider_id: "fixture-provider".to_string(),
        provider_label: "A deliberately long provider label".to_string(),
        updated_at_label: "updated just now in the narrow fixture viewport".to_string(),
        preview: "A deliberately long preview that must remain visible below the wrapped title and metadata"
            .to_string(),
    }];
    let viewport = ChatUiRuntimeViewport::new(320, 500, 1.0);
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let frame = runtime.render(&surface, viewport)?;
    let row =
        find_node(frame.tree.root(), "chat.history.session.0").ok_or("missing history row")?;
    assert!(
        row.props().label.is_empty(),
        "row label must not duplicate the wrapped title"
    );
    for suffix in ["title", "meta", "preview"] {
        assert_wrapped_history_field(&runtime, &frame, suffix)?;
    }
    assert_history_selection_covers_wrapped_row(&mut runtime, &frame, "long-history")?;
    Ok(())
}

fn assert_history_selection_covers_wrapped_row(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    session_id: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let action = frame
        .action_hits
        .iter()
        .find(|hit| hit.action.payload.contains(session_id))
        .ok_or("missing long history selection action")?;
    for suffix in ["title", "meta", "preview"] {
        assert_history_child_inside_action(frame, action, 0, suffix)?;
    }
    dispatch_history_preview(runtime, frame, session_id)
}

fn assert_history_child_inside_action(
    frame: &ChatUiRuntimeFrame,
    action: &katana_ui_core::raster_host::UiTreeHostActionHit,
    index: usize,
    suffix: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let node_id = format!("chat.history.session.{index}.{suffix}");
    let child = hit(&frame.node_hits, &node_id).ok_or("missing history child hit")?;
    assert!(
        child.rect.x >= action.rect.x
            && child.rect.y >= action.rect.y
            && child.rect.x + child.rect.width <= action.rect.x + action.rect.width
            && child.rect.y + child.rect.height <= action.rect.y + action.rect.height,
        "{node_id} exceeds action: child={:?} action={:?}",
        child.rect,
        action.rect
    );
    Ok(())
}

fn assert_wrapped_history_field(
    runtime: &ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    suffix: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let node_id = format!("chat.history.session.0.{suffix}");
    let node = find_node(frame.tree.root(), &node_id).ok_or("missing wrapped history field")?;
    assert_eq!(
        katana_ui_core::render_model::UiTextWrapMode::Wrap,
        node.props().text.wrap,
        "{node_id} must use public KUC wrapping"
    );
    let hit = hit(&frame.node_hits, &node_id).ok_or("missing wrapped history field bounds")?;
    assert!(
        hit.rect.height >= 40,
        "{node_id} did not grow for its long value"
    );
    assert!(has_non_background_ink(runtime, frame, hit.rect));
    Ok(())
}

#[test]
fn wrapped_history_rows_keep_adjacent_bounds_and_last_preview_selectable()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = long_wrapped_history_surface()?;
    let viewport = ChatUiRuntimeViewport::new(320, 500, 1.0);
    let mut runtime = ChatUiRuntime::light(&surface)?;
    let full_content_height = full_history_content_height(&mut runtime, &surface, viewport.width)?;
    let opened = runtime.render(&surface, viewport)?;
    let action0 = history_action(&opened, 0)?;
    let action1 = history_action(&opened, 1)?;
    assert!(action0.rect.y + action0.rect.height <= action1.rect.y);
    for index in [0, 1] {
        let action = history_action(&opened, index)?;
        for suffix in ["title", "meta", "preview"] {
            assert_history_child_inside_action(&opened, action, index, suffix)?;
        }
    }
    scroll_history_to_end(&mut runtime, &opened)?;
    let scrolled = runtime.render(&surface, viewport)?;
    let history_scroll = find_node(scrolled.tree.root(), "chat.history.scroll")
        .ok_or("missing history scroll node")?;
    assert_eq!(
        full_content_height as u32,
        history_scroll.props().scroll_area.content_height,
        "history content height must retain full unbounded KUC hit extent"
    );
    assert_last_history_preview_selectable(&mut runtime, &scrolled)?;
    Ok(())
}

fn assert_last_history_preview_selectable(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
) -> Result<(), Box<dyn std::error::Error>> {
    let last_action = history_action(frame, 19)?;
    for suffix in ["title", "meta", "preview"] {
        assert_history_child_inside_action(frame, last_action, 19, suffix)?;
    }
    let preview = hit(&frame.node_hits, "chat.history.session.19.preview")
        .ok_or("missing last preview hit")?;
    let history_viewport = history_scroll_rect(frame)?;
    assert!(
        preview.rect.y + preview.rect.height
            <= history_viewport.y as usize + history_viewport.height as usize
    );
    let (x, y) = preview.rect.center_point();
    let effects = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection: false,
        },
    )?;
    assert!(effects.iter().any(|effect| matches!(
        effect,
        ChatUiRuntimeEffect::Action(ChatUiAction::SelectHistory { session_id })
            if session_id == "storybook-history-19"
    )));
    Ok(())
}

pub(super) fn history_action(
    frame: &ChatUiRuntimeFrame,
    index: usize,
) -> Result<&katana_ui_core::raster_host::UiTreeHostActionHit, Box<dyn std::error::Error>> {
    let target = format!("chat.history.session.{index}");
    frame
        .action_hits
        .iter()
        .find(|hit| hit.action.target.as_str() == target)
        .ok_or_else(|| format!("missing history action {target}").into())
}

pub(super) fn dispatch_history_preview(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    session_id: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let preview =
        hit(&frame.node_hits, "chat.history.session.0.preview").ok_or("missing preview hit")?;
    let (x, y) = preview.rect.center_point();
    let effects = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::PointerPress {
            x,
            y,
            extend_selection: false,
        },
    )?;
    assert!(effects.iter().any(|effect| matches!(
        effect,
        ChatUiRuntimeEffect::Action(ChatUiAction::SelectHistory { session_id: selected })
            if selected == session_id
    )));
    Ok(())
}
