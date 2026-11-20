use katana_chat_ui::kuc::{
    ChatUiRuntime, ChatUiRuntimeEffect, ChatUiRuntimeFrame, ChatUiRuntimeInput,
    ChatUiRuntimeViewport,
};
use katana_chat_ui::{Attachment, ChatUiAction, ChatUiActionMapper, ChatUiSurface};
use katana_ui_core::render_model::{UiNode, UiRect, UiScrollAreaProps};

pub(super) type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;
pub(super) const SHORT: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(240, 201, 1.0);
pub(super) const NORMAL: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(640, 900, 1.0);

pub(super) fn attached_surface() -> ChatUiSurface {
    let mut source = super::helpers::surface();
    source.composer.attachments = (0..3)
        .map(|index| Attachment::text(format!("添付-{index}"), format!("raw payload-{index}")))
        .collect();
    source
}

pub(super) fn node<'a>(root: &'a UiNode, id: &str) -> Option<&'a UiNode> {
    if root.id().as_str() == id {
        return Some(root);
    }
    root.children().iter().find_map(|child| node(child, id))
}

pub(super) fn scroll(frame: &ChatUiRuntimeFrame) -> TestResult<&UiScrollAreaProps> {
    node(frame.tree.root(), "chat.frame.scroll")
        .map(|node| &node.props().scroll_area)
        .ok_or_else(|| "outer scroll missing".into())
}

pub(super) fn wheel(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    point: (f32, f32),
    delta: i32,
) -> TestResult {
    let effects = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::Scroll {
            x: point.0,
            y: point.1,
            delta_x: 0,
            delta_y: delta,
        },
    )?;
    no_actions(&effects);
    Ok(())
}

pub(super) fn focused(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
    viewport: ChatUiRuntimeViewport,
) -> TestResult<ChatUiRuntimeFrame> {
    let frame = runtime.render(source, viewport)?;
    let bounds = frame.composer.bounds;
    let effects = runtime.dispatch(
        &frame,
        ChatUiRuntimeInput::PointerPress {
            x: (bounds.x + 8) as f32,
            y: (bounds.y + 8) as f32,
            extend_selection: false,
        },
    )?;
    no_actions(&effects);
    runtime.render(source, viewport).map_err(Into::into)
}

pub(super) fn no_actions(effects: &[ChatUiRuntimeEffect]) {
    assert!(
        !effects
            .iter()
            .any(|effect| matches!(effect, ChatUiRuntimeEffect::Action(_)))
    );
}

pub(super) fn changed(effects: &[ChatUiRuntimeEffect], expected: &str) {
    no_actions(effects);
    let changes = effects
        .iter()
        .filter_map(|effect| match effect {
            ChatUiRuntimeEffect::DraftChanged(value) => Some(value.as_str()),
            _ => None,
        })
        .collect::<Vec<_>>();
    assert_eq!(changes, [expected]);
}

pub(super) fn caret_visible(frame: &ChatUiRuntimeFrame) {
    let caret = frame.composer.text_surface.selection.caret;
    assert!(
        inside(frame.composer.bounds, caret),
        "caret={caret:?}, input={:?}",
        frame.composer.bounds
    );
    assert!(inside(
        UiRect::new(0, 0, frame.viewport.width, frame.viewport.height),
        caret
    ));
    assert!(caret_ink(frame, caret), "visible caret must be painted");
}

fn caret_ink(frame: &ChatUiRuntimeFrame, caret: UiRect) -> bool {
    let physical = |value: i32| (value as f32 * frame.viewport.scale_factor).round() as usize;
    let sample = frame.composer.bounds;
    let background = frame
        .rgba
        .pixels
        .get(physical(sample.y + 4) * frame.rgba.width as usize + physical(sample.x + 4));
    (physical(caret.y)..physical(caret.y.saturating_add_unsigned(caret.height))).any(|y| {
        frame
            .rgba
            .pixels
            .get(y * frame.rgba.width as usize + physical(caret.x))
            .is_some_and(|pixel| Some(pixel) != background)
    })
}

pub(super) fn inside(outer: UiRect, inner: UiRect) -> bool {
    inner.x >= outer.x
        && inner.y >= outer.y
        && inner.x.saturating_add_unsigned(inner.width)
            <= outer.x.saturating_add_unsigned(outer.width)
        && inner.y.saturating_add_unsigned(inner.height)
            <= outer.y.saturating_add_unsigned(outer.height)
}

pub(super) fn clipped(frame: &ChatUiRuntimeFrame) {
    for hit in &frame.node_hits {
        assert!(hit.rect.x + hit.rect.width <= frame.viewport.width as usize);
        assert!(hit.rect.y + hit.rect.height <= frame.viewport.height as usize);
    }
    for hit in &frame.action_hits {
        assert!(hit.rect.x + hit.rect.width <= frame.viewport.width as usize);
        assert!(hit.rect.y + hit.rect.height <= frame.viewport.height as usize);
    }
}

pub(super) fn action(
    runtime: &mut ChatUiRuntime,
    frame: &ChatUiRuntimeFrame,
    expected: ChatUiAction,
) -> TestResult {
    let hit = frame
        .action_hits
        .iter()
        .find(|hit| {
            ChatUiActionMapper::from_host_action(&hit.action).is_ok_and(|action| action == expected)
        })
        .ok_or_else(|| format!("typed action missing: {expected:?}"))?;
    let point = hit.center_point();
    let effects = runtime.dispatch(
        frame,
        ChatUiRuntimeInput::PointerPress {
            x: point.0,
            y: point.1,
            extend_selection: false,
        },
    )?;
    let actions = effects
        .iter()
        .filter_map(|effect| match effect {
            ChatUiRuntimeEffect::Action(action) => Some(action),
            _ => None,
        })
        .collect::<Vec<_>>();
    assert_eq!(actions, [&expected]);
    Ok(())
}
