//! Client art at runtime (D-032). The UI's real WoW/Ascension images are never bundled: on first run the
//! shell extracts them from the player's own Standard profile (read-only, `bb_client::clientart`) into
//! `%LOCALAPPDATA%\Bronzebeard\Launcher\client-art\` and serves that folder to the WebView through the
//! `bbart` URI scheme (`http://bbart.localhost/<name>.png` on Windows). Only `[a-z0-9-]+.png` names
//! and `manifest.json` are served; nothing outside the folder is reachable.

use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};

use serde_json::{Value, json};
use tauri::http::{Response, StatusCode, header};
use tauri::{AppHandle, Emitter, Manager};

use crate::commands::{AppState, CmdError};

pub const SCHEME: &str = "bbart";

pub struct ArtState {
    pub dir: PathBuf,
    running: AtomicBool,
    last_error: Mutex<Option<String>>,
    progress: Mutex<(usize, usize)>,
}

impl ArtState {
    pub fn new(local_dir: &Path) -> ArtState {
        ArtState {
            dir: local_dir.join("client-art"),
            running: AtomicBool::new(false),
            last_error: Mutex::new(None),
            progress: Mutex::new((0, 0)),
        }
    }
    pub fn ready(&self) -> bool {
        self.dir.join("manifest.json").is_file()
    }
}

/// The file a request path maps to, or None (anything but `<name>.png` / `manifest.json` is refused).
pub fn resolve(dir: &Path, path: &str) -> Option<PathBuf> {
    let name = path.strip_prefix('/').unwrap_or(path);
    let name = name.split(['?', '#']).next().unwrap_or("");
    if name == "manifest.json" {
        return Some(dir.join(name));
    }
    let stem = name.strip_suffix(".png")?;
    bb_client::clientart::name_ok(stem).then(|| dir.join(name))
}

pub fn protocol(app: &AppHandle, path: &str) -> Response<Vec<u8>> {
    let st = app.state::<ArtState>();
    let file = resolve(&st.dir, path).and_then(|f| std::fs::read(&f).ok().map(|b| (f, b)));
    match file {
        Some((f, bytes)) => {
            let ct = if f.extension().is_some_and(|e| e == "json") {
                "application/json"
            } else {
                "image/png"
            };
            Response::builder()
                .status(StatusCode::OK)
                .header(header::CONTENT_TYPE, ct)
                .header(header::CACHE_CONTROL, "no-cache")
                .header("X-Content-Type-Options", "nosniff")
                .body(bytes)
                .expect("response")
        }
        None => Response::builder()
            .status(StatusCode::NOT_FOUND)
            .body(Vec::new())
            .expect("response"),
    }
}

/// Which client folder to read: the Standard (pristine) profile, else the active one.
fn source_profile(app: &AppHandle) -> Option<PathBuf> {
    let s = app
        .state::<AppState>()
        .settings
        .lock()
        .expect("settings lock")
        .clone();
    ["pristine", s.active_profile.as_str()]
        .iter()
        .filter_map(|k| s.profiles.get(*k))
        .map(|p| PathBuf::from(&p.path))
        .find(|p| p.join("Data").is_dir())
}

fn status_value(st: &ArtState, app: &AppHandle) -> Value {
    let manifest: Option<Value> = std::fs::read(st.dir.join("manifest.json"))
        .ok()
        .and_then(|b| serde_json::from_slice(&b).ok());
    let (done, total) = *st.progress.lock().expect("progress lock");
    json!({
        "ready": manifest.is_some(),
        "running": st.running.load(Ordering::SeqCst),
        "files": manifest.as_ref().and_then(|m| m["files"].as_object().map(|o| o.len())).unwrap_or(0),
        "missing": manifest.as_ref().map(|m| m["missing"].clone()).unwrap_or(json!([])),
        "done": done,
        "total": total,
        "error": st.last_error.lock().expect("error lock").clone(),
        "source": source_profile(app).map(|p| p.display().to_string()),
        "baseUrl": format!("http://{SCHEME}.localhost/"),
    })
}

/// Start the extraction in the background (no-op while one runs). Emits `client-art` when done.
pub fn start(app: &AppHandle) -> Result<(), CmdError> {
    let st = app.state::<ArtState>();
    let Some(client) = source_profile(app) else {
        return Err(CmdError::new(
            "no_profile",
            "No installed profile to read the client art from yet.",
        ));
    };
    if st.running.swap(true, Ordering::SeqCst) {
        return Ok(());
    }
    let Some(exe) = bb_client::foreign::find_mpqcli(
        app.state::<crate::engine::Shell>().launcher_dir.as_deref(),
    ) else {
        st.running.store(false, Ordering::SeqCst);
        let msg = "mpqcli not found (tools\\mpqcli.exe beside the launcher or BB_MPQCLI); the art cannot be extracted.";
        *st.last_error.lock().expect("error lock") = Some(msg.into());
        return Err(CmdError::new("no_mpqcli", msg));
    };
    let app2 = app.clone();
    std::thread::spawn(move || {
        let st = app2.state::<ArtState>();
        *st.last_error.lock().expect("error lock") = None;
        let entries = bb_client::clientart::parse_list(bb_client::clientart::ART_LIST)
            .expect("art list compiles in");
        let started = std::time::Instant::now();
        let mpqcli = exe.exe.display().to_string();
        let src = bb_client::clientart::MpqCliSource { exe: exe.exe };
        let r = bb_client::clientart::extract(&client, &src, &entries, &st.dir, &|d, n| {
            *app2
                .state::<ArtState>()
                .progress
                .lock()
                .expect("progress lock") = (d, n);
        });
        match &r {
            Ok(rep) => tracing::info!(
                written = rep.written as u64,
                missing = rep.missing.len() as u64,
                secs = started.elapsed().as_secs(),
                client = %client.display(),
                mpqcli = %mpqcli,
                "client art extracted"
            ),
            Err(e) => {
                tracing::warn!(error = %e, "client art extraction failed");
                *st.last_error.lock().expect("error lock") = Some(e.clone());
            }
        }
        st.running.store(false, Ordering::SeqCst);
        let _ = app2.emit("client-art", status_value(&st, &app2));
    });
    Ok(())
}

/// At start-up: extract once when the cache is missing and a profile exists.
pub fn ensure(app: &AppHandle) {
    if !app.state::<ArtState>().ready() && source_profile(app).is_some() {
        let _ = start(app);
    }
}

#[tauri::command]
pub fn client_art_status(app: AppHandle) -> Value {
    status_value(&app.state::<ArtState>(), &app)
}

/// Re-extract (e.g. after a client update or when the cache was deleted).
#[tauri::command]
pub fn client_art_extract(app: AppHandle) -> Result<Value, CmdError> {
    start(&app)?;
    Ok(status_value(&app.state::<ArtState>(), &app))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_png_names_and_the_manifest_are_served() {
        let d = Path::new("C:\\x\\client-art");
        assert_eq!(
            resolve(d, "/ls-molten-core.png"),
            Some(d.join("ls-molten-core.png"))
        );
        assert_eq!(
            resolve(d, "/icon-unknown.png?r=2"),
            Some(d.join("icon-unknown.png"))
        );
        assert_eq!(resolve(d, "/manifest.json"), Some(d.join("manifest.json")));
        for bad in [
            "/../settings.json",
            "/a/b.png",
            "/..\\x.png",
            "/A.png",
            "/x.webp",
            "/",
            "/x.png.exe",
            "/%2e%2e.png",
        ] {
            assert_eq!(resolve(d, bad), None, "{bad}");
        }
    }
}
