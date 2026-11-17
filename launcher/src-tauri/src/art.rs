//! Client art at runtime (D-032, D-036). The UI's real WoW/Ascension images are never bundled. Three local folders
//! feed the `bbart` URI scheme (`http://bbart.localhost/<name>` on Windows):
//! - `%LOCALAPPDATA%\Bronzebeard\Launcher\client-art\`: extracted on first run from the player's own Standard
//!   profile (read-only, `bb_client::clientart`): loading screens, crests, icons, stitched zone paintings.
//! - `%LOCALAPPDATA%\Bronzebeard\Launcher\launcher-art\`: the art that is in no MPQ (cinematic hero loops
//!   `hero-<id>.webm` + `hero-<id>-poster.png`), installed from the private feed's signed `launcher-art/`
//!   sub-feed by the same engine as the game (signature, anti-rollback, SHA-256, transactional apply; D-036).
//! - `%LOCALAPPDATA%\Bronzebeard\Launcher\shop-art\`: the shop's product art (item icons, collection art) the Shop
//!   page asks for, extracted on demand from the same client (`shop::shop_art_ensure`, P20.16).
//!
//! Only `[a-z0-9-]+.png`, `[a-z0-9-]+.webm` and `manifest.json` (client-art only) are served; nothing outside
//! the three folders is reachable. `.webm` answers HTTP Range requests (WebView2 seeks and loops with them): 206 +
//! Content-Range for one byte range (at most [`MAX_CHUNK`] bytes per answer), 416 for an unsatisfiable or
//! malformed one; a range never reads more of the file than it returns.

use std::io::{Read, Seek, SeekFrom};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};

use serde_json::{Value, json};
use tauri::http::{Request, Response, StatusCode, header};
use tauri::{AppHandle, Emitter, Manager};

use crate::commands::{AppState, CmdError};

pub const SCHEME: &str = "bbart";
/// Largest body of one range answer (an open-ended `bytes=N-` gets at most this much; the player asks again).
pub const MAX_CHUNK: u64 = 4 * 1024 * 1024;

pub struct ArtState {
    pub dir: PathBuf,
    /// Installed launcher-art layer (feed, D-036).
    pub layer_dir: PathBuf,
    running: AtomicBool,
    layer_running: AtomicBool,
    last_error: Mutex<Option<String>>,
    layer_status: Mutex<Value>,
    progress: Mutex<(usize, usize)>,
}

impl ArtState {
    pub fn new(local_dir: &Path) -> ArtState {
        ArtState {
            dir: local_dir.join("client-art"),
            layer_dir: local_dir.join("launcher-art"),
            running: AtomicBool::new(false),
            layer_running: AtomicBool::new(false),
            last_error: Mutex::new(None),
            layer_status: Mutex::new(json!({"state": "not-checked"})),
            progress: Mutex::new((0, 0)),
        }
    }
    pub fn ready(&self) -> bool {
        self.dir.join("manifest.json").is_file()
    }
}

/// What a request path names: `(file name, content type)`, or None (anything but `<name>.png`,
/// `<name>.webm` and `manifest.json` is refused).
pub fn resolve(path: &str) -> Option<(String, &'static str)> {
    let name = path.strip_prefix('/').unwrap_or(path);
    let name = name.split(['?', '#']).next().unwrap_or("");
    if name == "manifest.json" {
        return Some((name.into(), "application/json"));
    }
    let (stem, ct) = match name.strip_suffix(".png") {
        Some(s) => (s, "image/png"),
        None => (name.strip_suffix(".webm")?, "video/webm"),
    };
    bb_client::clientart::name_ok(stem).then(|| (name.to_string(), ct))
}

/// The file to serve: client-art first, then the feed layer (the manifest only from client-art).
pub fn locate(dirs: &[&Path], name: &str) -> Option<PathBuf> {
    let dirs = if name == "manifest.json" {
        &dirs[..1]
    } else {
        dirs
    };
    dirs.iter().map(|d| d.join(name)).find(|p| p.is_file())
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Range {
    /// No (or a non-`bytes`) Range header: the whole file, 200.
    Full,
    /// Inclusive byte range to send, 206.
    Part(u64, u64),
    /// Unsatisfiable or malformed byte range: 416 + `Content-Range: bytes */len`.
    Bad,
}

/// One `bytes=` range against a file of `len` bytes (RFC 9110 §14.1.2): `a-b`, `a-` (open, capped at
/// [`MAX_CHUNK`]) and `-n` (suffix). Several ranges are not supported (→ 416; WebView2 never sends them).
pub fn parse_range(h: Option<&str>, len: u64) -> Range {
    let Some(h) = h.map(str::trim) else {
        return Range::Full;
    };
    let Some(spec) = h.strip_prefix("bytes=") else {
        // another unit: ignore the header (RFC 9110 §14.2)
        return if h.contains('=') {
            Range::Full
        } else {
            Range::Bad
        };
    };
    let spec = spec.trim();
    if spec.contains(',') {
        return Range::Bad;
    }
    let Some((a, b)) = spec.split_once('-') else {
        return Range::Bad;
    };
    let num = |s: &str| -> Option<u64> {
        (!s.is_empty() && s.bytes().all(|c| c.is_ascii_digit()))
            .then(|| s.parse().ok())
            .flatten()
    };
    let (a, b) = (a.trim(), b.trim());
    let (start, end) = match (a.is_empty(), b.is_empty()) {
        (true, true) => return Range::Bad,
        // suffix: the last n bytes
        (true, false) => match num(b) {
            Some(0) | None => return Range::Bad,
            Some(n) => (len.saturating_sub(n), len.saturating_sub(1)),
        },
        // open-ended: from a to the end, at most MAX_CHUNK
        (false, true) => match num(a) {
            Some(s) => (
                s,
                len.saturating_sub(1).min(s.saturating_add(MAX_CHUNK - 1)),
            ),
            None => return Range::Bad,
        },
        (false, false) => match (num(a), num(b)) {
            (Some(s), Some(e)) if e >= s => (
                s,
                e.min(len.saturating_sub(1))
                    .min(s.saturating_add(MAX_CHUNK - 1)),
            ),
            _ => return Range::Bad,
        },
    };
    if len == 0 || start >= len {
        return Range::Bad;
    }
    Range::Part(start, end)
}

/// Bytes `[start, end]` of a file (reads only those).
fn read_part(f: &Path, start: u64, end: u64) -> std::io::Result<Vec<u8>> {
    let mut file = std::fs::File::open(f)?;
    file.seek(SeekFrom::Start(start))?;
    let mut buf = vec![0u8; (end - start + 1) as usize];
    file.read_exact(&mut buf)?;
    Ok(buf)
}

fn status(code: StatusCode) -> Response<Vec<u8>> {
    Response::builder()
        .status(code)
        .body(Vec::new())
        .expect("response")
}

/// Answer one request from `dirs` (pure apart from reading the file; unit-tested).
pub fn respond(dirs: &[&Path], path: &str, range: Option<&str>) -> Response<Vec<u8>> {
    let Some((name, ct)) = resolve(path) else {
        return status(StatusCode::NOT_FOUND);
    };
    let Some(file) = locate(dirs, &name) else {
        return status(StatusCode::NOT_FOUND);
    };
    let Ok(len) = std::fs::metadata(&file).map(|m| m.len()) else {
        return status(StatusCode::NOT_FOUND);
    };
    let base = || {
        Response::builder()
            .header(header::CONTENT_TYPE, ct)
            .header(header::CACHE_CONTROL, "no-cache")
            .header(header::ACCEPT_RANGES, "bytes")
            .header("X-Content-Type-Options", "nosniff")
            // the app may draw art into a canvas it exports (3D viewer screenshot over a loading-screen backdrop)
            .header(
                header::ACCESS_CONTROL_ALLOW_ORIGIN,
                "http://tauri.localhost",
            )
    };
    // ranges for media; images and the manifest are small and always sent whole
    let r = if ct == "video/webm" {
        parse_range(range, len)
    } else {
        Range::Full
    };
    match r {
        Range::Full => match std::fs::read(&file) {
            Ok(b) => base()
                .status(StatusCode::OK)
                .header(header::CONTENT_LENGTH, b.len())
                .body(b)
                .expect("response"),
            Err(_) => status(StatusCode::NOT_FOUND),
        },
        Range::Part(s, e) => match read_part(&file, s, e) {
            Ok(b) => base()
                .status(StatusCode::PARTIAL_CONTENT)
                .header(header::CONTENT_RANGE, format!("bytes {s}-{e}/{len}"))
                .header(header::CONTENT_LENGTH, b.len())
                .body(b)
                .expect("response"),
            Err(_) => status(StatusCode::NOT_FOUND),
        },
        Range::Bad => base()
            .status(StatusCode::RANGE_NOT_SATISFIABLE)
            .header(header::CONTENT_RANGE, format!("bytes */{len}"))
            .body(Vec::new())
            .expect("response"),
    }
}

pub fn protocol(app: &AppHandle, req: &Request<Vec<u8>>) -> Response<Vec<u8>> {
    let st = app.state::<ArtState>();
    let range = req
        .headers()
        .get(header::RANGE)
        .and_then(|v| v.to_str().ok());
    let shop = app.state::<crate::shop::ShopState>();
    respond(
        &[&st.dir, &st.layer_dir, shop.art_dir()],
        req.uri().path(),
        range,
    )
}

/// Which client folder to read: the Standard (pristine) profile, else the active one.
pub(crate) fn source_profile(app: &AppHandle) -> Option<PathBuf> {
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
        "layer": st.layer_status.lock().expect("layer lock").clone(),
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

/// Fetch + verify + install the launcher-art layer (D-036, `bb_client::artlayer`). Ok(None) = nothing to do
/// (no feed configured, or the feed has no art release): the UI keeps its fallbacks.
async fn layer_sync(app: &AppHandle) -> Result<Option<Value>, CmdError> {
    use bb_client::artlayer;
    let s = crate::engine::settings_of(app);
    let Ok(game) = crate::engine::feed_cfg(app, &s) else {
        return Ok(None);
    };
    let cfg = artlayer::feed(&game).map_err(crate::engine::err)?;
    let config_dir = app.state::<AppState>().paths.config_dir.clone();
    let eng = artlayer::engine(bb_client::keys::feed_keys(), &config_dir);
    let dir = app.state::<ArtState>().layer_dir.clone();
    let me = app.package_info().version.to_string();
    let t = bb_client::service::Transfer {
        parallel: 2,
        ..Default::default()
    };
    let Some((rel, r)) = artlayer::sync(&eng, &cfg, &dir, &me, &t)
        .await
        .map_err(crate::engine::err)?
    else {
        return Ok(None);
    };
    Ok(Some(json!({
        "state": "installed", "version": r.version, "files": rel.manifest.files.len(),
        "bytes": rel.manifest.total_size(), "changed": r.plan.add.len() + r.plan.replace.len() + r.plan.delete.len(),
        "downloadBytes": r.plan.download_bytes, "elapsedMs": r.elapsed_ms as u64,
    })))
}

/// Install / update the launcher-art layer in the background (no-op while one runs). Emits `client-art`.
pub fn layer_start(app: &AppHandle) {
    if app
        .state::<ArtState>()
        .layer_running
        .swap(true, Ordering::SeqCst)
    {
        return;
    }
    let app2 = app.clone();
    tauri::async_runtime::spawn(async move {
        let r = layer_sync(&app2).await;
        let st = app2.state::<ArtState>();
        let v = match r {
            Ok(Some(v)) => {
                tracing::info!(
                    version = v["version"].as_str().unwrap_or(""),
                    files = v["files"].as_u64().unwrap_or(0),
                    changed = v["changed"].as_u64().unwrap_or(0),
                    download_bytes = v["downloadBytes"].as_u64().unwrap_or(0),
                    dir = %st.layer_dir.display(),
                    "launcher art layer up to date"
                );
                v
            }
            Ok(None) => {
                tracing::info!("launcher art layer: no feed or no release; fallbacks stay");
                json!({"state": "none"})
            }
            Err(e) => {
                tracing::warn!(code = e.code, "launcher art layer failed: {}", e.message);
                json!({"state": "failed", "error": e})
            }
        };
        *st.layer_status.lock().expect("layer lock") = v;
        st.layer_running.store(false, Ordering::SeqCst);
        let _ = app2.emit("client-art", status_value(&st, &app2));
    });
}

/// At start-up / after an engine op: extract when the cache is missing or was made from another art list (a
/// launcher update that adds art) and a profile exists; check the launcher-art layer.
pub fn ensure(app: &AppHandle) {
    if !bb_client::clientart::cache_current(&app.state::<ArtState>().dir)
        && source_profile(app).is_some()
    {
        let _ = start(app);
    }
    layer_start(app);
}

#[tauri::command]
pub fn client_art_status(app: AppHandle) -> Value {
    status_value(&app.state::<ArtState>(), &app)
}

/// Re-extract (e.g. after a client update or when the cache was deleted) and re-check the layer.
#[tauri::command]
pub fn client_art_extract(app: AppHandle) -> Result<Value, CmdError> {
    crate::shop::art_reset(&app);
    layer_start(&app);
    start(&app)?;
    Ok(status_value(&app.state::<ArtState>(), &app))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_png_webm_names_and_the_manifest_are_served() {
        assert_eq!(
            resolve("/ls-molten-core.png"),
            Some(("ls-molten-core.png".into(), "image/png"))
        );
        assert_eq!(
            resolve("/icon-unknown.png?r=2"),
            Some(("icon-unknown.png".into(), "image/png"))
        );
        assert_eq!(
            resolve("/hero-dwarf-hunter.webm"),
            Some(("hero-dwarf-hunter.webm".into(), "video/webm"))
        );
        assert_eq!(
            resolve("/manifest.json"),
            Some(("manifest.json".into(), "application/json"))
        );
        for bad in [
            "/../settings.json",
            "/a/b.png",
            "/..\\x.png",
            "/A.png",
            "/x.webp",
            "/",
            "/x.png.exe",
            "/%2e%2e.png",
            "/../x.webm",
            "/..%2fx.webm",
            "/x.WEBM",
            "/x.mp4",
            "/.bronzebeard/state.json",
            "/.webm",
            "/a b.webm",
        ] {
            assert_eq!(resolve(bad), None, "{bad}");
        }
    }

    #[test]
    fn ranges() {
        use Range::*;
        let r = |h: &str, len| parse_range(Some(h), len);
        assert_eq!(parse_range(None, 100), Full);
        assert_eq!(r("bytes=0-", 100), Part(0, 99), "open-ended");
        assert_eq!(r("bytes=10-19", 100), Part(10, 19));
        assert_eq!(r("bytes=90-200", 100), Part(90, 99), "end clamped");
        assert_eq!(r("bytes=99-", 100), Part(99, 99));
        assert_eq!(r("bytes=-10", 100), Part(90, 99), "suffix");
        assert_eq!(
            r("bytes=-500", 100),
            Part(0, 99),
            "suffix longer than the file"
        );
        assert_eq!(r(" bytes=5-5 ", 100), Part(5, 5));
        // open-ended and bounded ranges are capped at MAX_CHUNK
        let big = 3 * MAX_CHUNK;
        assert_eq!(r("bytes=0-", big), Part(0, MAX_CHUNK - 1));
        assert_eq!(r("bytes=10-", big), Part(10, 10 + MAX_CHUNK - 1));
        assert_eq!(
            r(&format!("bytes=0-{}", big - 1), big),
            Part(0, MAX_CHUNK - 1)
        );
        assert_eq!(r("bytes=-10", big), Part(big - 10, big - 1));
        for bad in [
            "bytes=100-", // start at EOF
            "bytes=150-160",
            "bytes=20-10", // end < start
            "bytes=-0",
            "bytes=-",
            "bytes=",
            "bytes=a-b",
            "bytes=1-2,4-5", // multi-range
            "bytes=+1-2",
            "bytes=0x10-",
            "bytes 0-1",
            "bytes=18446744073709551616-", // overflows u64
        ] {
            assert_eq!(r(bad, 100), Bad, "{bad}");
        }
        assert_eq!(r("bytes=0-", 0), Bad, "empty file");
        assert_eq!(r("items=0-1", 100), Full, "other units are ignored");
    }

    fn hdr(resp: &Response<Vec<u8>>, h: header::HeaderName) -> Option<&str> {
        resp.headers().get(h).and_then(|v| v.to_str().ok())
    }

    #[test]
    fn respond_serves_ranges_from_both_folders() {
        let d = tempfile::tempdir().unwrap();
        let (art, layer) = (d.path().join("client-art"), d.path().join("launcher-art"));
        std::fs::create_dir_all(&art).unwrap();
        std::fs::create_dir_all(layer.join(".bronzebeard")).unwrap();
        let video: Vec<u8> = (0..1000u32).map(|i| (i % 251) as u8).collect();
        std::fs::write(layer.join("hero-x.webm"), &video).unwrap();
        std::fs::write(layer.join("hero-x-poster.png"), b"\x89PNGlayer").unwrap();
        std::fs::write(layer.join("manifest.json"), b"{}").unwrap();
        std::fs::write(layer.join(".bronzebeard").join("state.json"), b"{}").unwrap();
        std::fs::write(art.join("map-a.png"), b"\x89PNGart").unwrap();
        std::fs::write(art.join("manifest.json"), b"{\"files\":{}}").unwrap();
        std::fs::write(d.path().join("secret.webm"), b"no").unwrap();
        let dirs = [art.as_path(), layer.as_path()];

        let full = respond(&dirs, "/hero-x.webm", None);
        assert_eq!(full.status(), StatusCode::OK);
        assert_eq!(full.body(), &video);
        assert_eq!(hdr(&full, header::CONTENT_TYPE), Some("video/webm"));
        assert_eq!(hdr(&full, header::ACCEPT_RANGES), Some("bytes"));

        let part = respond(&dirs, "/hero-x.webm", Some("bytes=100-199"));
        assert_eq!(part.status(), StatusCode::PARTIAL_CONTENT);
        assert_eq!(part.body(), &video[100..200]);
        assert_eq!(
            hdr(&part, header::CONTENT_RANGE),
            Some("bytes 100-199/1000")
        );
        assert_eq!(hdr(&part, header::CONTENT_LENGTH), Some("100"));
        assert_eq!(hdr(&part, header::ACCEPT_RANGES), Some("bytes"));

        let open = respond(&dirs, "/hero-x.webm", Some("bytes=900-"));
        assert_eq!(open.body(), &video[900..]);
        assert_eq!(
            hdr(&open, header::CONTENT_RANGE),
            Some("bytes 900-999/1000")
        );
        let suffix = respond(&dirs, "/hero-x.webm", Some("bytes=-24"));
        assert_eq!(suffix.body(), &video[976..]);
        assert_eq!(
            hdr(&suffix, header::CONTENT_RANGE),
            Some("bytes 976-999/1000")
        );

        for bad in ["bytes=1000-", "bytes=5-1", "bytes=-0", "bytes=0-1,3-4"] {
            let b = respond(&dirs, "/hero-x.webm", Some(bad));
            assert_eq!(b.status(), StatusCode::RANGE_NOT_SATISFIABLE, "{bad}");
            assert_eq!(hdr(&b, header::CONTENT_RANGE), Some("bytes */1000"));
            assert!(b.body().is_empty());
        }

        // images ignore Range and come whole; client-art first, then the layer
        let png = respond(&dirs, "/map-a.png", Some("bytes=0-1"));
        assert_eq!(
            (png.status(), png.body().as_slice()),
            (StatusCode::OK, &b"\x89PNGart"[..])
        );
        assert_eq!(
            respond(&dirs, "/hero-x-poster.png", None).body(),
            b"\x89PNGlayer"
        );
        // the manifest only from client-art
        assert_eq!(
            respond(&dirs, "/manifest.json", None).body(),
            b"{\"files\":{}}"
        );
        // traversal / meta folder / unknown files
        for p in [
            "/../secret.webm",
            "/..%2fsecret.webm",
            "/.bronzebeard/state.json",
            "/missing.webm",
            "/hero-x.webm/",
        ] {
            assert_eq!(
                respond(&dirs, p, None).status(),
                StatusCode::NOT_FOUND,
                "{p}"
            );
        }
    }
}
