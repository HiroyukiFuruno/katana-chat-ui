//! 公開Viewを同一idのまま委譲し、実入力配送だけを診断する。
use std::{any::Any, borrow::Cow};

use floem::{
    AppState, View, ViewId,
    context::{ComputeLayoutCx, EventCx, LayoutCx, PaintCx, StyleCx, UpdateCx},
    event::{Event, EventPropagation},
    keyboard::KeyEventExtModifierSupplement,
    keyboard::{Key, NamedKey},
    kurbo::Rect,
    style::{Style, StyleClassRef},
    taffy::tree::NodeId,
};
use serde_json::Value;

use super::diagnostics::{object, record};

pub(super) fn observe<V: View>(inner: V, name: &'static str) -> impl View {
    InputObserver { inner, name }
}

struct InputObserver<V> {
    inner: V,
    name: &'static str,
}

impl<V: View> View for InputObserver<V> {
    fn id(&self) -> ViewId {
        self.inner.id()
    }

    fn view_style(&self) -> Option<Style> {
        self.inner.view_style()
    }

    fn view_class(&self) -> Option<StyleClassRef> {
        self.inner.view_class()
    }

    fn debug_name(&self) -> Cow<'static, str> {
        self.inner.debug_name()
    }

    fn update(&mut self, cx: &mut UpdateCx, state: Box<dyn Any>) {
        self.inner.update(cx, state);
    }

    fn style_pass(&mut self, cx: &mut StyleCx<'_>) {
        self.inner.style_pass(cx);
    }

    fn layout(&mut self, cx: &mut LayoutCx) -> NodeId {
        self.inner.layout(cx)
    }

    fn compute_layout(&mut self, cx: &mut ComputeLayoutCx) -> Option<Rect> {
        record_bounds(self.name, self.inner.id(), cx);
        self.inner.compute_layout(cx)
    }

    fn event_before_children(&mut self, cx: &mut EventCx, event: &Event) -> EventPropagation {
        if self.name == "chat" {
            observe_input(self.inner.id(), event);
        }
        self.inner.event_before_children(cx, event)
    }

    fn event_after_children(&mut self, cx: &mut EventCx, event: &Event) -> EventPropagation {
        self.inner.event_after_children(cx, event)
    }

    fn paint(&mut self, cx: &mut PaintCx) {
        self.inner.paint(cx);
    }

    fn scroll_to(&mut self, cx: &mut AppState, target: ViewId, rect: Option<Rect>) -> bool {
        self.inner.scroll_to(cx, target, rect)
    }
}

fn record_bounds(name: &'static str, id: ViewId, cx: &ComputeLayoutCx) {
    let Some(layout) = id.get_layout() else {
        return;
    };
    let content = id.get_content_rect();
    let origin = cx.window_origin();
    let width = f64::from(layout.size.width);
    let height = f64::from(layout.size.height);
    record(
        "view-bounds",
        object([
            ("name", name.into()),
            ("x0", content.x0.into()),
            ("y0", content.y0.into()),
            ("x1", content.x1.into()),
            ("y1", content.y1.into()),
            ("layout_x0", origin.x.into()),
            ("layout_y0", origin.y.into()),
            ("layout_x1", (origin.x + width).into()),
            ("layout_y1", (origin.y + height).into()),
            ("geometry_source", "compute-layout-window-origin".into()),
        ]),
    );
}

fn observe_input(id: ViewId, event: &Event) {
    if std::env::var("KCU_PRIVATE_FOCUS_PROBE").as_deref() != Ok("1") {
        return;
    }
    match event {
        Event::PointerMove(pointer) => observe_pointer(id, pointer),
        Event::KeyDown(key) => record_key("sdk-key-down", key),
        Event::KeyUp(key) => record_key("sdk-key-up", key),
        Event::ImeCommit(text) => record(
            "sdk-ime-commit",
            object([
                ("text_kind", text_kind(Some(text)).into()),
                ("text_len", text.len().into()),
            ]),
        ),
        _ => {}
    }
}

fn observe_pointer(id: ViewId, pointer: &floem::pointer::PointerMoveEvent) {
    record(
        "sdk-pointer-move",
        object([("x", pointer.pos.x.into()), ("y", pointer.pos.y.into())]),
    );
    // 実PointerMoveの配送後に、同じ公開Viewの実runtime描画だけを要求する。
    id.request_paint();
}

fn text_kind(text: Option<&str>) -> &'static str {
    match text {
        None => "none",
        Some("") => "empty",
        Some("\u{16}") => "control-v",
        Some(value) if value.eq_ignore_ascii_case("v") => "v",
        Some(_) => "other",
    }
}

fn logical_kind(key: &Key) -> &'static str {
    match key {
        Key::Character(value) if value.eq_ignore_ascii_case("v") => "v",
        Key::Named(NamedKey::Control) => "control",
        _ => "other",
    }
}

fn record_key(kind: &str, key: &floem::keyboard::KeyEvent) {
    let base = key.key.key_without_modifiers();
    record(
        kind,
        object([
            ("logical_kind", logical_kind(&key.key.logical_key).into()),
            ("base_kind", logical_kind(&base).into()),
            ("text_kind", text_kind(key.key.text.as_deref()).into()),
            ("text_len", text_len(key.key.text.as_deref())),
            (
                "all_modifiers_text_kind",
                text_kind(key.key.text_with_all_modifiers()).into(),
            ),
            (
                "all_modifiers_text_len",
                text_len(key.key.text_with_all_modifiers()),
            ),
            ("control", key.modifiers.control().into()),
            ("meta", key.modifiers.meta().into()),
            ("alt", key.modifiers.alt().into()),
            ("altgr", key.modifiers.altgr().into()),
            ("shift", key.modifiers.shift().into()),
        ]),
    );
}

fn text_len(text: Option<&str>) -> Value {
    text.map_or(Value::Null, |text| text.len().into())
}
