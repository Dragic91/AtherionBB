//! Bronzebeard launcher shell (LAUNCHER.md §6). P16.2 scope: frameless window with custom title
//! bar, settings load/save with the §2.8 sanitiser, single instance, structured logging.

pub mod commands;
pub mod logging;
pub mod paths;
pub mod settings;

use std::sync::Mutex;

use tauri::{Manager, WebviewUrl, WebviewWindowBuilder, WindowEvent};

use crate::commands::AppState;

/// UTC timestamp with milliseconds for log lines.
pub fn now_rfc3339_millis() -> String {
    let fmt = time::macros::format_description!(
        "[year]-[month]-[day]T[hour]:[minute]:[second].[subsecond digits:3]Z"
    );
    time::OffsetDateTime::now_utc()
        .format(&fmt)
        .expect("formats")
}

/// Only our own bundled pages may load in the WebView (§6.3).
fn navigation_allowed(url: &url::Url) -> bool {
    let own = url.scheme() == "tauri"
        || (url.scheme() == "http" && url.host_str() == Some("tauri.localhost"));
    let dev = cfg!(debug_assertions)
        && url.scheme() == "http"
        && matches!(url.host_str(), Some("127.0.0.1") | Some("localhost"))
        && url.port() == Some(1420);
    own || dev
}

fn save_window_geometry(window: &tauri::Window, state: &AppState) {
    let scale = window.scale_factor().unwrap_or(1.0);
    let maximized = window.is_maximized().unwrap_or(false);
    let mut s = state.settings.lock().expect("settings lock");
    let mut geom = s.window.clone();
    geom.maximized = maximized;
    if !maximized {
        if let Ok(pos) = window.outer_position() {
            let p = pos.to_logical::<f64>(scale);
            geom.x = Some(p.x.round() as i32);
            geom.y = Some(p.y.round() as i32);
        }
        if let Ok(size) = window.inner_size() {
            let sz = size.to_logical::<f64>(scale);
            geom.w = sz.width.round() as u32;
            geom.h = sz.height.round() as u32;
        }
    }
    let mut patch = settings::to_value(&s);
    patch["window"] = serde_json::to_value(&geom).expect("geometry serialises");
    match settings::save(&state.paths.settings_file(), &patch, &state.defaults) {
        Ok((stored, _)) => *s = stored,
        Err(e) => tracing::error!("saving window geometry failed: {e}"),
    }
}

pub fn run() {
    let paths = paths::Paths::detect();
    let exe_dir = std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| d.to_path_buf()));
    let defaults = paths::defaults(exe_dir.as_deref());
    let (settings, report) = settings::load(&paths.settings_file(), &defaults);
    logging::init(&paths.logs_dir(), &settings.log_level);
    tracing::info!(
        version = env!("CARGO_PKG_VERSION"),
        settings_issues = report.issues.len() as u64,
        "launcher starting"
    );
    if let Some(b) = &report.corrupt_backup {
        tracing::warn!(backup = %b.display(), "settings.json was corrupt; defaults in use");
    }
    let state = AppState {
        paths: paths.clone(),
        defaults,
        settings: Mutex::new(settings),
        load_report: report,
    };

    tauri::Builder::default()
        // must be the first plugin: a second launch focuses the running window and exits
        .plugin(tauri_plugin_single_instance::init(|app, _argv, _cwd| {
            tracing::info!("second instance started; focusing the running launcher");
            if let Some(w) = app.get_webview_window("main") {
                let _ = w.unminimize();
                let _ = w.show();
                let _ = w.set_focus();
            }
        }))
        .plugin(tauri_plugin_opener::init())
        .manage(state)
        .invoke_handler(tauri::generate_handler![
            commands::bootstrap,
            commands::settings_get,
            commands::settings_save,
            commands::open_external
        ])
        .setup(move |app| {
            let st = app.state::<AppState>();
            let geom = st.settings.lock().expect("settings lock").window.clone();
            let mut b =
                WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                    .title("Bronzebeard")
                    .inner_size(geom.w as f64, geom.h as f64)
                    .min_inner_size(settings::MIN_W as f64, settings::MIN_H as f64)
                    .decorations(false)
                    .resizable(true)
                    .data_directory(paths.webview_dir())
                    .on_navigation(|u| {
                        let ok = navigation_allowed(u);
                        if !ok {
                            tracing::warn!(url = %u, "navigation blocked");
                        }
                        ok
                    });
            b = match (geom.x, geom.y) {
                (Some(x), Some(y)) => b.position(x as f64, y as f64),
                _ => b.center(),
            };
            let w = b.build()?;
            if geom.maximized {
                let _ = w.maximize();
            }
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { .. } = event {
                let state = window.state::<AppState>();
                save_window_geometry(window, &state);
                tracing::info!("launcher closing");
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running the Bronzebeard launcher");
}

#[cfg(test)]
mod tests {
    #[test]
    fn navigation_policy() {
        let ok = |s: &str| super::navigation_allowed(&url::Url::parse(s).unwrap());
        assert!(ok("http://tauri.localhost/index.html"));
        assert!(ok("tauri://localhost/index.html"));
        assert!(!ok("https://example.com/"));
        assert!(!ok("http://tauri.localhost.evil.com/"));
        assert!(!ok("file:///C:/Windows/"));
    }
}
