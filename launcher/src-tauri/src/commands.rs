//! Tauri commands (LAUNCHER.md §3.11). Every command is in the capability allow-list and checks
//! its inputs in Rust. Errors are typed `{code, message}`.

use std::sync::Mutex;

use serde::Serialize;
use serde_json::{Value, json};
use tauri::{AppHandle, State};
use tauri_plugin_opener::OpenerExt;

use crate::paths::Paths;
use crate::settings::{self, Defaults, LoadReport, Settings};

pub struct AppState {
    pub paths: Paths,
    pub defaults: Defaults,
    pub settings: Mutex<Settings>,
    pub load_report: LoadReport,
}

#[derive(Debug, Serialize)]
pub struct CmdError {
    pub code: &'static str,
    pub message: String,
}

impl CmdError {
    pub(crate) fn new(code: &'static str, message: impl Into<String>) -> Self {
        Self {
            code,
            message: message.into(),
        }
    }
}

/// External links: https URLs from this fixed table only (§6.3).
pub const EXTERNAL: [(&str, &str); 2] = [
    ("tailscale-download", "https://tailscale.com/download"),
    (
        "webview2-runtime",
        "https://developer.microsoft.com/microsoft-edge/webview2/",
    ),
];

#[tauri::command]
pub fn bootstrap(app: AppHandle, state: State<'_, AppState>) -> Value {
    let s = state.settings.lock().expect("settings lock").clone();
    json!({
        "version": app.package_info().version.to_string(),
        "identifier": app.config().identifier,
        "feedConfigured": !s.feed_url.is_empty(),
        "settings": settings::to_value(&s),
        "settingsIssues": state.load_report.issues,
        "corruptBackup": state.load_report.corrupt_backup.as_ref().map(|p| p.display().to_string()),
        "configDir": state.paths.config_dir.display().to_string(),
        "logDir": state.paths.logs_dir().display().to_string(),
        // "windows" / "linux" / "macos": the UI shows the Wine settings only on Linux
        "platform": std::env::consts::OS,
        "links": crate::paths::community_links(std::env::current_exe().ok().as_deref().and_then(std::path::Path::parent)),
    })
}

#[tauri::command]
pub fn settings_get(state: State<'_, AppState>) -> Value {
    settings::to_value(&state.settings.lock().expect("settings lock"))
}

/// Accepts a full or partial settings object; stores and returns the sanitised result.
#[tauri::command]
pub fn settings_save(
    state: State<'_, AppState>,
    settings: Value,
    reason: Option<String>,
) -> Result<Value, CmdError> {
    // who asked (UI control / flow), for the log only: [a-z-]{1,32}, anything else = "ui"
    let reason = reason
        .filter(|r| {
            (1..=32).contains(&r.len()) && r.bytes().all(|b| b.is_ascii_lowercase() || b == b'-')
        })
        .unwrap_or_else(|| "ui".into());
    if !settings.is_object() {
        return Err(CmdError::new("invalid_input", "settings must be an object"));
    }
    let mut cur = state.settings.lock().expect("settings lock");
    let merged = settings::merged(&cur, &settings);
    let (stored, issues) = settings::save(&state.paths.settings_file(), &merged, &state.defaults)
        .map_err(|e| CmdError::new("io", e.to_string()))?;
    if !issues.is_empty() {
        tracing::warn!(
            ?issues,
            "settings_save: invalid values replaced by defaults"
        );
    }
    // name what changed (P16.6: an unexplained channel switch left only "settings saved" in the log)
    let (before, after) = (settings::to_value(&cur), settings::to_value(&stored));
    let changed: Vec<String> = after
        .as_object()
        .map(|o| {
            o.iter()
                .filter(|(k, v)| before.get(k.as_str()) != Some(*v))
                .map(|(k, _)| k.clone())
                .collect()
        })
        .unwrap_or_default();
    if cur.channel != stored.channel {
        tracing::info!(from = %cur.channel, to = %stored.channel, ?changed, %reason, "settings saved: release channel changed");
    } else {
        tracing::info!(?changed, %reason, "settings saved");
    }
    *cur = stored.clone();
    Ok(settings::to_value(&stored))
}

/// App menu "Exit" / close prompt "Quit": exits even when the close button is set to tray or minimize.
#[tauri::command]
pub fn app_quit(app: AppHandle) {
    crate::quit(&app);
}

#[tauri::command]
pub fn open_external(app: AppHandle, key: String) -> Result<(), CmdError> {
    // the configured community invite (feed.json, validated) is the only non-table link
    let invite = (key == "discord-invite")
        .then(|| {
            crate::paths::community_links(
                std::env::current_exe()
                    .ok()
                    .as_deref()
                    .and_then(std::path::Path::parent),
            )["discordInvite"]
                .as_str()
                .map(str::to_string)
        })
        .flatten();
    let url: String = match invite {
        Some(u) => u,
        None => EXTERNAL
            .iter()
            .find(|(k, _)| *k == key)
            .map(|(_, u)| u.to_string())
            .ok_or_else(|| CmdError::new("invalid_input", "unknown link"))?,
    };
    app.opener()
        .open_url(&url, None::<&str>)
        .map_err(|e| CmdError::new("open_failed", e.to_string()))
}

#[cfg(test)]
mod tests {
    #[test]
    fn external_table_is_https_only() {
        for (_, u) in super::EXTERNAL {
            assert!(u.starts_with("https://"), "{u}");
        }
    }
}
