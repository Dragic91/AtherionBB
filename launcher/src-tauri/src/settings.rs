//! `settings.json` (LAUNCHER.md §2.8): sanitised on load and on save; unknown keys dropped;
//! invalid values → default; a corrupt file is copied to `settings.json.corrupt-<ts>` and the
//! defaults are used; atomic write (tmp + fsync + rename). Secrets are never stored here.

use std::collections::BTreeMap;
use std::io::Write;
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};
use serde_json::Value;

pub const SCHEMA_VERSION: u64 = 1;
/// `extraLaunchArgs` allow-list (§2.8; extend deliberately, never free text).
pub const LAUNCH_ARGS: [&str; 3] = ["-console", "-windowed", "-d3d9"];
pub const MIN_W: u32 = 1040;
pub const MIN_H: u32 = 680;
/// bb-api on the main PC (server/api listens on 127.0.0.1:8095; behind Caddy it is `https://<host>/api`).
pub const DEFAULT_API_URL: &str = "http://127.0.0.1:8095";

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ProfileCfg {
    pub path: String,
    pub components: Vec<String>,
    /// Per-profile game executable override (D-042): `"Ascension.exe"` / `"Atherion.exe"`. Absent or `null` = the
    /// installed release's `gameExe`, else Ascension.exe. Not serialised when absent, so settings written by this
    /// launcher stay readable by older ones unless the override is used.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub game_exe: Option<bb_manifest::GameExe>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct WindowGeom {
    /// None = centred.
    pub x: Option<i32>,
    pub y: Option<i32>,
    pub w: u32,
    pub h: u32,
    pub maximized: bool,
}

/// QoL "schedule updates": downloads only start inside [startHour, endHour) local time.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct UpdateWindow {
    pub enabled: bool,
    pub start_hour: u32,
    pub end_hour: u32,
}

impl Default for UpdateWindow {
    fn default() -> Self {
        Self {
            enabled: false,
            start_hour: 2,
            end_hour: 6,
        }
    }
}

impl UpdateWindow {
    /// Whether `hour` (0-23, local) is inside the window (wraps past midnight).
    pub fn allows(&self, hour: u32) -> bool {
        if !self.enabled || self.start_hour == self.end_hour {
            return true;
        }
        if self.start_hour < self.end_hour {
            (self.start_hour..self.end_hour).contains(&hour)
        } else {
            hour >= self.start_hour || hour < self.end_hour
        }
    }
}

impl Default for WindowGeom {
    fn default() -> Self {
        Self {
            x: None,
            y: None,
            w: 1280,
            h: 780,
            maximized: false,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Settings {
    pub schema_version: u64,
    pub language: String,
    pub language_selected: bool,
    pub start_page: String,
    pub launch_behavior: String,
    pub auto_launch_after_update: bool,
    pub remember_login: bool,
    pub last_account_name: String,
    pub ascension_hd_patches: bool,
    pub clear_cache_on_launch: bool,
    pub graphics_compatibility: bool,
    pub disable_graphics_enhancements: bool,
    pub fix_config_realmlist: bool,
    pub prefill_account_name: bool,
    /// P21: on Play, trade the signed-in launcher session for a one-time ticket and log the game in by itself.
    pub auto_login: bool,
    /// P21: after an automatic login, press Enter World once at character select (last character).
    pub auto_enter_world: bool,
    pub extra_launch_args: Vec<String>,
    pub reduced_motion: String,
    pub sound: bool,
    pub theme: String,
    pub ui_scale: f64,
    pub channel: String,
    pub pinned_version: Option<String>,
    pub active_profile: String,
    pub profiles: BTreeMap<String, ProfileCfg>,
    pub library_root: String,
    pub feed_url: String,
    pub feed_ca_pin: Option<String>,
    pub realm_endpoint_override: Option<String>,
    /// Account / realm / armory API base (P16.5, `server/api`): https, or http on loopback / LAN / tailnet;
    /// `""` = no account server (the launcher runs on the device token only).
    pub api_url: String,
    pub auto_check_updates: bool,
    pub check_interval_minutes: u32,
    pub max_parallel_downloads: u32,
    pub bandwidth_limit_kbps: u32,
    pub allow_hard_links: bool,
    pub auto_update_launcher: bool,
    pub notify_on_release: bool,
    pub log_level: String,
    pub dismissed_notices: Vec<String>,
    pub window: WindowGeom,
    // P16.4 quality-of-life keys (LAUNCHER.md addendum 2)
    /// The first Play asked "minimise / tray / keep open" (answer stored in launchBehavior).
    pub launch_behavior_asked: bool,
    /// Bring the launcher back when the game closes.
    pub return_on_game_exit: bool,
    /// Bandwidth cap while the game runs (0 = same as bandwidthLimitKbps).
    pub bandwidth_limit_while_playing_kbps: u32,
    pub update_window: UpdateWindow,
    pub start_with_windows: bool,
    pub start_minimized: bool,
    /// `default` (leave Config.wtf), `windowed`, `fullscreen`, `windowed-fullscreen`.
    pub launch_window_mode: String,
    /// `""` (leave) or `WxH`.
    pub launch_resolution: String,
    /// Named addon sets: name → component ids (QoL "addon profiles").
    pub addon_sets: BTreeMap<String, Vec<String>>,
    /// Window close button: `ask` (the UI asks once), `close`, `minimize`, `tray`.
    pub close_behavior: String,
    /// Text size on top of `uiScale` (0.8-1.5).
    pub font_scale: f64,
    /// Scheduler may download updates in the background (else it only notifies).
    pub background_downloads: bool,
    /// "Pre-download upcoming patches automatically" (§3.13): the scheduler downloads a scheduled release
    /// ahead of its go-live (with `backgroundDownloads` and the update window), never applying it early.
    pub auto_predownload: bool,
    // Linux (Wine / Proton) game launch; ignored on Windows (docs/systems/LINUX.md)
    /// `auto` (umu-run, then wine, then Steam Proton), `umu`, `wine`, `proton`, `custom`.
    pub wine_runner: String,
    /// `custom` only: the command put in front of the game executable (split into words, never run by a shell).
    pub wine_command: String,
    /// `""` = the launcher-managed prefix (`<data dir>/wine-prefix`), else an absolute path.
    pub wine_prefix: String,
    /// Set `DXVK_HUD=0` for the game.
    pub wine_dxvk_hud_off: bool,
}

/// Defaults that depend on the machine / installer (`feed.json`).
#[derive(Debug, Clone, Default)]
pub struct Defaults {
    pub library_root: String,
    pub feed_url: String,
    pub feed_ca_pin: Option<String>,
}

impl Settings {
    pub fn defaults(d: &Defaults) -> Settings {
        Settings {
            schema_version: SCHEMA_VERSION,
            language: "en".into(),
            language_selected: false,
            start_page: "home".into(),
            launch_behavior: "minimize".into(),
            auto_launch_after_update: true,
            remember_login: true,
            last_account_name: String::new(),
            ascension_hd_patches: true,
            clear_cache_on_launch: false,
            graphics_compatibility: false,
            disable_graphics_enhancements: false,
            fix_config_realmlist: true,
            prefill_account_name: false,
            auto_login: true,
            auto_enter_world: false,
            extra_launch_args: vec![],
            reduced_motion: "system".into(),
            sound: true,
            theme: "dark".into(),
            ui_scale: 1.0,
            channel: "stable".into(),
            pinned_version: None,
            active_profile: "pristine".into(),
            profiles: BTreeMap::new(),
            library_root: d.library_root.clone(),
            feed_url: d.feed_url.clone(),
            feed_ca_pin: d.feed_ca_pin.clone(),
            realm_endpoint_override: None,
            api_url: DEFAULT_API_URL.into(),
            auto_check_updates: true,
            check_interval_minutes: 60,
            max_parallel_downloads: 4,
            bandwidth_limit_kbps: 0,
            allow_hard_links: true,
            auto_update_launcher: true,
            notify_on_release: true,
            log_level: "info".into(),
            dismissed_notices: vec![],
            window: WindowGeom::default(),
            launch_behavior_asked: false,
            return_on_game_exit: true,
            bandwidth_limit_while_playing_kbps: 0,
            update_window: UpdateWindow::default(),
            start_with_windows: false,
            start_minimized: true,
            launch_window_mode: "default".into(),
            launch_resolution: String::new(),
            addon_sets: BTreeMap::new(),
            close_behavior: "ask".into(),
            font_scale: 1.0,
            background_downloads: true,
            auto_predownload: true,
            wine_runner: "auto".into(),
            wine_command: String::new(),
            wine_prefix: String::new(),
            wine_dxvk_hud_off: true,
        }
    }
}

// ----------------------------------------------------------------------------- validators

/// UI languages the launcher ships (ui-v3 src/lib/i18n LANGS; engine-ts `Language`).
pub const LANGUAGES: &[&str] = &["en", "de", "fr", "es", "ru"];

fn one_of(v: &Value, allowed: &[&str]) -> Option<String> {
    v.as_str()
        .filter(|s| allowed.contains(s))
        .map(str::to_string)
}

fn int_range(v: &Value, lo: u64, hi: u64) -> Option<u64> {
    v.as_u64().filter(|n| (lo..=hi).contains(n))
}

fn is_host(s: &str) -> bool {
    (1..=253).contains(&s.len())
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b'-')
}

/// Linux / Unix: absolute, normalised `/a/b` path, ≤ 120 chars (the folder rule of bb-client, which also
/// keeps out the characters Wine's `Z:` mapping cannot name).
#[cfg(not(windows))]
pub fn is_profile_path(s: &str) -> bool {
    bb_client::folder::normal_path_problem(s).is_none()
}

/// `winePrefix`: `""` (the launcher-managed prefix) or an absolute Unix path without `.`/`..` segments or
/// control characters, ≤ 1024 chars.
pub fn is_wine_prefix(s: &str) -> bool {
    s.is_empty()
        || (s.len() <= 1024
            && s.starts_with('/')
            && s.trim_end_matches('/').len() > 1
            && !s.chars().any(char::is_control)
            && s.split('/').all(|seg| seg != "." && seg != ".."))
}

/// Absolute, normalised Windows path: `X:\a\b`, ≤ 120 chars, no `.`/`..`, no empty segments,
/// no forbidden characters, not a bare drive root, no UNC.
#[cfg(windows)]
pub fn is_profile_path(s: &str) -> bool {
    let b = s.as_bytes();
    if s.len() < 4 || s.len() > 120 || !b[0].is_ascii_alphabetic() || b[1] != b':' || b[2] != b'\\'
    {
        return false;
    }
    let rest = &s[3..];
    if rest.ends_with('\\') {
        return false;
    }
    rest.split('\\').all(|seg| {
        !seg.is_empty()
            && seg != "."
            && seg != ".."
            && !seg.ends_with('.')
            && !seg.ends_with(' ')
            && seg.chars().all(|c| {
                !c.is_control() && !matches!(c, '/' | ':' | '*' | '?' | '"' | '<' | '>' | '|')
            })
    })
}

fn update_window(v: &Value) -> Option<UpdateWindow> {
    let o = v.as_object()?;
    if o.keys()
        .any(|k| !matches!(k.as_str(), "enabled" | "startHour" | "endHour"))
    {
        return None;
    }
    Some(UpdateWindow {
        enabled: o.get("enabled")?.as_bool()?,
        start_hour: int_range(o.get("startHour")?, 0, 23)? as u32,
        end_hour: int_range(o.get("endHour")?, 0, 23)? as u32,
    })
}

fn addon_sets(v: &Value) -> Option<BTreeMap<String, Vec<String>>> {
    let o = v.as_object()?;
    if o.len() > 32 {
        return None;
    }
    let mut out = BTreeMap::new();
    for (k, x) in o {
        if !bb_manifest::is_component_id(k) {
            return None;
        }
        out.insert(
            k.clone(),
            string_list(x, 256, bb_manifest::is_component_id)?,
        );
    }
    Some(out)
}

fn bandwidth(v: &Value) -> Option<u32> {
    v.as_u64()
        .filter(|x| *x == 0 || (256..=10_000_000).contains(x))
        .map(|x| x as u32)
}

/// Feed URL: https, or plain http on loopback / private LAN / tailnet only (owner LAN feed
/// before TLS, LAUNCHER.md §5); no credentials, query or fragment.
fn is_feed_url(s: &str) -> bool {
    s.len() <= 2048 && (is_https_url(s) || bb_client::service::feed_url_ok(s))
}

fn is_https_url(s: &str) -> bool {
    if s.len() > 2048 {
        return false;
    }
    match url::Url::parse(s) {
        Ok(u) => {
            u.scheme() == "https"
                && u.host_str().is_some()
                && u.username().is_empty()
                && u.password().is_none()
                && u.query().is_none()
                && u.fragment().is_none()
        }
        Err(_) => false,
    }
}

fn string_list(v: &Value, max: usize, ok: impl Fn(&str) -> bool) -> Option<Vec<String>> {
    let arr = v.as_array()?;
    if arr.len() > max {
        return None;
    }
    let mut out: Vec<String> = Vec::with_capacity(arr.len());
    for x in arr {
        let s = x.as_str()?;
        if !ok(s) || out.iter().any(|o| o == s) {
            return None;
        }
        out.push(s.to_string());
    }
    Some(out)
}

fn profiles(v: &Value) -> Option<BTreeMap<String, ProfileCfg>> {
    let obj = v.as_object()?;
    let mut out = BTreeMap::new();
    for (k, p) in obj {
        if k != "pristine" && k != "hd" {
            return None;
        }
        let po = p.as_object()?;
        if po
            .keys()
            .any(|x| x != "path" && x != "components" && x != "gameExe")
        {
            return None;
        }
        let path = po.get("path")?.as_str()?;
        if !is_profile_path(path) {
            return None;
        }
        let components = match po.get("components") {
            None => vec![],
            Some(c) => string_list(c, 256, bb_manifest::is_component_id)?,
        };
        let game_exe = match po.get("gameExe") {
            None | Some(Value::Null) => None,
            Some(g) => Some(bb_manifest::GameExe::parse(g.as_str()?)?),
        };
        out.insert(
            k.clone(),
            ProfileCfg {
                path: path.into(),
                components,
                game_exe,
            },
        );
    }
    Some(out)
}

fn window(v: &Value) -> Option<WindowGeom> {
    let o = v.as_object()?;
    if o.keys()
        .any(|k| !matches!(k.as_str(), "x" | "y" | "w" | "h" | "maximized"))
    {
        return None;
    }
    let coord = |k: &str| -> Option<Option<i32>> {
        match o.get(k) {
            None | Some(Value::Null) => Some(None),
            Some(x) => x
                .as_i64()
                .filter(|n| (-32768..=32768).contains(n))
                .map(|n| Some(n as i32)),
        }
    };
    let x = coord("x")?;
    let y = coord("y")?;
    if x.is_some() != y.is_some() {
        return None;
    }
    Some(WindowGeom {
        x,
        y,
        w: int_range(o.get("w")?, MIN_W as u64, 16384)? as u32,
        h: int_range(o.get("h")?, MIN_H as u64, 16384)? as u32,
        maximized: o
            .get("maximized")
            .map(Value::as_bool)
            .unwrap_or(Some(false))?,
    })
}

/// Sanitise a raw JSON value. Returns the clean settings and the keys that were invalid or unknown.
pub fn sanitize(raw: &Value, d: &Defaults) -> (Settings, Vec<String>) {
    let mut s = Settings::defaults(d);
    let mut issues = vec![];
    let Some(obj) = raw.as_object() else {
        return (s, vec!["<root is not an object>".into()]);
    };
    for (k, v) in obj {
        let ok = match k.as_str() {
            "schemaVersion" => v.as_u64() == Some(SCHEMA_VERSION),
            "language" => one_of(v, LANGUAGES).map(|x| s.language = x).is_some(),
            "languageSelected" => v.as_bool().map(|x| s.language_selected = x).is_some(),
            "startPage" => one_of(v, &["home", "news", "addons"])
                .map(|x| s.start_page = x)
                .is_some(),
            "launchBehavior" => one_of(v, &["close", "minimize", "tray", "keep-open"])
                .map(|x| s.launch_behavior = x)
                .is_some(),
            "autoLaunchAfterUpdate" => v
                .as_bool()
                .map(|x| s.auto_launch_after_update = x)
                .is_some(),
            "rememberLogin" => v.as_bool().map(|x| s.remember_login = x).is_some(),
            "lastAccountName" => v
                .as_str()
                .filter(|x| x.len() <= 32 && x.chars().all(|c| c.is_ascii_graphic()))
                .map(|x| s.last_account_name = x.into())
                .is_some(),
            "ascensionHdPatches" => v.as_bool().map(|x| s.ascension_hd_patches = x).is_some(),
            "clearCacheOnLaunch" => v.as_bool().map(|x| s.clear_cache_on_launch = x).is_some(),
            "graphicsCompatibility" => v.as_bool().map(|x| s.graphics_compatibility = x).is_some(),
            "disableGraphicsEnhancements" => v
                .as_bool()
                .map(|x| s.disable_graphics_enhancements = x)
                .is_some(),
            "fixConfigRealmlist" => v.as_bool().map(|x| s.fix_config_realmlist = x).is_some(),
            "prefillAccountName" => v.as_bool().map(|x| s.prefill_account_name = x).is_some(),
            "autoLogin" => v.as_bool().map(|x| s.auto_login = x).is_some(),
            "autoEnterWorld" => v.as_bool().map(|x| s.auto_enter_world = x).is_some(),
            "extraLaunchArgs" => string_list(v, LAUNCH_ARGS.len(), |a| LAUNCH_ARGS.contains(&a))
                .map(|x| s.extra_launch_args = x)
                .is_some(),
            "reducedMotion" => one_of(v, &["system", "on", "off"])
                .map(|x| s.reduced_motion = x)
                .is_some(),
            "sound" => v.as_bool().map(|x| s.sound = x).is_some(),
            "theme" => one_of(v, &["system", "dark", "light"])
                .map(|x| s.theme = x)
                .is_some(),
            "uiScale" => v
                .as_f64()
                .filter(|x| x.is_finite() && (0.8..=1.5).contains(x))
                .map(|x| s.ui_scale = x)
                .is_some(),
            "channel" => one_of(v, &["stable", "test"])
                .map(|x| s.channel = x)
                .is_some(),
            "pinnedVersion" => match v {
                Value::Null => {
                    s.pinned_version = None;
                    true
                }
                _ => v
                    .as_str()
                    .filter(|x| bb_manifest::parse_version(x).is_some())
                    .map(|x| s.pinned_version = Some(x.into()))
                    .is_some(),
            },
            "activeProfile" => one_of(v, &["pristine", "hd"])
                .map(|x| s.active_profile = x)
                .is_some(),
            "profiles" => profiles(v).map(|x| s.profiles = x).is_some(),
            "libraryRoot" => v
                .as_str()
                .filter(|x| is_profile_path(x))
                .map(|x| s.library_root = x.into())
                .is_some(),
            "feedUrl" => v
                .as_str()
                .filter(|x| x.is_empty() || is_feed_url(x))
                .map(|x| s.feed_url = x.into())
                .is_some(),
            "feedCaPin" => match v {
                Value::Null => {
                    s.feed_ca_pin = None;
                    true
                }
                _ => v
                    .as_str()
                    .filter(|x| bb_manifest::is_sha256_hex(x))
                    .map(|x| s.feed_ca_pin = Some(x.into()))
                    .is_some(),
            },
            "realmEndpointOverride" => match v {
                Value::Null => {
                    s.realm_endpoint_override = None;
                    true
                }
                _ => v
                    .as_str()
                    .filter(|x| is_host(x))
                    .map(|x| s.realm_endpoint_override = Some(x.into()))
                    .is_some(),
            },
            "apiUrl" => v
                .as_str()
                .filter(|x| x.is_empty() || bb_api_client::base_url_ok(x))
                .map(|x| s.api_url = x.into())
                .is_some(),
            "autoCheckUpdates" => v.as_bool().map(|x| s.auto_check_updates = x).is_some(),
            "checkIntervalMinutes" => int_range(v, 15, 1440)
                .map(|x| s.check_interval_minutes = x as u32)
                .is_some(),
            "maxParallelDownloads" => int_range(v, 1, 8)
                .map(|x| s.max_parallel_downloads = x as u32)
                .is_some(),
            "bandwidthLimitKbps" => bandwidth(v).map(|x| s.bandwidth_limit_kbps = x).is_some(),
            "allowHardLinks" => v.as_bool().map(|x| s.allow_hard_links = x).is_some(),
            "autoUpdateLauncher" => v.as_bool().map(|x| s.auto_update_launcher = x).is_some(),
            "notifyOnRelease" => v.as_bool().map(|x| s.notify_on_release = x).is_some(),
            "logLevel" => one_of(v, &["info", "debug", "trace"])
                .map(|x| s.log_level = x)
                .is_some(),
            "dismissedNotices" => string_list(v, 256, bb_manifest::is_component_id)
                .map(|x| s.dismissed_notices = x)
                .is_some(),
            "window" => window(v).map(|x| s.window = x).is_some(),
            "launchBehaviorAsked" => v.as_bool().map(|x| s.launch_behavior_asked = x).is_some(),
            "returnOnGameExit" => v.as_bool().map(|x| s.return_on_game_exit = x).is_some(),
            "bandwidthLimitWhilePlayingKbps" => bandwidth(v)
                .map(|x| s.bandwidth_limit_while_playing_kbps = x)
                .is_some(),
            "updateWindow" => update_window(v).map(|x| s.update_window = x).is_some(),
            "startWithWindows" => v.as_bool().map(|x| s.start_with_windows = x).is_some(),
            "startMinimized" => v.as_bool().map(|x| s.start_minimized = x).is_some(),
            "launchWindowMode" => one_of(
                v,
                &["default", "windowed", "fullscreen", "windowed-fullscreen"],
            )
            .map(|x| s.launch_window_mode = x)
            .is_some(),
            "launchResolution" => v
                .as_str()
                .filter(|x| bb_client::wtf::valid_resolution(x))
                .map(|x| s.launch_resolution = x.into())
                .is_some(),
            "addonSets" => addon_sets(v).map(|x| s.addon_sets = x).is_some(),
            "closeBehavior" => one_of(v, &["ask", "close", "minimize", "tray"])
                .map(|x| s.close_behavior = x)
                .is_some(),
            "fontScale" => v
                .as_f64()
                .filter(|x| x.is_finite() && (0.8..=1.5).contains(x))
                .map(|x| s.font_scale = x)
                .is_some(),
            "backgroundDownloads" => v.as_bool().map(|x| s.background_downloads = x).is_some(),
            "autoPredownload" => v.as_bool().map(|x| s.auto_predownload = x).is_some(),
            "wineRunner" => one_of(v, &bb_client::wine::RUNNER_CHOICES)
                .map(|x| s.wine_runner = x)
                .is_some(),
            "wineCommand" => v
                .as_str()
                .filter(|x| bb_client::wine::valid_command(x))
                .map(|x| s.wine_command = x.into())
                .is_some(),
            "winePrefix" => v
                .as_str()
                .filter(|x| is_wine_prefix(x))
                .map(|x| s.wine_prefix = x.into())
                .is_some(),
            "wineDxvkHudOff" => v.as_bool().map(|x| s.wine_dxvk_hud_off = x).is_some(),
            _ => {
                issues.push(format!("{k} (unknown, dropped)"));
                continue;
            }
        };
        if !ok {
            issues.push(k.clone());
        }
    }
    (s, issues)
}

#[derive(Debug, Clone, Default)]
pub struct LoadReport {
    pub issues: Vec<String>,
    pub corrupt_backup: Option<PathBuf>,
}

fn timestamp() -> String {
    let fmt = time::macros::format_description!("[year][month][day]T[hour][minute][second]Z");
    time::OffsetDateTime::now_utc()
        .format(&fmt)
        .expect("formats")
}

fn backup_corrupt(path: &Path) -> std::io::Result<PathBuf> {
    let base = format!("{}.corrupt-{}", path.display(), timestamp());
    let mut dst = PathBuf::from(&base);
    let mut n = 1;
    while dst.exists() {
        dst = PathBuf::from(format!("{base}-{n}"));
        n += 1;
    }
    std::fs::copy(path, &dst)?;
    Ok(dst)
}

/// Load + sanitise. Missing file → defaults. Unreadable / not JSON / not an object → backup and defaults.
pub fn load(path: &Path, d: &Defaults) -> (Settings, LoadReport) {
    let mut report = LoadReport::default();
    let bytes = match std::fs::read(path) {
        Ok(b) => b,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
            return (Settings::defaults(d), report);
        }
        Err(e) => {
            tracing::warn!("settings unreadable: {e}");
            report.issues.push("<file unreadable>".into());
            return (Settings::defaults(d), report);
        }
    };
    match serde_json::from_slice::<Value>(&bytes) {
        Ok(v) if v.is_object() => {
            let (s, issues) = sanitize(&v, d);
            report.issues = issues;
            (s, report)
        }
        _ => {
            match backup_corrupt(path) {
                Ok(p) => {
                    tracing::warn!(backup = %p.display(), "settings.json corrupt; defaults used");
                    report.corrupt_backup = Some(p);
                }
                Err(e) => tracing::error!("could not back up corrupt settings: {e}"),
            }
            report.issues.push("<file corrupt>".into());
            (Settings::defaults(d), report)
        }
    }
}

/// Sanitise and write atomically (tmp + fsync + rename). Returns what was stored.
pub fn save(path: &Path, raw: &Value, d: &Defaults) -> std::io::Result<(Settings, Vec<String>)> {
    let (s, issues) = sanitize(raw, d);
    let dir = path.parent().unwrap_or(Path::new("."));
    std::fs::create_dir_all(dir)?;
    let tmp = path.with_extension("json.tmp");
    {
        let mut f = std::fs::File::create(&tmp)?;
        let mut b = serde_json::to_vec_pretty(&s).expect("settings serialise");
        b.push(b'\n');
        f.write_all(&b)?;
        f.sync_all()?;
    }
    std::fs::rename(&tmp, path)?;
    Ok((s, issues))
}

pub fn to_value(s: &Settings) -> Value {
    serde_json::to_value(s).expect("settings serialise")
}

/// Merge `patch` over `base` (shallow), used by settings_save so the UI may send a subset.
pub fn merged(base: &Settings, patch: &Value) -> Value {
    let mut v = to_value(base);
    if let (Some(o), Some(p)) = (v.as_object_mut(), patch.as_object()) {
        for (k, x) in p {
            o.insert(k.clone(), x.clone());
        }
    }
    v
}

#[cfg(test)]
mod tests;
