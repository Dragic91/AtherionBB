//! Runtime locations (LAUNCHER.md §6.2): settings/session/trust in `%APPDATA%\Bronzebeard\Launcher\`,
//! logs and WebView data in `%LOCALAPPDATA%\Bronzebeard\Launcher\`.

use std::path::{Path, PathBuf};

use serde::Deserialize;

use crate::settings::Defaults;

#[derive(Debug, Clone)]
pub struct Paths {
    pub config_dir: PathBuf,
    pub local_dir: PathBuf,
}

fn env_dir(var: &str) -> Option<PathBuf> {
    std::env::var_os(var)
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
}

impl Paths {
    pub fn detect() -> Paths {
        let home = env_dir("USERPROFILE")
            .or_else(|| env_dir("HOME"))
            .unwrap_or_else(|| PathBuf::from("."));
        let roaming = env_dir("APPDATA").unwrap_or_else(|| home.join(".config"));
        let local = env_dir("LOCALAPPDATA").unwrap_or_else(|| home.join(".local").join("share"));
        Paths {
            config_dir: roaming.join("Bronzebeard").join("Launcher"),
            local_dir: local.join("Bronzebeard").join("Launcher"),
        }
    }
    pub fn settings_file(&self) -> PathBuf {
        self.config_dir.join("settings.json")
    }
    pub fn trust_file(&self) -> PathBuf {
        self.config_dir.join("trust.json")
    }
    pub fn logs_dir(&self) -> PathBuf {
        self.local_dir.join("logs")
    }
    pub fn webview_dir(&self) -> PathBuf {
        self.local_dir.join("WebView2")
    }
}

/// Installer-provided `feed.json` next to the executable: feed URL + pinned CA, no secret.
#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
struct FeedJson {
    feed_url: Option<String>,
    feed_ca_pin: Option<String>,
}

pub fn defaults(exe_dir: Option<&Path>) -> Defaults {
    let drive = std::env::var("SystemDrive")
        .ok()
        .filter(|d| d.len() == 2)
        .unwrap_or_else(|| "C:".into());
    let mut d = Defaults {
        library_root: format!("{drive}\\Games\\Bronzebeard"),
        feed_url: String::new(),
        feed_ca_pin: None,
    };
    if let Some(dir) = exe_dir
        && let Ok(b) = std::fs::read(dir.join("feed.json"))
        && let Ok(f) = serde_json::from_slice::<FeedJson>(&b)
    {
        // feed.json goes through the same sanitiser as settings.json
        let raw = serde_json::json!({ "feedUrl": f.feed_url.unwrap_or_default(), "feedCaPin": f.feed_ca_pin });
        let (s, issues) = crate::settings::sanitize(&raw, &d);
        if issues.is_empty() {
            d.feed_url = s.feed_url;
            d.feed_ca_pin = s.feed_ca_pin;
        } else {
            tracing::warn!(?issues, "feed.json ignored");
        }
    }
    d
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn feed_json_is_sanitised() {
        let t = tempfile::tempdir().unwrap();
        std::fs::write(
            t.path().join("feed.json"),
            br#"{"feedUrl":"https://bb.tailnet.ts.net/","feedCaPin":null}"#,
        )
        .unwrap();
        let d = defaults(Some(t.path()));
        assert_eq!(d.feed_url, "https://bb.tailnet.ts.net/");
        std::fs::write(
            t.path().join("feed.json"),
            br#"{"feedUrl":"http://insecure/"}"#,
        )
        .unwrap();
        assert_eq!(defaults(Some(t.path())).feed_url, "");
        assert!(
            defaults(None)
                .library_root
                .ends_with("\\Games\\Bronzebeard")
        );
    }
}
