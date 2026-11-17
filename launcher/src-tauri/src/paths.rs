//! Runtime locations (LAUNCHER.md §6.2): settings/session/trust in `%APPDATA%\Bronzebeard\Launcher\`,
//! logs and WebView data in `%LOCALAPPDATA%\Bronzebeard\Launcher\`.
//!
//! Portable / scratch mode (P16.6, E2E-1 "fresh PC" without a second Windows account): a `portable.json` next to
//! the executable (`{"dataDir": "<absolute, or relative to the exe>"}`, default `data`) or the environment
//! variable `BB_LAUNCHER_HOME` puts both folders under `<home>\Roaming\…` and `<home>\Local\…`. A portable
//! instance uses its own single-instance lock (a file lock in its data dir), so it can run next to an
//! installed launcher; the marker survives launcher self-updates (the installer only replaces its own files).

use std::path::{Path, PathBuf};

use serde::Deserialize;

use crate::settings::Defaults;

#[derive(Debug, Clone)]
pub struct Paths {
    pub config_dir: PathBuf,
    pub local_dir: PathBuf,
    /// Portable mode: the data home that replaced %APPDATA% / %LOCALAPPDATA%.
    pub portable_home: Option<PathBuf>,
}

fn env_dir(var: &str) -> Option<PathBuf> {
    std::env::var_os(var)
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
}

#[derive(Debug, Default, Deserialize)]
#[serde(rename_all = "camelCase")]
struct PortableJson {
    data_dir: Option<String>,
}

/// `<exe dir>\portable.json` → the portable data home (`dataDir`, default `<exe dir>\data`).
pub fn portable_marker(exe_dir: Option<&Path>) -> Option<PathBuf> {
    let dir = exe_dir?;
    let b = std::fs::read(dir.join("portable.json")).ok()?;
    let p: PortableJson = serde_json::from_slice(&b).unwrap_or_default();
    let d = PathBuf::from(p.data_dir.unwrap_or_else(|| "data".into()));
    Some(if d.is_absolute() { d } else { dir.join(d) })
}

/// Test hook of a portable install only: `portable.json` `"remoteDebuggingPort": <1024-65535>` opens WebView2's
/// DevTools port on 127.0.0.1 so the E2E/self-update runs can drive and screenshot the app, also after the updater
/// relaunched it (the relaunch does not inherit environment variables). Never read for a normal install.
pub fn portable_debug_port(exe_dir: Option<&Path>) -> Option<u16> {
    let b = std::fs::read(exe_dir?.join("portable.json")).ok()?;
    let v: serde_json::Value = serde_json::from_slice(&b).ok()?;
    let p = v.get("remoteDebuggingPort")?.as_u64()?;
    (1024..=65535).contains(&p).then_some(p as u16)
}

/// The portable data home: `BB_LAUNCHER_HOME`, else the `portable.json` marker.
pub fn portable_home(exe_dir: Option<&Path>) -> Option<PathBuf> {
    env_dir("BB_LAUNCHER_HOME").or_else(|| portable_marker(exe_dir))
}

impl Paths {
    /// Portable layout under one data home.
    pub fn under(home: &Path) -> Paths {
        Paths {
            config_dir: home.join("Roaming").join("Bronzebeard").join("Launcher"),
            local_dir: home.join("Local").join("Bronzebeard").join("Launcher"),
            portable_home: Some(home.to_path_buf()),
        }
    }
    pub fn detect() -> Paths {
        let exe_dir = std::env::current_exe()
            .ok()
            .and_then(|p| p.parent().map(Path::to_path_buf));
        if let Some(h) = portable_home(exe_dir.as_deref()) {
            return Paths::under(&h);
        }
        let home = env_dir("USERPROFILE")
            .or_else(|| env_dir("HOME"))
            .unwrap_or_else(|| PathBuf::from("."));
        // Linux: the XDG folders (~/.config and ~/.local/share by default)
        let roaming = env_dir("APPDATA")
            .or_else(|| env_dir("XDG_CONFIG_HOME"))
            .unwrap_or_else(|| home.join(".config"));
        let local = env_dir("LOCALAPPDATA")
            .or_else(|| env_dir("XDG_DATA_HOME"))
            .unwrap_or_else(|| home.join(".local").join("share"));
        Paths {
            config_dir: roaming.join("Bronzebeard").join("Launcher"),
            local_dir: local.join("Bronzebeard").join("Launcher"),
            portable_home: None,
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
    /// Linux: the launcher-managed Wine prefix (Settings → Game → Linux, `winePrefix` = "").
    pub fn wine_prefix_dir(&self) -> PathBuf {
        self.local_dir.join("wine-prefix")
    }
}

/// Installer-provided `feed.json` next to the executable: feed URL + pinned CA, no secret.
#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
struct FeedJson {
    feed_url: Option<String>,
    feed_ca_pin: Option<String>,
}

/// Default library folder: `<SystemDrive>\Games\Atherion` on Windows, `~/Games/Atherion` elsewhere.
#[cfg(windows)]
fn default_library_root() -> String {
    let drive = std::env::var("SystemDrive")
        .ok()
        .filter(|d| d.len() == 2)
        .unwrap_or_else(|| "C:".into());
    format!("{drive}\\Games\\Atherion")
}
#[cfg(not(windows))]
fn default_library_root() -> String {
    let home = env_dir("HOME").unwrap_or_else(|| PathBuf::from("/tmp"));
    home.join("Games").join("Atherion").display().to_string()
}

pub fn defaults(exe_dir: Option<&Path>) -> Defaults {
    let mut d = Defaults {
        library_root: default_library_root(),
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
    fn portable_marker_moves_both_folders() {
        let t = tempfile::tempdir().unwrap();
        assert!(portable_marker(Some(t.path())).is_none());
        std::fs::write(t.path().join("portable.json"), b"{}").unwrap();
        let h = portable_marker(Some(t.path())).unwrap();
        assert_eq!(h, t.path().join("data"));
        let p = Paths::under(&h);
        assert!(p.config_dir.starts_with(&h) && p.local_dir.starts_with(&h));
        assert_ne!(p.config_dir, p.local_dir);
        #[cfg(windows)]
        let (json, abs) = (
            br#"{"dataDir":"D:\\scratch\\bb"}"#.as_slice(),
            r"D:\scratch\bb",
        );
        #[cfg(not(windows))]
        let (json, abs) = (br#"{"dataDir":"/scratch/bb"}"#.as_slice(), "/scratch/bb");
        std::fs::write(t.path().join("portable.json"), json).unwrap();
        assert_eq!(portable_marker(Some(t.path())).unwrap(), PathBuf::from(abs));
    }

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
        #[cfg(windows)]
        assert!(defaults(None).library_root.ends_with("\\Games\\Atherion"));
        #[cfg(not(windows))]
        assert!(defaults(None).library_root.ends_with("/Games/Atherion"));
    }
}

/// Community links from the installer's `feed.json` (`discordInvite`), D-028a: a Discord invite
/// link / community card is allowed as a config value and hidden when empty. No Rich Presence.
/// Only `https://discord.gg/<code>` or `https://discord.com/invite/<code>` are accepted.
pub fn community_links(exe_dir: Option<&Path>) -> serde_json::Value {
    let invite = exe_dir
        .and_then(|d| std::fs::read(d.join("feed.json")).ok())
        .and_then(|b| serde_json::from_slice::<serde_json::Value>(&b).ok())
        .and_then(|v| {
            v.get("discordInvite")
                .and_then(|x| x.as_str())
                .map(str::to_string)
        })
        .filter(|u| valid_discord_invite(u));
    serde_json::json!({ "discordInvite": invite })
}

pub fn valid_discord_invite(u: &str) -> bool {
    let code = u
        .strip_prefix("https://discord.gg/")
        .or_else(|| u.strip_prefix("https://discord.com/invite/"));
    code.is_some_and(|c| {
        (2..=32).contains(&c.len()) && c.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
    })
}

#[cfg(test)]
mod link_tests {
    #[test]
    fn discord_invite_rule() {
        assert!(super::valid_discord_invite("https://discord.gg/abcDEF12"));
        assert!(super::valid_discord_invite(
            "https://discord.com/invite/bronze-beard"
        ));
        assert!(!super::valid_discord_invite("http://discord.gg/x1"));
        assert!(!super::valid_discord_invite(
            "https://evil.com/discord.gg/x"
        ));
        assert!(!super::valid_discord_invite("https://discord.gg/"));
        let t = tempfile::tempdir().unwrap();
        assert_eq!(
            super::community_links(Some(t.path()))["discordInvite"],
            serde_json::Value::Null
        );
        std::fs::write(
            t.path().join("feed.json"),
            br#"{"discordInvite":"https://discord.gg/abc123"}"#,
        )
        .unwrap();
        assert_eq!(
            super::community_links(Some(t.path()))["discordInvite"],
            "https://discord.gg/abc123"
        );
    }
}
