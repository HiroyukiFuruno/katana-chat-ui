type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;
use super::*;

#[test]
fn invalid_json_keys_show_the_section_name_without_leaking_input() {
    let values = std::collections::BTreeMap::from([((1, 2), "confidential")]);
    for label in ["入力", "端末情報", "内容"] {
        let result = serde_json::to_string_pretty(&values);
        assert!(result.is_err());
        assert_eq!(
            permission_json(label, result),
            format!("提供された{label}:\n{label}を表示できません")
        );
    }
}

#[test]
fn poisoned_permission_state_reports_errors_and_cancel_remains_safe() -> TestResult {
    let pending = PermissionFixture::poisoned();
    let (sender, _receiver) = oneshot::channel();
    assert!(insert_permission(&pending, 1, sender).is_err());
    assert_eq!(
        resolve_permission(&pending, 1, AcpPermissionDecision::Cancelled),
        Err("permission state poisoned".into())
    );
    assert_eq!(
        reset_permission_cancellation(&pending),
        Err("permission state poisoned".into())
    );
    cancel_permissions(&pending);
    Ok(())
}

pub(crate) struct PermissionFixture;

impl PermissionFixture {
    pub(crate) fn poisoned() -> PendingPermissions {
        let pending = PendingPermissions::default();
        let poisoned = pending.clone();
        assert!(
            std::thread::spawn(move || {
                if let Ok(_guard) = poisoned.state.lock() {
                    /* WHY: Mutexのpoison後の契約を検証するため、保持中のunwindを注入する。 */
                    std::panic::resume_unwind(Box::new("unit poison fixture"));
                }
            })
            .join()
            .is_err()
        );
        pending
    }
}

#[test]
fn resolving_missing_and_disconnected_permission_preserves_failure_reason() -> TestResult {
    let pending = PendingPermissions::default();
    assert_eq!(
        resolve_permission(&pending, 1, AcpPermissionDecision::Cancelled),
        Err("permission request is no longer pending".into())
    );
    let (sender, receiver) = oneshot::channel();
    drop(receiver);
    assert!(insert_permission(&pending, 2, sender).is_ok());
    assert_eq!(
        resolve_permission(&pending, 2, AcpPermissionDecision::Cancelled),
        Err("permission response receiver closed".into())
    );
    Ok(())
}

#[test]
fn permission_details_preserve_subagent_session_reference() -> TestResult {
    let content: ToolCallContent =
        serde_json::from_str(r#"{"type":"session","sessionId":"child-42"}"#)?;
    let detail = permission_content_detail(&content);
    let payload = detail
        .strip_prefix("提供された内容:\n")
        .ok_or("session detail missing")?;
    let decoded: ToolCallContent = serde_json::from_str(payload)?;
    assert_eq!(decoded, content);
    Ok(())
}

#[test]
fn permission_content_details_distinguish_media_new_files_and_terminal() -> TestResult {
    for (value, expected) in CONTENT_EXAMPLES {
        let content: ToolCallContent = serde_json::from_str(value)?;
        assert!(permission_content_detail(&content).contains(expected));
    }
    let fields: ToolCallUpdateFields = serde_json::from_str(
        r#"{"name":"read-file","locations":[{"path":"/unit/new.rs"}],"content":[{"type":"content","content":{"type":"text","text":"provided operation"}}]}"#,
    )?;
    let details = permission_details(&fields);
    assert!(details.iter().any(|detail| detail == "ツール名: read-file"));
    assert!(
        details
            .iter()
            .any(|detail| detail.contains("provided operation"))
    );
    assert!(
        details
            .iter()
            .any(|detail| detail == "対象位置: /unit/new.rs")
    );
    Ok(())
}

const CONTENT_EXAMPLES: [(&str, &str); 4] = [
    (
        r#"{"type":"content","content":{"type":"text","text":"read this"}}"#,
        "read this",
    ),
    (
        r#"{"type":"content","content":{"type":"image","data":"aGVsbG8=","mimeType":"image/png"}}"#,
        "image/png",
    ),
    (
        r#"{"type":"diff","path":"/unit/new.rs","newText":"new content"}"#,
        "(新規ファイル)",
    ),
    (
        r#"{"type":"terminal","terminalId":"unit-terminal"}"#,
        "unit-terminal",
    ),
];
