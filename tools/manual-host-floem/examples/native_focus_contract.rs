//! 実SDKのフォーカス配送と入力保持を、providerへ接続せず公開mount APIで検証する。
//! 自動検証では専用displayを使い、既存の利用者の入力やウィンドウに干渉させない。

#[path = "native_focus_contract/diagnostics.rs"]
mod diagnostics;

#[path = "native_focus_contract/input_observer.rs"]
mod input_observer;

use diagnostics::{fatal, object, record};

use floem::{
    Application, IntoView, View, ViewId,
    event::EventListener,
    reactive::RwSignal,
    views::{Decorators, button, container, h_stack, label, v_stack},
    window::WindowConfig,
};
use katana_chat_ui::{ChatSession, ChatUiSurface};
use katana_chat_ui_floem::{FloemChatView, FloemKucCallbacks};

fn bounds(name: &'static str, id: ViewId) {
    let rect = id.get_content_rect();
    let layout = id.layout_rect();
    record(
        "view-bounds",
        object([
            ("name", name.into()),
            ("x0", rect.x0.into()),
            ("y0", rect.y0.into()),
            ("x1", rect.x1.into()),
            ("y1", rect.y1.into()),
            ("layout_x0", layout.x0.into()),
            ("layout_y0", layout.y0.into()),
            ("layout_x1", layout.x1.into()),
            ("layout_y1", layout.y1.into()),
            (
                "coordinate_space",
                "Floem local content and window layout logical units; physical scale unknown"
                    .into(),
            ),
        ]),
    );
}

fn measure_composer(model: &ChatUiSurface) {
    let mut measurement = match katana_chat_ui::kuc::ChatUiRuntime::light(model) {
        Ok(runtime) => runtime,
        Err(error) => fatal(error),
    };
    let viewport = katana_chat_ui::kuc::ChatUiRuntimeViewport::new(1280, 836, 1.0);
    let frame = match measurement.render(model, viewport) {
        Ok(frame) => frame,
        Err(error) => fatal(error),
    };
    let bounds = frame.composer.bounds;
    record(
        "expected-composer",
        object([
            ("x", bounds.x.into()),
            ("y", bounds.y.into()),
            ("width", bounds.width.into()),
            ("height", bounds.height.into()),
            (
                "source",
                "separate public runtime; not mounted private runtime observation".into(),
            ),
            ("chat_top", 64.into()),
        ]),
    );
}

fn observe_chat(chat: impl IntoView, id: ViewId) -> impl IntoView {
    chat.on_event_cont(EventListener::FocusLost, move |_| {
        record("chat-focus-lost", true);
        // 観測用再描画だけを要求し、IME解除やKUCへのイベント転送は製品へ委ねる。
        id.request_paint();
    })
    .on_event_cont(EventListener::FocusGained, move |_| {
        record("chat-focus-gained", true);
    })
    .on_event_cont(EventListener::WindowLostFocus, move |_| {
        record("chat-window-lost-focus", true);
        id.request_paint();
    })
    .on_resize(move |_| bounds("chat", id))
}

fn mounted_chat(model: ChatUiSurface) -> (impl IntoView, ViewId) {
    let surface = RwSignal::new(model);
    let draft = RwSignal::new(String::new());
    let chat = match FloemChatView::mount(
        surface,
        draft,
        1.0,
        FloemKucCallbacks {
            on_action: |action| record("typed-action", format!("{action:?}")),
            on_draft: |text| record("draft", text),
        },
    ) {
        Ok(chat) => chat,
        Err(error) => fatal(error),
    };
    let id = chat.id();
    (observe_chat(input_observer::observe(chat), id), id)
}

fn sibling_control() -> impl IntoView {
    let sibling = button(label(|| "Move focus here"));
    let id = sibling.id();
    sibling
        .action(move || id.request_focus())
        .on_event_cont(EventListener::FocusGained, |_| {
            record("sibling-focus-gained", true);
        })
        .on_resize(move |_| bounds("sibling", id))
        .style(|style| style.width(240.0).height(44.0))
}

fn quit_control() -> impl IntoView {
    button(label(|| "Finish probe"))
        .action(|| {
            record("quit-requested", true);
            floem::quit_app();
        })
        .style(|style| style.width(180.0).height(44.0))
}

fn view() -> impl IntoView {
    let mut session = ChatSession::new();
    session.set_provider_configured("KatanAgent");
    let model = ChatUiSurface::from_render_model(&session.render_model());
    measure_composer(&model);
    let (chat, id) = mounted_chat(model);
    let top =
        h_stack((sibling_control(), quit_control())).style(|style| style.height(64.0).gap(16.0));
    let root = v_stack((
        top,
        container(chat).style(|style| style.width(1280.0).height(836.0)),
    ))
    .style(|style| style.width(1280.0).height(900.0));
    root.on_event_cont(EventListener::WindowLostFocus, move |_| {
        record("window-lost-focus", true);
        id.request_paint();
    })
}

fn main() {
    record(
        "startup",
        object([
            ("mount_scale_argument", 1.0.into()),
            ("native_scale", "unknown".into()),
        ]),
    );
    Application::new()
        .window(
            |_| view().into_any(),
            Some(
                WindowConfig::default()
                    .title("KCU isolated focus probe attempt2")
                    .size((1280.0, 900.0)),
            ),
        )
        .window(
            |_| button(label(|| "Private blur target")).into_any(),
            Some(
                WindowConfig::default()
                    .title("KCU isolated blur target attempt2")
                    .size((320.0, 160.0)),
            ),
        )
        .run();
    record("app-run-returned", true);
}
