//! Launcher self-update (LAUNCHER.md §2.11) through `tauri-plugin-updater`, driven from Rust only (the UI has no
//! updater permission): `<feedUrl>launcher/<channel>/update.json` (public part of the feed, no token), the installer
//! signed with `bb-updater-2026a` in minisign format (`bb_sign::minisign`, pubkey in tauri.conf.json, checked
//! against `keys/updater-keys.pub.json` by a test). `requireSignedVersion` binds the announced version to the
//! signature; a downgrade is offered only when update.json says `rollback: true` **and** the signed trusted comment
//! says `rollback:true`. Install = quit + passive NSIS update + relaunch, refused while an engine op or the game runs.

use std::sync::Mutex;
use std::time::Duration;

use serde_json::{Value, json};
use tauri::{AppHandle, Emitter, Manager};
use tauri_plugin_updater::{Update, UpdaterExt};

use crate::commands::CmdError;
use crate::engine::{Shell, busy_check, settings_of};
use crate::settings::Settings;

#[derive(Default)]
pub struct SelfUpdate {
    /// Last update found by a check, and its verified bytes once downloaded.
    found: tokio::sync::Mutex<Option<(Update, Option<Vec<u8>>)>>,
    status: Mutex<Value>,
}

/// `<feedUrl>launcher/<channel>/update.json`, or None when no feed is configured.
pub fn endpoint(s: &Settings) -> Option<url::Url> {
    if s.feed_url.is_empty() {
        return None;
    }
    let base = url::Url::parse(&s.feed_url).ok()?;
    base.join(&format!("launcher/{}/update.json", s.channel))
        .ok()
}

/// update.json carries an absolute URL; serve the installer from the feed this PC is configured for
/// (LAN, Tailscale) when it points into `launcher/files/`.
pub fn rebase_download(feed_url: &str, u: &url::Url) -> url::Url {
    let base = match url::Url::parse(feed_url) {
        Ok(b) => b,
        Err(_) => return u.clone(),
    };
    match u.path().find("/launcher/files/") {
        Some(i) => base
            .join(u.path()[i + 1..].trim_start_matches('/'))
            .unwrap_or_else(|_| u.clone()),
        None => u.clone(),
    }
}

/// A downgrade is allowed only as a signed rollback (update.json flag + trusted comment).
pub fn downgrade_allowed(raw: &Value, signature: &str) -> bool {
    raw["rollback"] == json!(true)
        && bb_sign::minisign::trusted_comment_of(signature)
            .is_some_and(|c| bb_sign::minisign::comment_field(&c, "rollback") == Some("true"))
}

fn status_of(app: &AppHandle) -> Value {
    app.state::<SelfUpdate>()
        .status
        .lock()
        .expect("status")
        .clone()
}

fn set_status(app: &AppHandle, v: Value) {
    *app.state::<SelfUpdate>().status.lock().expect("status") = v.clone();
    let _ = app.emit("launcher-update", v);
}

/// The rustls config of a pinned feed (`None` = no `feedCaPin`, the updater's normal roots).
fn pinned_tls(s: &Settings) -> bb_update::Result<Option<bb_update::tlspin::ClientConfig>> {
    s.feed_ca_pin
        .as_deref()
        .map(|p| bb_update::tlspin::CaPin::parse(p).and_then(bb_update::tlspin::client_config))
        .transpose()
}

fn cmd_err(e: impl std::fmt::Display) -> CmdError {
    CmdError::new("launcher_update", e.to_string())
}

/// Check the feed; remembers the update and returns `{available, version, notes, current, rollback, downloaded}`.
pub async fn check(app: &AppHandle) -> Result<Value, CmdError> {
    let s = settings_of(app);
    let current = app.package_info().version.to_string();
    // The feed publishes the Windows NSIS installer only (bb-publish); a Linux build is updated by installing the
    // next AppImage / .deb by hand until the pipeline signs Linux artifacts (docs/systems/LINUX.md).
    if !cfg!(windows) {
        return Ok(
            json!({"available": false, "version": null, "current": current, "downloaded": false, "reason": "unsupported_platform"}),
        );
    }
    let Some(ep) = endpoint(&s) else {
        return Ok(
            json!({"available": false, "version": null, "current": current, "downloaded": false, "reason": "no_feed"}),
        );
    };
    let mut ub = app.updater_builder();
    // feedCaPin (§2.8 / §5): update.json and the installer come from the same feed host
    if let Some(cfg) = pinned_tls(&s).map_err(cmd_err)? {
        ub = ub.configure_client(move |b| b.tls_backend_preconfigured(cfg.clone()));
    }
    // update in place: NSIS otherwise takes the folder from the registry (a portable/scratch install, or a
    // registry entry another install overwrote, would get the update somewhere else). /D= must come last.
    if let Some(dir) = std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| d.to_path_buf()))
    {
        ub = ub.installer_arg(format!("/D={}", dir.display()));
    }
    let up = ub
        .endpoints(vec![ep.clone()])
        .map_err(cmd_err)?
        .timeout(Duration::from_secs(30))
        // newer, or any other version (an older one is filtered below: signed rollback only)
        .version_comparator(|cur, rel| rel.version != cur)
        .build()
        .map_err(cmd_err)?;
    let found = match up.check().await {
        Ok(f) => f,
        // 404 / no update.json on this channel yet: nothing published, not an error
        Err(tauri_plugin_updater::Error::ReleaseNotFound) => {
            tracing::debug!(endpoint = %ep, "no launcher release on this channel");
            None
        }
        Err(e) => return Err(cmd_err(e)),
    };
    let st = app.state::<SelfUpdate>();
    let mut slot = st.found.lock().await;
    let v = match found {
        Some(mut u) => {
            let newer = semver::Version::parse(&u.version)
                .ok()
                .zip(semver::Version::parse(&current).ok())
                .is_some_and(|(a, b)| a > b);
            let rollback = !newer && downgrade_allowed(&u.raw_json, &u.signature);
            if !newer && !rollback {
                tracing::info!(remote = %u.version, "launcher update.json is older and not a signed rollback; ignored");
                *slot = None;
                json!({"available": false, "version": null, "current": current, "downloaded": false})
            } else {
                u.download_url = rebase_download(&s.feed_url, &u.download_url);
                tracing::info!(version = %u.version, rollback, url = %u.download_url, "launcher update available");
                let v = json!({"available": true, "version": u.version, "notes": u.body, "current": current, "rollback": rollback, "downloaded": false});
                *slot = Some((u, None));
                v
            }
        }
        None => {
            *slot = None;
            json!({"available": false, "version": null, "current": current, "downloaded": false})
        }
    };
    drop(slot);
    set_status(app, v.clone());
    Ok(v)
}

/// Download + verify (signature, signed version) into memory; emits `launcher-update` progress.
pub async fn download(app: &AppHandle) -> Result<Value, CmdError> {
    let st = app.state::<SelfUpdate>();
    let mut slot = st.found.lock().await;
    let Some((u, bytes)) = slot.as_mut() else {
        return Err(CmdError::new(
            "no_update",
            "no launcher update found; check first",
        ));
    };
    if bytes.is_none() {
        let app2 = app.clone();
        let mut done: usize = 0;
        let mut last = std::time::Instant::now();
        let b = u
            .download(
                move |n, total| {
                    done += n;
                    if last.elapsed() > Duration::from_millis(250) {
                        last = std::time::Instant::now();
                        let _ = app2.emit(
                            "launcher-update-progress",
                            json!({"bytes": done, "total": total}),
                        );
                    }
                },
                || {},
            )
            .await
            .map_err(cmd_err)?;
        tracing::info!(version = %u.version, bytes = b.len() as u64, "launcher update downloaded and verified");
        *bytes = Some(b);
    }
    let mut v = status_of(app);
    v["downloaded"] = json!(true);
    drop(slot);
    set_status(app, v.clone());
    Ok(v)
}

fn install_blocked(app: &AppHandle) -> Result<(), CmdError> {
    busy_check(app)?;
    if app.state::<Shell>().game.lock().expect("game").is_some() {
        return Err(CmdError::new(
            "game_running",
            "close the game before the launcher updates itself",
        ));
    }
    Ok(())
}

#[tauri::command]
pub async fn launcher_update_check(app: AppHandle) -> Result<Value, CmdError> {
    check(&app).await
}

#[tauri::command]
pub fn launcher_update_status(app: AppHandle) -> Value {
    let v = status_of(&app);
    if v.is_null() {
        json!({"available": false, "version": null, "current": app.package_info().version.to_string(), "downloaded": false})
    } else {
        v
    }
}

/// Download (if needed), then quit and run the signed installer in passive update mode; it relaunches the app.
#[tauri::command]
pub async fn launcher_update_install(app: AppHandle) -> Result<(), CmdError> {
    install_blocked(&app)?;
    download(&app).await?;
    install_blocked(&app)?;
    let st = app.state::<SelfUpdate>();
    let slot = st.found.lock().await;
    let Some((u, Some(bytes))) = slot.as_ref() else {
        return Err(CmdError::new("no_update", "nothing downloaded"));
    };
    // the new version shows these once at its first start (what's new, qol.rs)
    crate::qol::remember_update_notes(&app, &u.version, u.body.as_deref().unwrap_or(""));
    tracing::info!(from = %u.current_version, to = %u.version, "installing launcher update; the app quits and the installer relaunches it");
    // exits the process after starting the installer
    u.install(bytes).map_err(cmd_err)
}

/// Check at start (after 5 s, with the engine scheduler) and every `checkIntervalMinutes`; with
/// `autoUpdateLauncher` + `backgroundDownloads` the installer is downloaded ahead of time.
pub fn start_scheduler(app: AppHandle) {
    tauri::async_runtime::spawn(async move {
        tokio::time::sleep(Duration::from_secs(5)).await;
        loop {
            let s = settings_of(&app);
            if s.auto_update_launcher && !s.feed_url.is_empty() {
                match check(&app).await {
                    Ok(v) if v["available"] == json!(true) && s.background_downloads => {
                        if let Err(e) = download(&app).await {
                            tracing::warn!(error = %e.message, "launcher update download failed");
                        }
                    }
                    Ok(_) => {}
                    Err(e) => tracing::warn!(error = %e.message, "launcher update check failed"),
                }
            }
            tokio::time::sleep(Duration::from_secs(
                s.check_interval_minutes.max(15) as u64 * 60,
            ))
            .await;
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tauri_conf_pubkey_is_the_pinned_updater_key() {
        let conf: Value = serde_json::from_str(include_str!("../tauri.conf.json")).unwrap();
        let pinned: bb_sign::PublicKeyFile =
            serde_json::from_str(include_str!("../../keys/updater-keys.pub.json")).unwrap();
        assert_eq!(pinned.keys[0].key_id, "bb-updater-2026a");
        use base64::Engine as _;
        let raw = base64::engine::general_purpose::STANDARD
            .decode(&pinned.keys[0].public_key)
            .unwrap();
        let vk =
            bb_sign::ed25519_dalek::VerifyingKey::from_bytes(&raw.try_into().unwrap()).unwrap();
        let u = &conf["plugins"]["updater"];
        assert_eq!(u["pubkey"], bb_sign::minisign::tauri_pubkey(&vk));
        assert_eq!(u["requireSignedVersion"], true, "signed version binding on");
        assert_eq!(u["windows"]["installMode"], "passive");
    }

    #[test]
    fn feed_ca_pin_reaches_the_updater_client() {
        let mut s = Settings::defaults(&crate::settings::Defaults::default());
        assert!(
            pinned_tls(&s).unwrap().is_none(),
            "no pin: updater keeps its normal roots"
        );
        s.feed_ca_pin = Some("ab".repeat(32));
        let cfg = pinned_tls(&s).unwrap().expect("pinned config");
        assert_eq!(
            cfg.alpn_protocols,
            vec![b"h2".to_vec(), b"http/1.1".to_vec()]
        );
        s.feed_ca_pin = Some("not-a-pin".into());
        assert!(
            pinned_tls(&s).is_err(),
            "a malformed pin is refused, never ignored"
        );
    }

    #[test]
    fn endpoint_and_rebase() {
        let mut s = Settings::defaults(&crate::settings::Defaults::default());
        assert!(endpoint(&s).is_none());
        s.feed_url = "http://127.0.0.1:8380/".into();
        s.channel = "test".into();
        assert_eq!(
            endpoint(&s).unwrap().as_str(),
            "http://127.0.0.1:8380/launcher/test/update.json"
        );
        let u =
            url::Url::parse("http://127.0.0.1:8380/launcher/files/A_0.3.1_x64-setup.exe").unwrap();
        assert_eq!(
            rebase_download("https://bb.tailnet.ts.net/", &u).as_str(),
            "https://bb.tailnet.ts.net/launcher/files/A_0.3.1_x64-setup.exe"
        );
        let other = url::Url::parse("https://example.com/x.exe").unwrap();
        assert_eq!(rebase_download("https://bb.tailnet.ts.net/", &other), other);
    }

    #[test]
    fn rollback_needs_flag_and_signed_comment() {
        let k = bb_sign::ed25519_dalek::SigningKey::from_bytes(&[5u8; 32]);
        let signed = bb_sign::minisign::tauri_signature(
            b"x",
            &k,
            "timestamp:1\tfile:a\tversion:0.3.0\trollback:true",
        );
        let plain =
            bb_sign::minisign::tauri_signature(b"x", &k, "timestamp:1\tfile:a\tversion:0.3.0");
        assert!(downgrade_allowed(&json!({"rollback": true}), &signed));
        assert!(!downgrade_allowed(&json!({"rollback": true}), &plain));
        assert!(!downgrade_allowed(&json!({}), &signed));
    }
}
