//! Engine wiring for the shell (LAUNCHER.md §2.2–§2.12, §3.11): profiles, update / repair /
//! verify, pause / resume, bandwidth (incl. "limit while playing"), scheduled background
//! updates, rollback, components, Play sequence + game watch, WTF backup, foreign MPQ scan,
//! diagnostics, autostart, tray. All heavy work is in `bb-client`; this module only holds state,
//! reads settings and emits events.
//!
//! Events: `engine-progress` (download progress), `engine-state` (op start / finish / error),
//! `game-state` (running / exited), `notice` (update available, crash, schedule).

use std::collections::BTreeSet;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use bb_client::service::{self, Engine, FeedConfig, LaunchOptions, ProfileSpec, Release, Transfer};
use bb_update::plan::{GraphicsToggles, PlanMode};
use serde::Serialize;
use serde_json::{Value, json};
use tauri::{AppHandle, Emitter, Manager};

use crate::commands::{AppState, CmdError};
use crate::settings::{self, ProfileCfg, Settings};

const TOKEN_ENTROPY: &[u8] = b"bronzebeard-feed-token-v1";

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct OpInfo {
    pub kind: String,
    pub profile: String,
    pub started_ms: u128,
    pub phase: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct GameInfo {
    pub profile: String,
    pub pid: u32,
    pub started_ms: u128,
    /// wall clock (unix ms) of the start: the play-session key (`qol`)
    pub started_unix_ms: i64,
}

/// Shell-side engine state (managed by Tauri).
pub struct Shell {
    pub engine: Engine,
    pub op: Mutex<Option<OpInfo>>,
    pub cancel: Mutex<Arc<AtomicBool>>,
    pub bandwidth: Arc<AtomicU32>,
    pub game: Mutex<Option<GameInfo>>,
    pub last_progress: Mutex<Option<Value>>,
    /// Last op that stopped (paused/failed) and can be resumed: (kind, profile).
    pub resumable: Mutex<Option<(String, String)>>,
    pub last_exit: Mutex<Option<bb_client::process::GameExit>>,
    pub epoch: Instant,
    pub launcher_dir: Option<PathBuf>,
    /// Pre-download of a scheduled release (§3.13, `crate::predownload`): its own slot, cancel flag and
    /// progress, so Play stays available while it runs.
    pub predl: Mutex<Option<OpInfo>>,
    pub predl_cancel: Mutex<Arc<AtomicBool>>,
    pub predl_progress: Mutex<Option<Value>>,
    pub predl_stopped: Mutex<Option<crate::predownload::Stopped>>,
}

impl Shell {
    pub fn new(config_dir: &Path, launcher_dir: Option<PathBuf>) -> Shell {
        Shell {
            engine: Engine::new(bb_client::keys::feed_keys(), config_dir),
            op: Mutex::new(None),
            cancel: Mutex::new(Arc::new(AtomicBool::new(false))),
            bandwidth: Arc::new(AtomicU32::new(0)),
            game: Mutex::new(None),
            last_progress: Mutex::new(None),
            resumable: Mutex::new(None),
            last_exit: Mutex::new(None),
            epoch: Instant::now(),
            launcher_dir,
            predl: Mutex::new(None),
            predl_cancel: Mutex::new(Arc::new(AtomicBool::new(false))),
            predl_progress: Mutex::new(None),
            predl_stopped: Mutex::new(None),
        }
    }
    fn ms(&self) -> u128 {
        self.epoch.elapsed().as_millis()
    }
}

pub(crate) fn err(e: bb_client::ClientError) -> CmdError {
    CmdError {
        code: e.code,
        message: e.message,
    }
}

pub(crate) fn settings_of(app: &AppHandle) -> Settings {
    app.state::<AppState>()
        .settings
        .lock()
        .expect("settings lock")
        .clone()
}

fn save_patch(app: &AppHandle, patch: Value) -> Result<Settings, CmdError> {
    let st = app.state::<AppState>();
    let mut cur = st.settings.lock().expect("settings lock");
    let merged = settings::merged(&cur, &patch);
    let (stored, issues) = settings::save(&st.paths.settings_file(), &merged, &st.defaults)
        .map_err(|e| CmdError::new("io", e.to_string()))?;
    if !issues.is_empty() {
        return Err(CmdError::new(
            "invalid_input",
            format!("rejected settings: {issues:?}"),
        ));
    }
    *cur = stored.clone();
    drop(cur);
    // shell-side saves (profile create/remove, pins, components, ...) reach the UI's stores too; without this the
    // UI kept showing "Install / no profile" after the wizard created one (P16.6 E2E-1)
    let _ = app.emit("settings-changed", settings::to_value(&stored));
    Ok(stored)
}

// ------------------------------------------------------------------ device token (DPAPI)

fn token_file(app: &AppHandle) -> PathBuf {
    app.state::<AppState>()
        .paths
        .config_dir
        .join("feed-token.bin")
}

pub fn token_load(app: &AppHandle) -> Option<String> {
    let b = std::fs::read(token_file(app)).ok()?;
    let plain = bb_sign::userseal::open(&b, TOKEN_ENTROPY).ok()?;
    String::from_utf8(plain).ok()
}

fn token_ok(t: &str) -> bool {
    (32..=256).contains(&t.len())
        && t.bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.' | b'~'))
}

#[tauri::command]
pub fn feed_token_set(app: AppHandle, token: String) -> Result<(), CmdError> {
    let t = token.trim();
    if !token_ok(t) {
        return Err(CmdError::new(
            "invalid_input",
            "a device token is 32-256 characters of A-Z a-z 0-9 - _ . ~",
        ));
    }
    let blob = bb_sign::userseal::seal(t.as_bytes(), TOKEN_ENTROPY)
        .map_err(|e| CmdError::new("dpapi", e.to_string()))?;
    bb_update::fsx::atomic_write(&token_file(&app), &blob)
        .map_err(|e| CmdError::new("io", e.to_string()))?;
    tracing::info!("device token stored (DPAPI on Windows, userseal elsewhere)");
    Ok(())
}

#[tauri::command]
pub fn feed_token_clear(app: AppHandle) -> Result<(), CmdError> {
    let _ = std::fs::remove_file(token_file(&app));
    Ok(())
}

pub(crate) fn feed_cfg(app: &AppHandle, s: &Settings) -> Result<FeedConfig, CmdError> {
    if s.feed_url.is_empty() {
        return Err(CmdError::new(
            "no_feed",
            "no feed configured (Settings → Feed)",
        ));
    }
    let mut url =
        url::Url::parse(&s.feed_url).map_err(|e| CmdError::new("invalid_input", e.to_string()))?;
    if !url.path().ends_with('/') {
        let p = format!("{}/", url.path());
        url.set_path(&p);
    }
    Ok(FeedConfig {
        url,
        // P16.5: the signed-in session's feed token first; the DPAPI device token (owner bootstrap) as fallback
        token: crate::account::active_feed_token(app).or_else(|| token_load(app)),
        channel: s.channel.clone(),
        pinned: s.pinned_version.clone(),
        ca_pin: s.feed_ca_pin.clone(),
    })
}

pub(crate) fn spec_for(s: &Settings, profile: &str) -> Result<ProfileSpec, CmdError> {
    let p = s
        .profiles
        .get(profile)
        .ok_or_else(|| CmdError::new("no_profile", format!("profile {profile} is not set up")))?;
    let mut spec = ProfileSpec::new(profile, Path::new(&p.path));
    spec.components = p.components.iter().cloned().collect();
    spec.graphics = GraphicsToggles {
        d3d9_off: s.graphics_compatibility,
        dxgi_off: s.disable_graphics_enhancements,
    };
    spec.allow_hardlinks = s.allow_hard_links;
    spec.siblings = s
        .profiles
        .iter()
        .filter(|(k, _)| k.as_str() != profile)
        .map(|(_, v)| PathBuf::from(&v.path))
        .collect();
    Ok(spec)
}

pub(crate) fn resolve_profile(s: &Settings, p: Option<String>) -> String {
    p.unwrap_or_else(|| s.active_profile.clone())
}

// ------------------------------------------------------------------ status

#[tauri::command]
pub async fn feed_status(app: AppHandle) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let token = token_load(&app).is_some();
    let base = json!({
        "feedUrl": s.feed_url, "channel": s.channel, "pinnedVersion": s.pinned_version,
        "tokenStored": token, "keys": bb_client::keys::feed_keys().len(),
    });
    let cfg = match feed_cfg(&app, &s) {
        Ok(c) => c,
        Err(e) => return Ok(json!({"base": base, "ok": false, "error": e})),
    };
    let sh = app.state::<Shell>();
    match sh.engine.fetch(&cfg).await {
        Ok(r) => Ok(json!({"base": base, "ok": true, "release": release_info(&r)})),
        Err(e) => Ok(json!({"base": base, "ok": false, "error": err(e)})),
    }
}

fn release_info(r: &Release) -> Value {
    let m = &r.manifest;
    json!({
        "version": m.version, "channel": m.channel, "sequence": m.sequence, "createdAt": m.created_at,
        "notes": m.notes, "files": m.files.len(), "bytes": m.total_size(),
        "previousVersion": m.previous_version, "rollbackOf": m.rollback_of,
        "minimumLauncherVersion": m.minimum_launcher_version, "clearCache": m.clear_cache,
        "components": m.components, "offline": r.offline, "goLive": m.go_live,
        "gameExe": m.game_exe(),
    })
}

#[tauri::command]
pub fn engine_state(app: AppHandle) -> Value {
    let sh = app.state::<Shell>();
    let s = settings_of(&app);
    let profiles: Vec<Value> = s
        .profiles
        .iter()
        .map(|(id, p)| {
            let st =
                bb_update::state::State::load(&bb_update::state::Meta::new(Path::new(&p.path)))
                    .ok()
                    .flatten();
            json!({
                "id": id, "path": p.path, "components": p.components,
                "installedVersion": st.as_ref().map(|x| x.version.clone()),
                "channel": st.as_ref().map(|x| x.channel.clone()),
                "updatedAt": st.as_ref().map(|x| x.updated_at.clone()),
                "pendingClearCache": st.as_ref().is_some_and(|x| x.pending_clear_cache),
                "running": !bb_client::process::running_in(Path::new(&p.path)).is_empty(),
                // D-042: the executable Play starts (override > release gameExe > Ascension.exe) and the override
                "gameExe": p.game_exe.or(st.as_ref().and_then(|x| x.game_exe)).unwrap_or_default(),
                "gameExeOverride": p.game_exe,
                "releaseGameExe": st.as_ref().and_then(|x| x.game_exe).unwrap_or_default(),
            })
        })
        .collect();
    json!({
        "op": *sh.op.lock().expect("op"),
        "progress": *sh.last_progress.lock().expect("progress"),
        "game": *sh.game.lock().expect("game"),
        "lastExit": *sh.last_exit.lock().expect("exit"),
        "resumable": sh.resumable.lock().expect("res").as_ref().map(|(k, p)| json!({"kind": k, "profile": p})),
        "bandwidthKbps": sh.bandwidth.load(Ordering::Relaxed),
        "predownload": {
            "op": *sh.predl.lock().expect("predl"),
            "progress": *sh.predl_progress.lock().expect("predl"),
            "stopped": sh.predl_stopped.lock().expect("predl").as_ref()
                .map(|x| json!({"profile": x.profile, "reason": x.reason, "message": x.message})),
        },
        "activeProfile": s.active_profile,
        "profiles": profiles,
    })
}

// ------------------------------------------------------------------ wizard

#[tauri::command]
pub fn wizard_probe_folder(
    app: AppHandle,
    path: String,
    purpose: String,
) -> Result<Value, CmdError> {
    let pur = match purpose.as_str() {
        "new" => bb_client::folder::Purpose::NewProfile,
        "in-place" => bb_client::folder::Purpose::ManageInPlace,
        "source" => bb_client::folder::Purpose::AdoptSource,
        _ => {
            return Err(CmdError::new(
                "invalid_input",
                "purpose: new | in-place | source",
            ));
        }
    };
    if path.len() > 400 {
        return Err(CmdError::new("invalid_input", "path too long"));
    }
    let ctx = bb_client::folder::FolderCtx {
        launcher_dir: app.state::<Shell>().launcher_dir.clone(),
        baselines: bb_client::folder::default_baselines(),
        env: None,
    };
    let r = bb_client::folder::validate(Path::new(&path), pur, &ctx);
    Ok(serde_json::to_value(r).expect("json"))
}

#[tauri::command]
pub fn wizard_detect_clients(app: AppHandle) -> Value {
    let s = settings_of(&app);
    json!({
        "clients": bb_client::folder::detect_clients(),
        "libraryRoot": s.library_root,
        "suggested": {
            "pristine": Path::new(&s.library_root).join("Standard"),
            "hd": Path::new(&s.library_root).join("Ultra-HD"),
        },
    })
}

/// `mode`: `adopt` (seed from `source`, read-only), `in-place` (the folder becomes the
/// profile), `full` (download everything). Starts an install op; progress via events.
#[tauri::command]
pub fn profile_create(
    app: AppHandle,
    profile: String,
    path: String,
    mode: String,
    source: Option<String>,
) -> Result<(), CmdError> {
    if profile != "pristine" && profile != "hd" {
        return Err(CmdError::new("invalid_input", "profile: pristine | hd"));
    }
    let purpose = match mode.as_str() {
        "adopt" | "full" => "new",
        "in-place" => "in-place",
        _ => {
            return Err(CmdError::new(
                "invalid_input",
                "mode: adopt | in-place | full",
            ));
        }
    };
    let r = wizard_probe_folder(app.clone(), path.clone(), purpose.into())?;
    if r["ok"] != json!(true) {
        return Err(CmdError::new("folder_rejected", r["problems"].to_string()));
    }
    let seeds = match (mode.as_str(), &source) {
        ("adopt", Some(src)) => {
            let rs = wizard_probe_folder(app.clone(), src.clone(), "source".into())?;
            if rs["ok"] != json!(true) {
                return Err(CmdError::new("source_rejected", rs["problems"].to_string()));
            }
            vec![PathBuf::from(src)]
        }
        ("adopt", None) => {
            return Err(CmdError::new(
                "invalid_input",
                "adopt needs a source folder",
            ));
        }
        _ => vec![],
    };
    let s = settings_of(&app);
    let mut profiles = s.profiles.clone();
    profiles.insert(
        profile.clone(),
        ProfileCfg {
            path: path.clone(),
            components: vec![],
            game_exe: None,
        },
    );
    save_patch(
        &app,
        json!({"profiles": profiles, "activeProfile": profile}),
    )?;
    start_op(app, "install", profile, seeds)
}

#[tauri::command]
pub fn profile_remove(
    app: AppHandle,
    profile: String,
    remove_files: bool,
    remove_user_data: bool,
) -> Result<Value, CmdError> {
    busy_check(&app)?;
    let s = settings_of(&app);
    let p = s
        .profiles
        .get(&profile)
        .ok_or_else(|| CmdError::new("no_profile", "unknown profile"))?
        .clone();
    let mut rep = json!({"removedFiles": 0});
    if remove_files {
        rep = serde_json::to_value(
            bb_client::service::uninstall(Path::new(&p.path), remove_user_data).map_err(err)?,
        )
        .expect("json");
    }
    let mut profiles = s.profiles.clone();
    profiles.remove(&profile);
    let active = if s.active_profile == profile {
        profiles
            .keys()
            .next()
            .cloned()
            .unwrap_or_else(|| "pristine".into())
    } else {
        s.active_profile.clone()
    };
    save_patch(&app, json!({"profiles": profiles, "activeProfile": active}))?;
    Ok(rep)
}

// ------------------------------------------------------------------ ops

pub(crate) fn busy_check(app: &AppHandle) -> Result<(), CmdError> {
    let sh = app.state::<Shell>();
    if let Some(o) = &*sh.op.lock().expect("op") {
        return Err(CmdError::new("busy", format!("{} is running", o.kind)));
    }
    Ok(())
}

fn emit_state(app: &AppHandle, v: Value) {
    let _ = app.emit("engine-state", v);
}

/// Repair choices of the Repair dialog (defaults = what a plain Repair does).
#[derive(Debug, Clone, Copy)]
pub(crate) struct RepairOpts {
    pub restore_toggles: bool,
    pub restore_user_editable: bool,
}

impl Default for RepairOpts {
    fn default() -> Self {
        Self {
            restore_toggles: true,
            restore_user_editable: false,
        }
    }
}

/// Start an engine op in the background. `kind`: install | update | repair.
fn start_op(
    app: AppHandle,
    kind: &str,
    profile: String,
    seeds: Vec<PathBuf>,
) -> Result<(), CmdError> {
    start_op_with(app, kind, profile, seeds, RepairOpts::default())
}

fn start_op_with(
    app: AppHandle,
    kind: &str,
    profile: String,
    seeds: Vec<PathBuf>,
    repair: RepairOpts,
) -> Result<(), CmdError> {
    let s = settings_of(&app);
    let mut spec = spec_for(&s, &profile)?;
    spec.seeds = seeds;
    spec.restore_toggles = repair.restore_toggles;
    spec.restore_user_editable = repair.restore_user_editable;
    let cfg = feed_cfg(&app, &s)?;
    {
        let sh = app.state::<Shell>();
        let mut op = sh.op.lock().expect("op");
        if let Some(o) = &*op {
            return Err(CmdError::new("busy", format!("{} is running", o.kind)));
        }
        if sh
            .game
            .lock()
            .expect("game")
            .as_ref()
            .is_some_and(|g| g.profile == profile)
        {
            return Err(CmdError::new(
                "game_running",
                "close the game before updating this profile",
            ));
        }
        *op = Some(OpInfo {
            kind: kind.into(),
            profile: profile.clone(),
            started_ms: sh.ms(),
            phase: "checking".into(),
        });
        *sh.cancel.lock().expect("cancel") = Arc::new(AtomicBool::new(false));
        *sh.resumable.lock().expect("res") = None;
    }
    // one writer in downloads/: a running pre-download pauses now and resumes after this op (§3.13)
    let interrupted = crate::predownload::stop(&app, "update");
    let kind = kind.to_string();
    crate::taskbar::started(&app);
    emit_state(
        &app,
        json!({"event": "started", "kind": kind, "profile": profile}),
    );
    tauri::async_runtime::spawn(async move {
        if interrupted {
            crate::predownload::wait_idle(&app, Duration::from_secs(30)).await;
        }
        let r = run_op(&app, &kind, &spec, &cfg, &s).await;
        let sh = app.state::<Shell>();
        *sh.op.lock().expect("op") = None;
        crate::predownload::resume_after_op(&app);
        match r {
            Ok(v) => {
                tracing::info!(kind, profile = spec.id, "engine op finished");
                crate::taskbar::ended(&app, crate::taskbar::Outcome::Done);
                // first install on a fresh PC: the client art (D-032) can be extracted only now
                crate::art::ensure(&app);
                emit_state(
                    &app,
                    json!({"event": "finished", "kind": kind, "profile": spec.id, "result": v}),
                );
            }
            Err(e) => {
                tracing::warn!(kind, code = e.code, "engine op failed: {}", e.message);
                crate::taskbar::ended(
                    &app,
                    if e.code == "paused" {
                        crate::taskbar::Outcome::Paused
                    } else {
                        crate::taskbar::Outcome::Failed
                    },
                );
                if matches!(
                    e.code,
                    "paused" | "feed_unreachable" | "download_failed" | "feed_busy"
                ) {
                    *sh.resumable.lock().expect("res") = Some((kind.clone(), spec.id.clone()));
                }
                emit_state(
                    &app,
                    json!({"event": "failed", "kind": kind, "profile": spec.id, "error": e}),
                );
            }
        }
    });
    Ok(())
}

async fn run_op(
    app: &AppHandle,
    kind: &str,
    spec: &ProfileSpec,
    cfg: &FeedConfig,
    s: &Settings,
) -> Result<Value, CmdError> {
    let sh = app.state::<Shell>();
    let rel = sh.engine.fetch(cfg).await.map_err(err)?;
    let min = rel.manifest.minimum_launcher_version.clone();
    if let Some(min) = &min {
        let me = app.package_info().version.to_string();
        if bb_manifest::parse_version(&me) < bb_manifest::parse_version(min) {
            return Err(CmdError::new(
                "launcher_update_required",
                format!(
                    "release {} needs launcher {min} (this is {me})",
                    rel.manifest.version
                ),
            ));
        }
    }
    let mode = if kind == "repair" {
        PlanMode::Repair
    } else {
        PlanMode::Update
    };
    let app2 = app.clone();
    let progress: bb_update::download::ProgressFn =
        Arc::new(move |p: &bb_update::download::Progress| {
            let v = serde_json::to_value(p).unwrap_or(Value::Null);
            let shp = app2.state::<Shell>();
            if let Some(o) = shp.op.lock().expect("op").as_mut() {
                o.phase = p.phase.to_string();
            }
            *shp.last_progress.lock().expect("progress") = Some(v.clone());
            crate::taskbar::progress(&app2, p.bytes_done, p.bytes_total);
            let _ = app2.emit("engine-progress", v);
        });
    let playing = sh.game.lock().expect("game").is_some();
    sh.bandwidth.store(
        if playing && s.bandwidth_limit_while_playing_kbps > 0 {
            s.bandwidth_limit_while_playing_kbps
        } else {
            s.bandwidth_limit_kbps
        },
        Ordering::Relaxed,
    );
    let t = Transfer {
        parallel: s.max_parallel_downloads as usize,
        bandwidth_kbps: sh.bandwidth.clone(),
        cancel: sh.cancel.lock().expect("cancel").clone(),
        progress: Some(progress),
    };
    let r = service::run(spec, &rel, mode, Some(cfg), &t)
        .await
        .map_err(err)?;
    Ok(json!({
        "version": r.version, "mode": r.mode, "added": r.plan.add.len(), "replaced": r.plan.replace.len(),
        "deleted": r.plan.delete.len(), "kept": r.plan.keep.len(), "downloadBytes": r.plan.download_bytes,
        "seedFiles": r.plan.seed_files, "seedBytes": r.plan.seed_bytes, "hardLinks": r.plan.hard_links,
        "download": r.download, "elapsedMs": r.elapsed_ms as u64, "warnings": r.plan.warnings,
        "notes": rel.manifest.notes,
    }))
}

/// Plan only: what an update / repair would do (Repair confirm dialog, §2.9) or the check.
#[tauri::command]
pub async fn engine_check(
    app: AppHandle,
    profile: Option<String>,
    mode: Option<String>,
) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let profile = resolve_profile(&s, profile);
    let spec = spec_for(&s, &profile)?;
    let cfg = feed_cfg(&app, &s)?;
    let sh = app.state::<Shell>();
    let fetched = match sh.engine.fetch_full(&cfg).await {
        Ok(f) => f,
        Err(e) if e.code == "feed_unreachable" || e.code == "feed_busy" => {
            tracing::warn!(error = %e, "feed unreachable; using the cached release");
            service::Fetched {
                current: sh.engine.cached(&cfg).map_err(err)?,
                upcoming: None,
                scheduled_checked: false,
            }
        }
        Err(e) => return Err(err(e)),
    };
    // a pre-download the feed no longer schedules (cancelled / superseded / installed) is discarded
    if fetched.scheduled_checked
        && sh.predl.lock().expect("predl").is_none()
        && let Err(e) = service::reconcile_predownload(&spec, &fetched)
    {
        tracing::warn!(code = e.code, "pre-download reconcile: {}", e.message);
    }
    let scheduled = crate::predownload::status_json(&app, &profile, &fetched).await;
    let rel = fetched.current;
    let mode = match mode.as_deref() {
        Some("repair") => PlanMode::Repair,
        _ => PlanMode::Update,
    };
    let plan = service::check(&spec, &rel, mode).await.map_err(err)?;
    Ok(json!({
        "scheduled": scheduled,
        "release": release_info(&rel),
        "needsUpdate": plan.needs_update,
        "add": plan.add.iter().map(|c| &c.path).collect::<Vec<_>>(),
        "replace": plan.replace.iter().map(|c| &c.path).collect::<Vec<_>>(),
        "delete": plan.delete.iter().map(|c| json!({"path": c.path, "op": c.op})).collect::<Vec<_>>(),
        "keep": plan.keep.iter().filter(|k| k.reason != bb_update::plan::KeepReason::UpToDate)
            .map(|k| json!({"path": k.path, "reason": k.reason})).collect::<Vec<_>>(),
        "downloadBytes": plan.download_bytes, "seedBytes": plan.seed_bytes,
        "spaceNeeded": plan.space_needed, "spaceFree": plan.space_free, "warnings": plan.warnings,
    }))
}

#[tauri::command]
pub fn engine_update(app: AppHandle, profile: Option<String>) -> Result<(), CmdError> {
    let p = resolve_profile(&settings_of(&app), profile);
    start_op(app, "update", p, vec![])
}

/// Repair dialog options: `restoreToggles` (default true) puts back patches / DLLs renamed to `.DISABLED`
/// (the graphics settings' own toggles always stay as set); `restoreUserEditable` (default false) also resets
/// user-editable files such as dxvk.conf.
#[tauri::command]
pub fn engine_repair(
    app: AppHandle,
    profile: Option<String>,
    restore_toggles: Option<bool>,
    restore_user_editable: Option<bool>,
) -> Result<(), CmdError> {
    let p = resolve_profile(&settings_of(&app), profile);
    let opts = RepairOpts {
        restore_toggles: restore_toggles.unwrap_or(true),
        restore_user_editable: restore_user_editable.unwrap_or(false),
    };
    start_op_with(app, "repair", p, vec![], opts)
}

#[tauri::command]
pub fn engine_pause(app: AppHandle) -> Result<(), CmdError> {
    let sh = app.state::<Shell>();
    let op = sh.op.lock().expect("op").clone();
    match op {
        Some(o) if o.phase == "downloading" || o.phase == "checking" => {
            sh.cancel
                .lock()
                .expect("cancel")
                .store(true, Ordering::Relaxed);
            Ok(())
        }
        Some(o) => Err(CmdError::new(
            "not_pausable",
            format!("cannot pause while {}", o.phase),
        )),
        None => Err(CmdError::new("idle", "nothing to pause")),
    }
}

#[tauri::command]
pub fn engine_resume(app: AppHandle) -> Result<(), CmdError> {
    let r = app.state::<Shell>().resumable.lock().expect("res").clone();
    match r {
        Some((kind, profile)) => start_op(app, &kind, profile, vec![]),
        None => Err(CmdError::new("idle", "nothing to resume")),
    }
}

/// Live bandwidth change (KiB/s, 0 = unlimited) without touching settings.
#[tauri::command]
pub fn engine_set_bandwidth(app: AppHandle, kbps: u32) -> Result<(), CmdError> {
    if kbps != 0 && kbps < 256 {
        return Err(CmdError::new("invalid_input", "0 or at least 256 KiB/s"));
    }
    app.state::<Shell>()
        .bandwidth
        .store(kbps, Ordering::Relaxed);
    Ok(())
}

#[tauri::command]
pub async fn engine_verify(app: AppHandle, profile: Option<String>) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let profile = resolve_profile(&s, profile);
    let spec = spec_for(&s, &profile)?;
    let sh = app.state::<Shell>();
    let rel = match feed_cfg(&app, &s) {
        Ok(cfg) => sh.engine.fetch_or_cached(&cfg).await.map_err(err)?,
        Err(_) => Release::from_profile(&spec.root, &sh.engine.keys).map_err(err)?,
    };
    let lister = bb_client::foreign::find_mpqcli(sh.launcher_dir.as_deref())
        .map(|m| Arc::new(m) as Arc<dyn bb_client::foreign::MpqLister>);
    let r = service::verify(&spec, &rel, lister).await.map_err(err)?;
    Ok(serde_json::to_value(r).expect("json"))
}

/// Pin the previous release (one-PC rollback, §3.9) and update to it; `unpin` returns to the channel.
#[tauri::command]
pub async fn rollback_previous(app: AppHandle, profile: Option<String>) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let profile = resolve_profile(&s, profile);
    let spec = spec_for(&s, &profile)?;
    let sh = app.state::<Shell>();
    let cur = Release::from_profile(&spec.root, &sh.engine.keys).map_err(err)?;
    let prev = cur.manifest.previous_version.clone().ok_or_else(|| {
        CmdError::new(
            "no_previous",
            format!("release {} has no previous version", cur.manifest.version),
        )
    })?;
    save_patch(&app, json!({"pinnedVersion": prev}))?;
    start_op(app, "update", profile, vec![])?;
    Ok(json!({"pinnedVersion": prev}))
}

#[tauri::command]
pub fn unpin(app: AppHandle) -> Result<(), CmdError> {
    save_patch(&app, json!({"pinnedVersion": null})).map(|_| ())
}

/// "Version history" (§3.9): the channel's current release, then its `previousVersion` chain
/// (each manifest fetched from `releases/<v>/` and signature-checked), newest first. Stops at
/// the first release the feed no longer has (gc) or after `limit` (1-20, default 10).
#[tauri::command]
pub async fn releases_list(app: AppHandle, limit: Option<u32>) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let mut cfg = feed_cfg(&app, &s)?;
    cfg.pinned = None;
    let installed: Option<String> = s.profiles.get(&s.active_profile).and_then(|p| {
        bb_update::state::State::load(&bb_update::state::Meta::new(Path::new(&p.path)))
            .ok()
            .flatten()
            .map(|st| st.version)
    });
    let sh = app.state::<Shell>();
    let head = sh.engine.fetch_or_cached(&cfg).await.map_err(err)?;
    let limit = limit.unwrap_or(10).clamp(1, 20) as usize;
    let mut out = vec![];
    let mut seen = BTreeSet::new();
    let mut cur = Some(head);
    while let Some(r) = cur.take() {
        let m = &r.manifest;
        if !seen.insert(m.version.clone()) {
            break;
        }
        let mut v = release_info(&r);
        v["installed"] = json!(installed.as_deref() == Some(m.version.as_str()));
        out.push(v);
        if out.len() >= limit {
            break;
        }
        if let Some(prev) = m.previous_version.clone() {
            let mut pc = cfg.clone();
            pc.pinned = Some(prev.clone());
            match sh.engine.fetch(&pc).await {
                Ok(p) => cur = Some(p),
                Err(e) => tracing::info!(version = prev, code = e.code, "history ends here"),
            }
        }
    }
    Ok(json!(out))
}

/// Pin any listed release (§3.9 "roll back to version X") and install it now.
#[tauri::command]
pub fn rollback_to(
    app: AppHandle,
    version: String,
    profile: Option<String>,
) -> Result<Value, CmdError> {
    if bb_manifest::parse_version(&version).is_none() {
        return Err(CmdError::new("invalid_input", "not a release version"));
    }
    busy_check(&app)?;
    let s = settings_of(&app);
    let profile = resolve_profile(&s, profile);
    spec_for(&s, &profile)?;
    let old = s.pinned_version.clone();
    save_patch(&app, json!({"pinnedVersion": version}))?;
    if let Err(e) = start_op(app.clone(), "update", profile, vec![]) {
        let _ = save_patch(&app, json!({"pinnedVersion": old}));
        return Err(e);
    }
    Ok(json!({"pinnedVersion": version}))
}

/// Wizard "Review" (§2.2 step 6) for a profile that does not exist yet: what adopting /
/// managing / installing into `path` would take. Read-only: the target folder is not created
/// (no hard-link probe; D-030 copies seeds anyway), the source is only read and hashed.
#[tauri::command]
pub async fn wizard_plan(
    app: AppHandle,
    path: String,
    mode: String,
    source: Option<String>,
    profile: Option<String>,
) -> Result<Value, CmdError> {
    let profile = profile.unwrap_or_else(|| "pristine".into());
    if profile != "pristine" && profile != "hd" {
        return Err(CmdError::new("invalid_input", "profile: pristine | hd"));
    }
    let purpose = match mode.as_str() {
        "adopt" | "full" => "new",
        "in-place" => "in-place",
        _ => {
            return Err(CmdError::new(
                "invalid_input",
                "mode: adopt | in-place | full",
            ));
        }
    };
    let r = wizard_probe_folder(app.clone(), path.clone(), purpose.into())?;
    if r["ok"] != json!(true) {
        return Err(CmdError::new("folder_rejected", r["problems"].to_string()));
    }
    let mut spec = ProfileSpec::new(&profile, Path::new(&path));
    spec.allow_hardlinks = false;
    if mode == "adopt" {
        let src = source.ok_or_else(|| CmdError::new("invalid_input", "adopt needs a source"))?;
        let rs = wizard_probe_folder(app.clone(), src.clone(), "source".into())?;
        if rs["ok"] != json!(true) {
            return Err(CmdError::new("source_rejected", rs["problems"].to_string()));
        }
        spec.seeds = vec![PathBuf::from(src)];
    }
    let s = settings_of(&app);
    spec.siblings = s
        .profiles
        .iter()
        .filter(|(k, _)| k.as_str() != profile)
        .map(|(_, v)| PathBuf::from(&v.path))
        .collect();
    let cfg = feed_cfg(&app, &s)?;
    let sh = app.state::<Shell>();
    let rel = sh.engine.fetch_or_cached(&cfg).await.map_err(err)?;
    let plan = service::check(&spec, &rel, PlanMode::Update)
        .await
        .map_err(err)?;
    let files = plan.add.len() + plan.replace.len();
    Ok(json!({
        "version": rel.manifest.version,
        "files": files,
        "filesFromSource": plan.seed_files,
        "seedBytes": plan.seed_bytes,
        "filesToDownload": plan.objects.len(),
        "downloadBytes": plan.download_bytes,
        "spaceNeeded": plan.space_needed,
        "freeBytes": plan.space_free,
        "copiesFromSource": plan.seed_files > 0,
        "warnings": plan.warnings,
    }))
}

/// Last `lines` (1-500, default 200) entries of today's / the newest launcher log (JSON lines,
/// already redacted when written), oldest first.
#[tauri::command]
pub fn logs_tail(app: AppHandle, lines: Option<u32>) -> Value {
    let dir = app.state::<AppState>().paths.logs_dir();
    let n = lines.unwrap_or(200).clamp(1, 500) as usize;
    let newest = std::fs::read_dir(&dir)
        .into_iter()
        .flatten()
        .flatten()
        .map(|e| e.path())
        .filter(|p| {
            p.file_name()
                .map(|f| f.to_string_lossy())
                .is_some_and(|f| f.starts_with("launcher-") && f.ends_with(".jsonl"))
        })
        .max();
    let Some(file) = newest else {
        return json!([]);
    };
    let text = std::fs::read_to_string(&file).unwrap_or_default();
    let all: Vec<&str> = text.lines().filter(|l| !l.trim().is_empty()).collect();
    let start = all.len().saturating_sub(n);
    json!(
        all[start..]
            .iter()
            .filter_map(|l| serde_json::from_str::<Value>(l).ok())
            .collect::<Vec<_>>()
    )
}

/// Enable / disable optional components (addons) for a profile, then update (§2.10).
#[tauri::command]
pub fn components_set(
    app: AppHandle,
    profile: Option<String>,
    components: Vec<String>,
) -> Result<(), CmdError> {
    let s = settings_of(&app);
    let profile = resolve_profile(&s, profile);
    let mut profiles = s.profiles.clone();
    let p = profiles
        .get_mut(&profile)
        .ok_or_else(|| CmdError::new("no_profile", "unknown profile"))?;
    let set: BTreeSet<String> = components.into_iter().collect();
    p.components = set.into_iter().collect();
    save_patch(&app, json!({"profiles": profiles}))?;
    start_op(app, "update", profile, vec![])
}

#[tauri::command]
pub fn addon_set_apply(
    app: AppHandle,
    profile: Option<String>,
    name: String,
) -> Result<(), CmdError> {
    let s = settings_of(&app);
    let list = s
        .addon_sets
        .get(&name)
        .cloned()
        .ok_or_else(|| CmdError::new("invalid_input", "unknown addon set"))?;
    components_set(app, profile, list)
}

/// Add-on folders a release installed (from `state.json`): lowercase folder → component id.
fn owned_addons(root: &Path) -> bb_client::addons::Owned {
    let st = bb_update::state::State::load(&bb_update::state::Meta::new(root))
        .ok()
        .flatten();
    let mut m = bb_client::addons::Owned::new();
    for (p, f) in st.iter().flat_map(|s| s.files.iter()) {
        if let Some(folder) = bb_manifest::path::addon_folder(p) {
            let e = m.entry(folder.to_ascii_lowercase()).or_insert(None);
            if e.is_none() {
                e.clone_from(&f.component);
            }
        }
    }
    m
}

/// User-installed addons (`Interface\AddOns` folders not owned by the release), read-only.
#[tauri::command]
pub fn addons_user(app: AppHandle, profile: Option<String>) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let spec = spec_for(&s, &resolve_profile(&s, profile))?;
    let out: Vec<Value> = bb_client::addons::scan(&spec.root, &owned_addons(&spec.root))
        .into_iter()
        .filter(|a| !a.managed)
        .map(|a| json!({"folder": a.folder, "title": a.toc.title, "version": a.toc.version, "notes": a.toc.notes}))
        .collect();
    Ok(json!(out))
}

/// The add-on catalog of a profile: every `Interface\AddOns` folder with its `.toc` (feed
/// components marked `managed`), the characters below `WTF\Account` with their AddOns.txt
/// entries, the game's Interface version and whether the game runs from this profile.
#[tauri::command]
pub fn addons_catalog(app: AppHandle, profile: Option<String>) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let spec = spec_for(&s, &resolve_profile(&s, profile))?;
    Ok(json!({
        "interface": bb_client::addons::GAME_INTERFACE,
        "gameRunning": !bb_client::process::running_in(&spec.root).is_empty(),
        "addons": bb_client::addons::scan(&spec.root, &owned_addons(&spec.root)),
        "characters": bb_client::addons::characters(&spec.root),
    }))
}

#[derive(Debug, serde::Deserialize)]
pub struct AddonState {
    folder: String,
    enabled: bool,
}

/// Enable / disable add-ons in AddOns.txt for one character (`ACCOUNT/Realm/Name`) or, without
/// `character`, for every character. Only while the game is not running; `WTF\` is backed up
/// first (same archive as Settings → backup), the backup is returned with the files written.
#[tauri::command]
pub fn addons_enable(
    app: AppHandle,
    profile: Option<String>,
    character: Option<String>,
    changes: Vec<AddonState>,
) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let id = resolve_profile(&s, profile);
    let spec = spec_for(&s, &id)?;
    if changes.is_empty() || changes.len() > 2000 {
        return Err(CmdError::new("invalid_input", "no add-on changes"));
    }
    if !bb_client::process::running_in(&spec.root).is_empty() {
        return Err(CmdError::new("game_running", "close the game first"));
    }
    let changes: Vec<(String, bool)> = changes.into_iter().map(|c| (c.folder, c.enabled)).collect();
    if let Some((bad, _)) = changes
        .iter()
        .find(|(n, _)| !bb_client::addons::valid_folder(n))
    {
        return Err(CmdError::new(
            "invalid_input",
            format!("add-on folder {bad:?}"),
        ));
    }
    let backup = bb_client::wtf::backup(&spec.root, &wtf_backup_dir(&app), &format!("{id}-addons"))
        .map_err(err)?;
    let r =
        bb_client::addons::set_enabled(&spec.root, character.as_deref(), &changes).map_err(err)?;
    tracing::info!(profile = %id, files = r.files.len(), changes = changes.len(), "add-on states written");
    Ok(json!({"backup": backup, "files": r.files}))
}

/// Delete one of the player's own add-ons (Recycle Bin, else moved into `.bronzebeard\`).
/// Refuses release-installed folders and while the game is running.
#[tauri::command]
pub fn addons_delete(
    app: AppHandle,
    profile: Option<String>,
    folder: String,
) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let spec = spec_for(&s, &resolve_profile(&s, profile))?;
    if !bb_client::process::running_in(&spec.root).is_empty() {
        return Err(CmdError::new("game_running", "close the game first"));
    }
    let d = bb_client::addons::delete(&spec.root, &folder, &owned_addons(&spec.root), true)
        .map_err(err)?;
    tracing::info!(folder = %d.folder, recycled = d.recycled, "user add-on deleted");
    Ok(serde_json::to_value(d).expect("json"))
}

// ------------------------------------------------------------------ play

/// P21: ask bb-api for a one-time game login ticket. Any failure is logged by code only and means "no automatic
/// login" (the client then shows its login screen).
async fn launch_ticket_for(
    app: &AppHandle,
    enter_world: bool,
) -> Option<bb_client::autologin::TicketLaunch> {
    crate::account::active_session(app)?;
    match crate::account::authed(app, |c| async move { c.launch_ticket(None).await }).await {
        Ok(t) if bb_client::autologin::valid_account(&t.account) => {
            tracing::info!(account = %t.account, realm = t.realm_id, "one-time login ticket received");
            Some(bb_client::autologin::TicketLaunch::new(
                &t.account,
                t.secret(),
                enter_world,
            ))
        }
        Ok(_) => {
            tracing::warn!("login ticket refused: unexpected account name");
            None
        }
        Err(e) => {
            tracing::warn!(code = %e.code, "no login ticket; the game will show its login screen");
            None
        }
    }
}

/// What the launcher window does after the game started: the one-off `behavior` (the first-Play prompt without
/// "remember my choice") wins over `launchBehavior`.
pub(crate) fn launch_behavior_for(
    setting: &str,
    behavior: Option<&str>,
) -> Result<String, CmdError> {
    match behavior {
        None => Ok(setting.to_string()),
        Some(b @ ("close" | "minimize" | "tray" | "keep-open")) => Ok(b.to_string()),
        Some(_) => Err(CmdError::new(
            "invalid_input",
            "behavior: close | minimize | tray | keep-open",
        )),
    }
}

#[tauri::command]
pub async fn play(
    app: AppHandle,
    profile: Option<String>,
    behavior: Option<String>,
) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let launch_behavior = launch_behavior_for(&s.launch_behavior, behavior.as_deref())?;
    let profile = resolve_profile(&s, profile);
    let spec = spec_for(&s, &profile)?;
    busy_check(&app)?;
    {
        let sh = app.state::<Shell>();
        if sh.game.lock().expect("game").is_some() {
            return Err(CmdError::new("game_running", "the game is already running"));
        }
    }
    // step 2: fast check + update first (online only)
    let mut updated = false;
    if s.auto_check_updates
        && let Ok(cfg) = feed_cfg(&app, &s)
    {
        let sh = app.state::<Shell>();
        match sh.engine.fetch(&cfg).await {
            Ok(rel) => {
                let plan = service::check(&spec, &rel, PlanMode::Update)
                    .await
                    .map_err(err)?;
                if plan.needs_update {
                    start_op(app.clone(), "update", profile.clone(), vec![])?;
                    // wait for the op to finish
                    loop {
                        tokio::time::sleep(Duration::from_millis(250)).await;
                        if app.state::<Shell>().op.lock().expect("op").is_none() {
                            break;
                        }
                    }
                    let again = service::check(&spec, &rel, PlanMode::Update)
                        .await
                        .map_err(err)?;
                    if again.needs_update {
                        return Err(CmdError::new(
                            "update_failed",
                            "the update did not finish; see the error and retry",
                        ));
                    }
                    updated = true;
                    if !s.auto_launch_after_update {
                        return Ok(json!({"updated": true, "launched": false}));
                    }
                }
            }
            Err(e) => tracing::warn!(
                "update check before Play failed ({}); playing offline",
                e.code
            ),
        }
    }
    let host = service::resolve_realm_host(
        s.realm_endpoint_override.as_deref(),
        &["127.0.0.1".to_string()],
    )
    .await;
    // P21: one-time login ticket for the signed-in account (no session / API down / feature off → None, and the
    // client shows its normal login screen).
    let launch_ticket = if s.auto_login {
        launch_ticket_for(&app, s.auto_enter_world).await
    } else {
        None
    };
    let account_name = match &launch_ticket {
        Some(t) => Some(t.account.clone()),
        None => (s.prefill_account_name && !s.last_account_name.is_empty())
            .then(|| s.last_account_name.clone()),
    };
    let ticket_used = launch_ticket.is_some();
    let o = LaunchOptions {
        realm_host: host,
        ascension_hd_patches: s.ascension_hd_patches,
        clear_cache_on_launch: s.clear_cache_on_launch,
        fix_config_realmlist: s.fix_config_realmlist,
        account_name,
        launch_ticket,
        extra_args: s.extra_launch_args.clone(),
        window_mode: s.launch_window_mode.clone(),
        resolution: s.launch_resolution.clone(),
        wine: wine_settings(&app, &s),
        game_exe: s.profiles.get(&profile).and_then(|p| p.game_exe),
    };
    let spec2 = spec.clone();
    let res = tokio::task::spawn_blocking(move || service::play(&spec2, &o))
        .await
        .map_err(|e| CmdError::new("internal", e.to_string()))?;
    let (handle, steps) = match res {
        Ok(x) => x,
        Err((steps, step, e)) => {
            tracing::warn!(step, code = e.code, done = ?steps, "play failed: {}", e.message);
            return Err(CmdError::new(e.code, format!("{step}: {}", e.message)));
        }
    };
    let pid = handle.pid;
    tracing::info!(pid, profile, auto_login = ticket_used, "game started");
    if ticket_used {
        // Remove the ticket line once the client has loaded its glue (at the latest after 60 s).
        let root = spec.root.clone();
        let spawned = std::time::SystemTime::now() - Duration::from_secs(1);
        std::thread::spawn(move || {
            let (why, r) = bb_client::autologin::wait_and_scrub(
                &root,
                spawned,
                bb_client::autologin::SCRUB_DEADLINE,
                || bb_client::process::game_alive(&root, pid),
            );
            match r {
                Ok(removed) => {
                    tracing::info!(pid, reason = ?why, removed, "login ticket removed from Config.wtf")
                }
                Err(e) => tracing::warn!(
                    pid,
                    code = e.code,
                    "removing the login ticket failed: {}",
                    e.message
                ),
            }
        });
    }
    let session_start = crate::qol::session_started(&app, &profile);
    let sh = app.state::<Shell>();
    *sh.game.lock().expect("game") = Some(GameInfo {
        profile: profile.clone(),
        pid,
        started_ms: sh.ms(),
        started_unix_ms: session_start,
    });
    if s.bandwidth_limit_while_playing_kbps > 0 {
        sh.bandwidth
            .store(s.bandwidth_limit_while_playing_kbps, Ordering::Relaxed);
    }
    let _ = app.emit(
        "game-state",
        json!({"state": "running", "pid": pid, "profile": profile}),
    );
    // step 8: watch on a worker thread
    let app2 = app.clone();
    let exit_root = spec.root.clone();
    let normal_bw = s.bandwidth_limit_kbps;
    std::thread::spawn(move || {
        let exit = handle.wait();
        tracing::info!(pid = exit.pid, code = ?exit.exit_code, crashed = exit.crashed, "game exited");
        // The client saves its CVars on exit; an old client patch without the glue would save the ticket back.
        if let Ok(true) = bb_client::autologin::scrub(&exit_root) {
            tracing::info!(
                pid = exit.pid,
                "login ticket removed from Config.wtf after exit"
            );
        }
        let sh = app2.state::<Shell>();
        *sh.game.lock().expect("game") = None;
        sh.bandwidth.store(normal_bw, Ordering::Relaxed);
        *sh.last_exit.lock().expect("exit") = Some(exit.clone());
        crate::qol::session_ended(&app2, session_start, exit.crashed);
        let _ = app2.emit("game-state", json!({"state": "exited", "exit": exit}));
        if exit.crashed {
            let _ = app2.emit("notice", json!({"kind": "crash", "exit": exit}));
        }
        if settings_of(&app2).return_on_game_exit
            && let Some(w) = app2.get_webview_window("main")
        {
            let _ = w.show();
            let _ = w.unminimize();
            let _ = w.set_focus();
        }
    });
    // step 9: launcher behaviour
    if let Some(w) = app.get_webview_window("main") {
        match launch_behavior.as_str() {
            "minimize" => {
                let _ = w.minimize();
            }
            "tray" => {
                let _ = w.hide();
            }
            "close" => {
                let a = app.clone();
                tauri::async_runtime::spawn(async move {
                    tokio::time::sleep(Duration::from_millis(250)).await;
                    a.exit(0);
                });
            }
            _ => {}
        }
    }
    Ok(json!({"updated": updated, "launched": true, "pid": pid, "steps": steps}))
}

// ------------------------------------------------------------------ maintenance

#[tauri::command]
pub fn cache_clear(app: AppHandle, profile: Option<String>) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let spec = spec_for(&s, &resolve_profile(&s, profile))?;
    if !bb_client::process::running_in(&spec.root).is_empty() {
        return Err(CmdError::new("game_running", "close the game first"));
    }
    Ok(serde_json::to_value(bb_client::cache::clear(&spec.root).map_err(err)?).expect("json"))
}

#[tauri::command]
pub fn foreign_scan(app: AppHandle, profile: Option<String>) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let spec = spec_for(&s, &resolve_profile(&s, profile))?;
    let sh = app.state::<Shell>();
    let rel = Release::from_profile(&spec.root, &sh.engine.keys).map_err(err)?;
    let known = service::known_paths(&rel.manifest, &spec);
    let lister = bb_client::foreign::find_mpqcli(sh.launcher_dir.as_deref());
    let r = bb_client::foreign::scan(
        &spec.root,
        &known,
        lister
            .as_ref()
            .map(|l| l as &dyn bb_client::foreign::MpqLister),
    )
    .map_err(err)?;
    Ok(serde_json::to_value(r).expect("json"))
}

#[tauri::command]
pub fn foreign_disable(
    app: AppHandle,
    profile: Option<String>,
    path: String,
) -> Result<String, CmdError> {
    let s = settings_of(&app);
    let spec = spec_for(&s, &resolve_profile(&s, profile))?;
    let sh = app.state::<Shell>();
    let rel = Release::from_profile(&spec.root, &sh.engine.keys).map_err(err)?;
    let known = service::known_paths(&rel.manifest, &spec);
    bb_client::foreign::disable(&spec.root, &path, &known).map_err(err)
}

fn wtf_backup_dir(app: &AppHandle) -> PathBuf {
    app.state::<AppState>().paths.local_dir.join("wtf-backups")
}

#[tauri::command]
pub fn wtf_backup(app: AppHandle, profile: Option<String>) -> Result<Value, CmdError> {
    let s = settings_of(&app);
    let id = resolve_profile(&s, profile);
    let spec = spec_for(&s, &id)?;
    let b = bb_client::wtf::backup(&spec.root, &wtf_backup_dir(&app), &id).map_err(err)?;
    Ok(serde_json::to_value(b).expect("json"))
}

#[tauri::command]
pub fn wtf_backups_list(app: AppHandle) -> Value {
    let mut v: Vec<Value> = std::fs::read_dir(wtf_backup_dir(&app))
        .into_iter()
        .flatten()
        .flatten()
        .filter(|e| e.file_name().to_string_lossy().ends_with(".zip"))
        .map(|e| json!({"name": e.file_name().to_string_lossy(), "bytes": e.metadata().map(|m| m.len()).unwrap_or(0)}))
        .collect();
    v.sort_by(|a, b| b["name"].as_str().cmp(&a["name"].as_str()));
    json!(v)
}

/// Restore by archive *name* from the backup folder (no arbitrary paths from the UI).
#[tauri::command]
pub fn wtf_restore(
    app: AppHandle,
    profile: Option<String>,
    name: String,
) -> Result<String, CmdError> {
    if name.contains(['/', '\\']) || !name.ends_with(".zip") || name.starts_with('.') {
        return Err(CmdError::new("invalid_input", "backup name"));
    }
    let s = settings_of(&app);
    let spec = spec_for(&s, &resolve_profile(&s, profile))?;
    if !bb_client::process::running_in(&spec.root).is_empty() {
        return Err(CmdError::new("game_running", "close the game first"));
    }
    let aside =
        bb_client::wtf::restore(&spec.root, &wtf_backup_dir(&app).join(&name)).map_err(err)?;
    Ok(aside.display().to_string())
}

// ------------------------------------------------------------------ system

#[tauri::command]
pub fn autostart_set(app: AppHandle, enabled: bool, minimized: bool) -> Result<(), CmdError> {
    let exe = std::env::current_exe().map_err(|e| CmdError::new("io", e.to_string()))?;
    bb_client::system::autostart_set(enabled, &exe, minimized).map_err(err)?;
    save_patch(
        &app,
        json!({"startWithWindows": enabled, "startMinimized": minimized}),
    )
    .map(|_| ())
}

#[tauri::command]
pub fn autostart_get() -> Option<String> {
    bb_client::system::autostart_get()
}

/// Linux / non-Windows: the Wine runner settings Play uses (`winePrefix` "" = the managed prefix). Windows: None.
pub(crate) fn wine_settings(
    app: &AppHandle,
    s: &crate::settings::Settings,
) -> Option<bb_client::wine::WineSettings> {
    if cfg!(windows) {
        return None;
    }
    let prefix = if s.wine_prefix.is_empty() {
        app.state::<AppState>().paths.wine_prefix_dir()
    } else {
        PathBuf::from(&s.wine_prefix)
    };
    Some(bb_client::wine::WineSettings {
        runner: s.wine_runner.clone(),
        command: s.wine_command.clone(),
        prefix,
        dxvk_hud_off: s.wine_dxvk_hud_off,
    })
}

/// Settings → Game → Linux: what is installed and what Play would use with the stored settings.
/// `{supported, detected: [{kind, program, preArgs}], chosen | null, error: {code, message} | null, defaultPrefix}`.
#[tauri::command]
pub fn wine_status(app: AppHandle) -> Value {
    let s = settings_of(&app);
    let default_prefix = app.state::<AppState>().paths.wine_prefix_dir();
    let Some(ws) = wine_settings(&app, &s) else {
        return json!({"supported": false, "detected": [], "chosen": null, "error": null,
            "defaultPrefix": default_prefix});
    };
    let env = bb_client::wine::DetectEnv::from_env();
    let (chosen, error) = match bb_client::wine::resolve(&ws, &env) {
        Ok(r) => (json!(r), Value::Null),
        Err(e) => (Value::Null, json!({"code": e.code, "message": e.message})),
    };
    json!({
        "supported": true,
        "detected": bb_client::wine::detect(&env),
        "chosen": chosen,
        "error": error,
        "defaultPrefix": default_prefix,
        "prefix": ws.prefix,
    })
}

#[tauri::command]
pub fn system_info() -> Value {
    serde_json::to_value(bb_client::system::info()).expect("json")
}

/// Fallback realm status (no API until P16.5): TCP probe of auth 3724 / world 8085.
#[tauri::command]
pub async fn realm_status(app: AppHandle) -> Value {
    let s = settings_of(&app);
    let host = s
        .realm_endpoint_override
        .clone()
        .unwrap_or_else(|| "127.0.0.1".into());
    let st = service::probe_realm(&host).await;
    json!({"host": host, "status": st, "source": "tcp-probe"})
}

fn diag_input(app: &AppHandle) -> bb_client::diag::DiagInput {
    let st = app.state::<AppState>();
    let s = settings_of(app);
    let mut facts = vec![
        (
            "launcher".to_string(),
            app.package_info().version.to_string(),
        ),
        ("feed".to_string(), s.feed_url.clone()),
        ("channel".to_string(), s.channel.clone()),
        (
            "pinnedVersion".to_string(),
            format!("{:?}", s.pinned_version),
        ),
        (
            "tokenStored".to_string(),
            token_load(app).is_some().to_string(),
        ),
    ];
    if let Some(e) = &*app.state::<Shell>().last_exit.lock().expect("exit") {
        facts.push(("lastGameExit".into(), format!("{e:?}")));
    }
    bb_client::diag::DiagInput {
        log_dir: st.paths.logs_dir(),
        settings_json: serde_json::to_string_pretty(&settings::to_value(&s)).unwrap_or_default(),
        profiles: s
            .profiles
            .iter()
            .map(|(id, p)| bb_client::diag::DiagProfile {
                id: id.clone(),
                root: PathBuf::from(&p.path),
            })
            .collect(),
        facts,
    }
}

#[tauri::command]
pub fn diagnostics_preview(app: AppHandle) -> Value {
    json!(bb_client::diag::preview(&diag_input(&app)))
}

#[tauri::command]
pub fn diagnostics_summary(app: AppHandle) -> String {
    bb_client::diag::summary_text(&diag_input(&app))
}

/// The diagnostics summary as the JSON object a bug report carries: `{format, lines}` with the same (redacted) lines
/// as "Copy summary". Nothing else from the diagnostics zip (logs, settings, profile files, dumps) is ever included.
pub(crate) fn diagnostics_summary_json(app: &AppHandle) -> Value {
    summary_json(&bb_client::diag::summary_text(&diag_input(app)))
}

pub(crate) fn summary_json(text: &str) -> Value {
    let lines: Vec<String> = bb_client::diag::redact(text)
        .lines()
        .take(10)
        .map(|l| l.chars().take(300).collect())
        .collect();
    json!({"format": "atherion-summary-1", "lines": lines})
}

#[tauri::command]
pub fn diagnostics_export(app: AppHandle) -> Result<String, CmdError> {
    let desktop = std::env::var_os("USERPROFILE")
        .or_else(|| std::env::var_os("HOME"))
        .map(|u| PathBuf::from(u).join("Desktop"))
        .filter(|d| d.is_dir())
        .unwrap_or_else(|| app.state::<AppState>().paths.local_dir.clone());
    let p = bb_client::diag::export(&diag_input(&app), &desktop).map_err(err)?;
    tracing::info!(path = %p.display(), "diagnostics exported");
    Ok(p.display().to_string())
}

/// Open a known folder in Explorer: `profile`, `addons`, `screenshots`, `wtf`, `logs`
/// (launcher logs), `wtf-backups`.
#[tauri::command]
pub fn open_folder(app: AppHandle, kind: String, profile: Option<String>) -> Result<(), CmdError> {
    use tauri_plugin_opener::OpenerExt;
    let st = app.state::<AppState>();
    let s = settings_of(&app);
    let dir = match kind.as_str() {
        "logs" => st.paths.logs_dir(),
        "wtf-backups" => wtf_backup_dir(&app),
        k => {
            let spec = spec_for(&s, &resolve_profile(&s, profile))?;
            match k {
                "profile" => spec.root,
                "addons" => spec.root.join("Interface").join("AddOns"),
                "screenshots" => spec.root.join("Screenshots"),
                "wtf" => spec.root.join("WTF"),
                _ => return Err(CmdError::new("invalid_input", "unknown folder kind")),
            }
        }
    };
    std::fs::create_dir_all(&dir).map_err(|e| CmdError::new("io", e.to_string()))?;
    app.opener()
        .open_path(dir.display().to_string(), None::<&str>)
        .map_err(|e| CmdError::new("open_failed", e.to_string()))
}

// ------------------------------------------------------------------ background scheduler

/// Every `checkIntervalMinutes`: check the active profile; if an update exists, notify, and
/// download it in the background when inside the update window and the game is not running.
/// A scheduled release (§3.13) is pre-downloaded when `autoPredownload` allows, and the loop wakes at its
/// `goLive`, so a fully pre-downloaded release (nothing left to download) is applied right away, outside
/// the update window too.
pub fn start_scheduler(app: AppHandle) {
    tauri::async_runtime::spawn(async move {
        tokio::time::sleep(Duration::from_secs(5)).await;
        loop {
            let s = settings_of(&app);
            let mut checked = None;
            if s.auto_check_updates
                && !s.feed_url.is_empty()
                && s.profiles.contains_key(&s.active_profile)
                && let Ok(v) = engine_check(app.clone(), None, None).await
            {
                let hour = bb_client::system::local_hour();
                if v["needsUpdate"] == json!(true) {
                    let _ = app.emit(
                        "notice",
                        json!({"kind": "update-available", "release": v["release"]}),
                    );
                    let sh = app.state::<Shell>();
                    let idle = sh.op.lock().expect("op").is_none()
                        && sh.game.lock().expect("game").is_none();
                    // pre-downloaded: nothing to fetch, so the window (a download rule) does not apply
                    let staged = v["downloadBytes"] == json!(0);
                    if idle && s.background_downloads && (staged || s.update_window.allows(hour)) {
                        let _ = start_op(app.clone(), "update", s.active_profile.clone(), vec![]);
                    } else if idle && s.background_downloads {
                        let _ = app.emit(
                            "notice",
                            json!({"kind": "update-scheduled", "window": s.update_window}),
                        );
                    }
                } else {
                    crate::predownload::scheduler_step(&app, &v, hour);
                }
                checked = Some(v);
            }
            let interval = Duration::from_secs(s.check_interval_minutes.max(15) as u64 * 60);
            tokio::time::sleep(crate::predownload::next_wake(
                checked.as_ref(),
                interval,
                time::OffsetDateTime::now_utc(),
            ))
            .await;
        }
    });
}

// ------------------------------------------------------------------ tray

/// The native tray menu, top to bottom (`id`, label). `-` = separator. The UI previews it via
/// `tray_menu`; "Profile" is a submenu with the two profiles.
pub const TRAY_MENU: [(&str, &str); 7] = [
    ("play", "Play Atherion"),
    ("profile", "Profile"),
    ("pause", "Pause / resume updates"),
    ("check", "Check for updates"),
    ("show", "Open launcher"),
    ("-", ""),
    ("quit", "Quit"),
];

#[tauri::command]
pub fn tray_menu() -> Vec<String> {
    TRAY_MENU
        .iter()
        .filter(|(id, _)| !id.is_empty() && *id != "-")
        .map(|(id, l)| {
            if *id == "profile" {
                format!("{l} ▸ Standard | Ultra-HD")
            } else {
                l.to_string()
            }
        })
        .collect()
}

/// Tray "Profile ▸ …": switch the active profile when idle; the UI follows via `settings-changed`.
fn tray_switch_profile(app: &AppHandle, profile: &str) {
    let sh = app.state::<Shell>();
    if sh.op.lock().expect("op").is_some() || sh.game.lock().expect("game").is_some() {
        let _ = app.emit(
            "notice",
            json!({"kind": "play-failed", "error": CmdError::new("busy", "wait until the update or the game has finished")}),
        );
        return;
    }
    if !settings_of(app).profiles.contains_key(profile) {
        let _ = app.emit(
            "notice",
            json!({"kind": "play-failed", "error": CmdError::new("no_profile", format!("profile {profile} is not set up"))}),
        );
        return;
    }
    if let Ok(s) = save_patch(app, json!({"activeProfile": profile})) {
        let _ = app.emit("settings-changed", settings::to_value(&s));
    }
}

/// Tray "Pause / resume updates" (a running pre-download pauses too).
fn tray_pause_resume(app: &AppHandle) {
    if crate::predownload::stop(app, "paused") {
        return;
    }
    let running = app.state::<Shell>().op.lock().expect("op").is_some();
    let r = if running {
        engine_pause(app.clone())
    } else {
        engine_resume(app.clone())
    };
    if let Err(e) = r {
        tracing::info!(code = e.code, "tray pause/resume: {}", e.message);
    }
}

pub fn build_tray(app: &tauri::App) -> tauri::Result<()> {
    use tauri::menu::{Menu, MenuItem, PredefinedMenuItem, Submenu};
    use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
    fn label(id: &str) -> &'static str {
        TRAY_MENU
            .iter()
            .find(|(i, _)| *i == id)
            .map(|(_, l)| *l)
            .unwrap_or("?")
    }
    let play_i = MenuItem::with_id(app, "play", label("play"), true, None::<&str>)?;
    let std_i = MenuItem::with_id(app, "profile:pristine", "Standard", true, None::<&str>)?;
    let hd_i = MenuItem::with_id(app, "profile:hd", "Ultra-HD", true, None::<&str>)?;
    let prof_m = Submenu::with_items(app, label("profile"), true, &[&std_i, &hd_i])?;
    let pause_i = MenuItem::with_id(app, "pause", label("pause"), true, None::<&str>)?;
    let check_i = MenuItem::with_id(app, "check", label("check"), true, None::<&str>)?;
    let show_i = MenuItem::with_id(app, "show", label("show"), true, None::<&str>)?;
    let sep = PredefinedMenuItem::separator(app)?;
    let quit_i = MenuItem::with_id(app, "quit", label("quit"), true, None::<&str>)?;
    let menu = Menu::with_items(
        app,
        &[&play_i, &prof_m, &pause_i, &check_i, &show_i, &sep, &quit_i],
    )?;
    let mut b = TrayIconBuilder::with_id("main")
        .tooltip("Atherion")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, ev| match ev.id.as_ref() {
            "profile:pristine" => tray_switch_profile(app, "pristine"),
            "profile:hd" => tray_switch_profile(app, "hd"),
            "pause" => tray_pause_resume(app),
            "play" => {
                let a = app.clone();
                tauri::async_runtime::spawn(async move {
                    if let Err(e) = play(a.clone(), None, None).await {
                        let _ = a.emit("notice", json!({"kind": "play-failed", "error": e}));
                    }
                });
            }
            "show" => show_main(app),
            "check" => {
                let a = app.clone();
                tauri::async_runtime::spawn(async move {
                    let r = engine_check(a.clone(), None, None).await;
                    let _ = a.emit("notice", json!({"kind": "check", "result": r.ok()}));
                });
            }
            "quit" => crate::quit(app),
            _ => {}
        })
        .on_tray_icon_event(|tray, ev| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = ev
            {
                show_main(tray.app_handle());
            }
        });
    if let Some(icon) = app.default_window_icon() {
        b = b.icon(icon.clone());
    }
    b.build(app)?;
    Ok(())
}

pub fn show_main(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn bug_report_summary_is_redacted_and_bounded() {
        let mut text = String::from(
            "Atherion diagnostics 2026
feed: Authorization: Bearer sekret-123 x
",
        );
        for i in 0..20 {
            text.push_str(&format!(
                "line {i}: {}
",
                "y".repeat(400)
            ));
        }
        let v = super::summary_json(&text);
        let lines = v["lines"].as_array().unwrap();
        assert_eq!(v["format"], "atherion-summary-1");
        assert_eq!(lines.len(), 10);
        assert!(
            lines
                .iter()
                .all(|l| l.as_str().unwrap().chars().count() <= 300)
        );
        let s = v.to_string();
        assert!(!s.contains("sekret-123") && s.contains("[redacted]"), "{s}");
        assert!(s.len() < 32 * 1024, "fits bb-api's 32 KiB limit");
    }

    #[test]
    fn tray_menu_preview_matches_native_menu() {
        let m = super::tray_menu();
        assert_eq!(m.first().map(String::as_str), Some("Play Atherion"));
        assert_eq!(m.last().map(String::as_str), Some("Quit"));
        assert!(m.iter().any(|l| l.starts_with("Profile ▸")));
        assert_eq!(m.len(), super::TRAY_MENU.len() - 1, "separator not listed");
    }

    #[test]
    fn one_off_launch_behavior_wins_over_the_setting() {
        assert_eq!(
            super::launch_behavior_for("minimize", None).unwrap(),
            "minimize"
        );
        assert_eq!(
            super::launch_behavior_for("minimize", Some("tray")).unwrap(),
            "tray"
        );
        assert_eq!(
            super::launch_behavior_for("tray", Some("keep-open")).unwrap(),
            "keep-open"
        );
        assert!(super::launch_behavior_for("minimize", Some("explode")).is_err());
    }

    #[test]
    fn device_token_rule() {
        assert!(super::token_ok("TESTtokenTESTtokenTESTtokenTESTtoken-_.~"));
        assert!(!super::token_ok("short"));
        assert!(!super::token_ok(&"x".repeat(31)));
        assert!(!super::token_ok(&format!("{} ", "x".repeat(40))));
    }
}
