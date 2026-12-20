use super::cases::TestResult;
use katana_chat_ui::{ChatUiMessageSurface, InlineSegment};
use katana_ui_core::raster_host::{UiTreeHostActionHit, UiTreeNodeHit};
use katana_ui_core::render_model::{UiNode, UiProps};
use serde::Serialize;
use std::mem::size_of;

#[derive(Default, Serialize)]
pub(super) struct Observation {
    pub(super) rows: usize,
    #[serde(rename = "retained_labels")]
    pub(super) labels: usize,
    pub(super) nodes: usize,
    #[serde(rename = "row_min")]
    minimum: Option<u16>,
    #[serde(rename = "row_max")]
    maximum: u16,
    #[serde(rename = "row_sum")]
    sum: u64,
}

impl Observation {
    pub(super) fn row(&mut self, height: u16) {
        self.rows += 1;
        self.minimum = Some(self.minimum.map_or(height, |previous| previous.min(height)));
        self.maximum = self.maximum.max(height);
        self.sum += u64::from(height);
    }
}

#[derive(Serialize)]
pub(super) struct Memory {
    rss_kib: u64,
    hwm_kib: u64,
}

pub(super) fn memory() -> TestResult<Memory> {
    let status = std::fs::read_to_string("/proc/self/status")?;
    Ok(Memory {
        rss_kib: field(&status, "VmRSS:")?,
        hwm_kib: field(&status, "VmHWM:")?,
    })
}

fn field(status: &str, key: &str) -> TestResult<u64> {
    let line = status
        .lines()
        .find_map(|line| line.strip_prefix(key))
        .ok_or("missing proc memory field")?;
    let mut parts = line.split_whitespace();
    let value = parts.next().ok_or("missing memory value")?.parse()?;
    assert_eq!(parts.next(), Some("kB"));
    Ok(value)
}

#[derive(Serialize)]
struct Timing {
    source_ms: u128,
    render_ms: u128,
    total_ms: u128,
}

#[derive(Serialize)]
struct TypeSizes {
    #[serde(rename = "UiNode")]
    node: usize,
    #[serde(rename = "UiProps")]
    props: usize,
    #[serde(rename = "ChatUiMessageSurface")]
    message: usize,
    #[serde(rename = "InlineSegment")]
    inline: usize,
    #[serde(rename = "UiTreeNodeHit")]
    node_hit: usize,
    #[serde(rename = "UiTreeHostActionHit")]
    action_hit: usize,
}

impl TypeSizes {
    fn current() -> Self {
        Self {
            node: size_of::<UiNode>(),
            props: size_of::<UiProps>(),
            message: size_of::<ChatUiMessageSurface>(),
            inline: size_of::<InlineSegment>(),
            node_hit: size_of::<UiTreeNodeHit>(),
            action_hit: size_of::<UiTreeHostActionHit>(),
        }
    }
}

#[derive(Serialize)]
struct Record<'a> {
    #[serde(flatten)]
    data: &'a Observation,
    raw_label_bytes: usize,
    raw_label_lines: usize,
    input_document_y: i64,
    #[serde(flatten)]
    timing: Timing,
    before_rss_kib: u64,
    before_hwm_kib: u64,
    after_rss_kib: u64,
    after_hwm_kib: u64,
    sizeof: TypeSizes,
}

pub(super) fn emit(
    data: &Observation,
    document_y: i64,
    timing: [u128; 3],
    before: Memory,
    after: Memory,
) -> TestResult {
    let record = Record {
        data,
        raw_label_bytes: 3000,
        raw_label_lines: 3000,
        input_document_y: document_y,
        timing: Timing {
            source_ms: timing[0],
            render_ms: timing[1],
            total_ms: timing[2],
        },
        before_rss_kib: before.rss_kib,
        before_hwm_kib: before.hwm_kib,
        after_rss_kib: after.rss_kib,
        after_hwm_kib: after.hwm_kib,
        sizeof: TypeSizes::current(),
    };
    println!("KCU_DOCUMENT_EXTENT {}", serde_json::to_string(&record)?);
    Ok(())
}
