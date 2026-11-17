//! Pre-download of a scheduled release in the shell (LAUNCHER.md §3.13): the background op, its commands
//! and the scheduler's part. The engine work is `bb_client::service::predownload`; this module only holds
//! state, reads settings and emits events.
//!
//! The pre-download runs in its own slot (`Shell::predl`), not in the update slot: it never touches the
//! game folder, so Play stays available while it runs (the shared bandwidth limit, including "limit while
//! playing", applies). Any update / repair / install pauses it first (one writer in `downloads/`) and resumes
//! it when done. Events: `predownload-progress` (download progress), `predownload-state`
//! (`started` / `finished` / `paused` / `failed`).

use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use bb_client::service::{self, Fetched, Transfer};
use serde_json::{Value, json};
use tauri::{AppHandle, Emitter, Manager};

use crate::commands::CmdError;
use crate::engine::{OpInfo, Shell, err, feed_cfg, resolve_profile, settings_of, spec_for};

/// Why the last pre-download stopped (UI: "Paused" / error line; scheduler: resume or not).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Stopped {
    pub profile: String,
    /// `paused` (by the player), `update` (an update needed `downloads/`), or an error code.
    pub reason: String,
    pub message: String,
}

fn emit_state(app: &AppHandle, v: Value) {
    let _ = app.emit("predownload-state", v);
}

/// `engine_check`'s `scheduled` object for a profile: the upcoming release and how much of it is here.
pub(crate) async fn status_json(app: &AppHandle, profile: &str, f: &Fetched) -> Value {
    let Some(up) = &f.upcoming else {
        return Value::Null;
    };
    let s = settings_of(app);
    let Ok(spec) = spec_for(&s, profile) else {
        return Value::Null;
    };
    let st = match service::predownload_status(&spec, up).await {
        Ok(st) => st,
        Err(e) => {
            tracing::info!(code = e.code, "pre-download status: {}", e.message);
            return Value::Null;
        }
    };
    let sh = app.state::<Shell>();
    let running = sh
        .predl
        .lock()
        .expect("predl")
        .as_ref()
        .is_some_and(|o| o.profile == profile);
    let stopped = sh
        .predl_stopped
        .lock()
        .expect("predl")
        .clone()
        .filter(|x| x.profile == profile);
    json!({
        "version": st.version, "goLive": st.go_live, "notes": st.notes, "sequence": up.manifest.sequence,
        "bytesTotal": st.bytes_total, "bytesPresent": st.bytes_present, "complete": st.complete,
        "running": running,
        "stopped": stopped.map(|x| json!({"reason": x.reason, "message": x.message})),
        "minimumLauncherVersion": up.manifest.minimum_launcher_version,
    })
}

/// Start (or resume) pre-downloading the scheduled release for `profile` in the background.
/// `user`: started by the player (clears a player pause); the scheduler passes false.
pub(crate) fn start(app: AppHandle, profile: String, user: bool) -> Result<(), CmdError> {
    let s = settings_of(&app);
    let spec = spec_for(&s, &profile)?;
    let cfg = feed_cfg(&app, &s)?;
    {
        let sh = app.state::<Shell>();
        if let Some(o) = &*sh.op.lock().expect("op") {
            return Err(CmdError::new("busy", format!("{} is running", o.kind)));
        }
        let mut slot = sh.predl.lock().expect("predl");
        if slot.is_some() {
            return Ok(());
        }
        let mut stopped = sh.predl_stopped.lock().expect("predl");
        if !user && stopped.as_ref().is_some_and(|x| x.reason == "paused") {
            return Err(CmdError::new("paused", "pre-download paused by the player"));
        }
        *stopped = None;
        *slot = Some(OpInfo {
            kind: "predownload".into(),
            profile: profile.clone(),
            started_ms: sh.epoch.elapsed().as_millis(),
            phase: "checking".into(),
        });
        *sh.predl_cancel.lock().expect("predl") = Arc::new(AtomicBool::new(false));
        *sh.predl_progress.lock().expect("predl") = None;
    }
    emit_state(&app, json!({"event": "started", "profile": profile}));
    tauri::async_runtime::spawn(async move {
        let r = run(&app, &spec, &cfg).await;
        let sh = app.state::<Shell>();
        *sh.predl.lock().expect("predl") = None;
        match r {
            Ok(v) => {
                tracing::info!(profile, "pre-download finished");
                emit_state(
                    &app,
                    json!({"event": "finished", "profile": profile, "result": v}),
                );
            }
            Err(e) => {
                let mut st = sh.predl_stopped.lock().expect("predl");
                // a pause asked for by an update keeps its reason
                let reason = match (e.code, st.as_ref()) {
                    ("paused", Some(x)) if x.reason == "update" => "update".to_string(),
                    _ => e.code.to_string(),
                };
                tracing::info!(profile, reason, "pre-download stopped: {}", e.message);
                *st = Some(Stopped {
                    profile: profile.clone(),
                    reason: reason.clone(),
                    message: e.message.clone(),
                });
                drop(st);
                emit_state(
                    &app,
                    json!({"event": if e.code == "paused" { "paused" } else { "failed" }, "profile": profile, "reason": reason, "error": e}),
                );
            }
        }
    });
    Ok(())
}

async fn run(
    app: &AppHandle,
    spec: &bb_client::service::ProfileSpec,
    cfg: &bb_client::service::FeedConfig,
) -> Result<Value, CmdError> {
    let sh = app.state::<Shell>();
    let f = sh.engine.fetch_full(cfg).await.map_err(err)?;
    let up = f.upcoming.ok_or_else(|| {
        CmdError::new(
            "no_predownload",
            "no upcoming release is scheduled on this channel",
        )
    })?;
    if let Some(min) = &up.manifest.minimum_launcher_version {
        let me = app.package_info().version.to_string();
        if bb_manifest::parse_version(&me) < bb_manifest::parse_version(min) {
            return Err(CmdError::new(
                "launcher_update_required",
                format!(
                    "release {} needs launcher {min} (this is {me})",
                    up.manifest.version
                ),
            ));
        }
    }
    let s = settings_of(app);
    let app2 = app.clone();
    let progress: bb_update::download::ProgressFn =
        Arc::new(move |p: &bb_update::download::Progress| {
            let v = serde_json::to_value(p).unwrap_or(Value::Null);
            let shp = app2.state::<Shell>();
            if let Some(o) = shp.predl.lock().expect("predl").as_mut() {
                o.phase = p.phase.to_string();
            }
            *shp.predl_progress.lock().expect("predl") = Some(v.clone());
            let _ = app2.emit("predownload-progress", v);
        });
    // the shared limit: Play's "limit while playing" adjusts it live
    if sh.op.lock().expect("op").is_none() {
        let playing = sh.game.lock().expect("game").is_some();
        sh.bandwidth.store(
            if playing && s.bandwidth_limit_while_playing_kbps > 0 {
                s.bandwidth_limit_while_playing_kbps
            } else {
                s.bandwidth_limit_kbps
            },
            Ordering::Relaxed,
        );
    }
    let t = Transfer {
        parallel: s.max_parallel_downloads as usize,
        bandwidth_kbps: sh.bandwidth.clone(),
        cancel: sh.predl_cancel.lock().expect("predl").clone(),
        progress: Some(progress),
    };
    let out = service::predownload(spec, &up, cfg, &t)
        .await
        .map_err(err)?;
    Ok(json!({
        "version": out.record.version, "goLive": out.record.go_live, "bytes": out.record.bytes,
        "objects": out.record.objects.len(), "download": out.download,
    }))
}

/// Stop a running pre-download (`reason` `paused` = the player; `update` = an update needs `downloads/`).
/// Returns true when one was running.
pub(crate) fn stop(app: &AppHandle, reason: &str) -> bool {
    let sh = app.state::<Shell>();
    let Some(o) = sh.predl.lock().expect("predl").clone() else {
        return false;
    };
    *sh.predl_stopped.lock().expect("predl") = Some(Stopped {
        profile: o.profile,
        reason: reason.into(),
        message: String::new(),
    });
    sh.predl_cancel
        .lock()
        .expect("predl")
        .store(true, Ordering::Relaxed);
    true
}

/// Wait until no pre-download runs (after [`stop`]); `limit` caps the wait.
pub(crate) async fn wait_idle(app: &AppHandle, limit: Duration) {
    let t = std::time::Instant::now();
    while app.state::<Shell>().predl.lock().expect("predl").is_some() && t.elapsed() < limit {
        tokio::time::sleep(Duration::from_millis(100)).await;
    }
}

/// After an update / repair / install: resume a pre-download it interrupted.
pub(crate) fn resume_after_op(app: &AppHandle) {
    let st = app
        .state::<Shell>()
        .predl_stopped
        .lock()
        .expect("predl")
        .clone();
    if let Some(x) = st
        && x.reason == "update"
        && let Err(e) = start(app.clone(), x.profile, false)
    {
        tracing::info!(code = e.code, "pre-download not resumed: {}", e.message);
    }
}

// ------------------------------------------------------------------ commands

/// "Pre-download" / "Resume" on the game page.
#[tauri::command]
pub fn predownload_start(app: AppHandle, profile: Option<String>) -> Result<(), CmdError> {
    let p = resolve_profile(&settings_of(&app), profile);
    start(app, p, true)
}

/// "Pause" on the game page: the `.part` files stay, Resume continues where it stopped.
#[tauri::command]
pub fn predownload_pause(app: AppHandle) -> Result<(), CmdError> {
    if stop(&app, "paused") {
        Ok(())
    } else {
        Err(CmdError::new("idle", "no pre-download is running"))
    }
}

// ------------------------------------------------------------------ scheduler

/// The scheduler's pre-download step for the active profile after a check (`v` = `engine_check`'s
/// result): start it when automatic pre-download is on (and background downloads + update window allow).
pub(crate) fn scheduler_step(app: &AppHandle, v: &Value, hour: u32) {
    let s = settings_of(app);
    let sched = &v["scheduled"];
    if !sched.is_object() || sched["complete"] == json!(true) {
        return;
    }
    if !(s.auto_predownload && s.background_downloads && s.update_window.allows(hour)) {
        return;
    }
    let sh = app.state::<Shell>();
    let idle = sh.op.lock().expect("op").is_none() && sh.predl.lock().expect("predl").is_none();
    if idle && let Err(e) = start(app.clone(), s.active_profile.clone(), false) {
        tracing::info!(
            code = e.code,
            "automatic pre-download not started: {}",
            e.message
        );
    }
}

/// How long the scheduler may sleep: until `goLive` (+ 2 s) of a scheduled release when that is sooner
/// than `interval`, so a pre-downloaded release is applied as soon as it is live.
pub(crate) fn next_wake(
    v: Option<&Value>,
    interval: Duration,
    now: time::OffsetDateTime,
) -> Duration {
    let go = v
        .and_then(|v| v["scheduled"]["goLive"].as_str())
        .and_then(|g| {
            time::OffsetDateTime::parse(g, &time::format_description::well_known::Rfc3339).ok()
        });
    match go {
        Some(g) if g > now => {
            let until = Duration::from_secs((g - now).whole_seconds().max(0) as u64 + 2);
            until.min(interval)
        }
        _ => interval,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scheduler_wakes_at_go_live() {
        let now = time::macros::datetime!(2026-11-20 17:00:00 UTC);
        let iv = Duration::from_secs(30 * 60);
        let v = json!({"scheduled": {"goLive": "2026-11-20T17:10:00Z"}});
        assert_eq!(next_wake(Some(&v), iv, now), Duration::from_secs(602));
        let far = json!({"scheduled": {"goLive": "2026-11-21T17:10:00Z"}});
        assert_eq!(next_wake(Some(&far), iv, now), iv);
        let past = json!({"scheduled": {"goLive": "2026-11-20T16:00:00Z"}});
        assert_eq!(next_wake(Some(&past), iv, now), iv);
        assert_eq!(next_wake(Some(&json!({"scheduled": null})), iv, now), iv);
        assert_eq!(next_wake(None, iv, now), iv);
    }
}
