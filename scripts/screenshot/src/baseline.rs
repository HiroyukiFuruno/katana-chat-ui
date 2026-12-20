use crate::request::Request;
use anyhow::{Context, Result};

// 「実行設定」の日本語グリフが異なるため、描画結果に依存せず実行環境から基準を一つ選ぶ。
pub fn expected(request: &Request) -> Result<&str> {
    if cfg!(all(target_os = "macos", target_arch = "aarch64"))
        && request.baseline_sha256_macos26_arm64.is_some()
    {
        let output = std::process::Command::new("/usr/bin/sw_vers")
            .arg("-productVersion")
            .output()
            .context("failed to identify macOS screenshot environment")?;
        anyhow::ensure!(output.status.success(), "macOS version unavailable");
        let version = std::str::from_utf8(&output.stdout)?.trim();
        let major = version
            .split('.')
            .next()
            .context("empty macOS version")?
            .parse()?;
        return Ok(mac_arm_hash(request, major));
    }
    Ok(&request.baseline_sha256)
}

fn mac_arm_hash(request: &Request, major: u32) -> &str {
    match (major, &request.baseline_sha256_macos26_arm64) {
        (26, Some(hash)) => hash,
        _ => &request.baseline_sha256,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn environment_selects_exactly_one_validated_hash() -> Result<()> {
        let mut request: Request =
            serde_json::from_str(include_str!("../examples/empty-chat.json"))?;
        request.validate()?;
        let mac26 = mac_arm_hash(&request, 26);
        assert_eq!(
            Some(mac26),
            request.baseline_sha256_macos26_arm64.as_deref()
        );
        assert_ne!(mac26, mac_arm_hash(&request, 27));
        assert_eq!(mac_arm_hash(&request, 27), request.baseline_sha256);
        request.baseline_sha256_macos26_arm64 = Some("invalid".into());
        assert!(request.validate().is_err());
        request.baseline_sha256_macos26_arm64 = None;
        assert_eq!(mac_arm_hash(&request, 26), request.baseline_sha256);
        Ok(())
    }
}
