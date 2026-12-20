use super::super::super::ChatUiRuntimeViewport;

const STORYBOOK_VIEWPORT: ChatUiRuntimeViewport = ChatUiRuntimeViewport::new(1280, 900, 1.0);

#[path = "measured_messages/fixtures.rs"]
mod fixtures;
#[path = "measured_messages/history_geometry.rs"]
mod history_geometry;
#[path = "measured_messages/history_scroll.rs"]
mod history_scroll;
#[path = "measured_messages/history_visibility.rs"]
mod history_visibility;
#[path = "measured_messages/history_wrapping.rs"]
mod history_wrapping;
#[path = "measured_messages/ink.rs"]
mod ink;
#[path = "measured_messages/message_geometry.rs"]
mod message_geometry;
#[path = "measured_messages/pixel.rs"]
mod pixel;
#[path = "measured_messages/scroll.rs"]
mod scroll;
#[path = "measured_messages/thread_measurement.rs"]
mod thread_measurement;
