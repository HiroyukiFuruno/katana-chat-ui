use super::{AcpStdioTransport, AcpStdioTransportConfig, AcpTransportEvent};
use std::{
    path::{Path, PathBuf},
    time::{Duration, SystemTime, UNIX_EPOCH},
};
pub(super) type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;
const EVENT_TIMEOUT_SECS: u64 = 5;

pub(super) fn fixture(mode: &str) -> TestResult<(AcpStdioTransportConfig, PathBuf)> {
    let stamp = SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos();
    let work = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("target/unit-stdio")
        .join(format!("{}-{stamp}-{mode}", std::process::id()));
    std::fs::create_dir_all(&work)?;
    let trace = work.join("trace.jsonl");
    let trace_arg = trace.to_str().ok_or("non-UTF8 trace path")?;
    let config = AcpStdioTransportConfig::new("/usr/bin/python3", &work)
        /* WHY: 標準ライブラリだけを使う相手側にホストの起動処理を読み込ませない。 */
        .args([
            "-I",
            "-S",
            "-c",
            include_str!("../stdio_fixture.py"),
            trace_arg,
            mode,
        ])
        .envs([("KCU_UNIT_FIXTURE_MARKER", "unit-only")]);
    Ok((config, trace))
}

pub(super) async fn next(transport: &mut AcpStdioTransport) -> TestResult<AcpTransportEvent> {
    tokio::time::timeout(Duration::from_secs(EVENT_TIMEOUT_SECS), transport.recv())
        .await?
        .ok_or_else(|| "unit event stream closed early".into())
}

#[test]
fn transcript_rejects_a_truncated_second_record() -> TestResult {
    let (_, trace) = fixture("truncated")?;
    std::fs::write(&trace, "{\"fixture\":\"started\"}\n{\"event\":")?;
    let result = transcript(&trace);
    std::fs::remove_file(&trace)?;
    std::fs::remove_dir(trace.parent().ok_or("missing trace directory")?)?;
    let error = result.err().ok_or("accepted an incomplete transcript")?;
    assert!(
        error
            .downcast_ref::<serde_json::Error>()
            .is_some_and(|e| e.is_eof())
    );
    Ok(())
}

pub(super) fn transcript(trace: &Path) -> TestResult<Vec<serde_json::Value>> {
    let rows: Vec<serde_json::Value> = std::fs::read_to_string(trace)?
        .lines()
        .map(serde_json::from_str)
        .collect::<Result<_, _>>()?;
    let first = rows.first().ok_or("missing process start trace")?;
    assert_eq!(first["fixture"], "started");
    assert_eq!(first["marker"], "unit-only");
    Ok(rows)
}

pub(super) fn run(future: impl std::future::Future<Output = TestResult>) -> TestResult {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?
        .block_on(future)
}
