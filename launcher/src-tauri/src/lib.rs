//! Bronzebeard launcher shell (LAUNCHER.md §6). P16.2 scope: frameless window with custom title
//! bar, settings load/save with the §2.8 sanitiser, single instance, structured logging.

pub mod account;
pub mod art;
pub mod commands;
pub mod engine;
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

/// Dev server port of the UI that `tauri.conf.json` points at (ui-v3 = 1422; a next UI changes this
/// one constant together with `build.devUrl` and build.rs `UI_DIST`).
pub const DEV_PORT: u16 = 1422;

/// Only our own bundled pages may load in the WebView (§6.3).
fn navigation_allowed(url: &url::Url) -> bool {
    let own = url.scheme() == "tauri"
        || (url.scheme() == "http" && url.host_str() == Some("tauri.localhost"));
    let dev = cfg!(debug_assertions)
        && url.scheme() == "http"
        && matches!(url.host_str(), Some("127.0.0.1") | Some("localhost"))
        && url.port() == Some(DEV_PORT);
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
    let minimized_start = std::env::args().any(|a| a == "--minimized");
    let shell = engine::Shell::new(&paths.config_dir, exe_dir.clone());
    let accounts = account::AccountState::load(&paths.config_dir);
    let art_state = art::ArtState::new(&paths.local_dir);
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
        .manage(shell)
        .manage(accounts)
        .manage(art_state)
        // client-origin art lives outside the bundle (D-032), served from %LOCALAPPDATA% only
        .register_uri_scheme_protocol(art::SCHEME, |ctx, req| {
            art::protocol(ctx.app_handle(), req.uri().path())
        })
        .invoke_handler(tauri::generate_handler![
            commands::bootstrap,
            commands::settings_get,
            commands::settings_save,
            commands::open_external,
            engine::feed_token_set,
            engine::feed_token_clear,
            engine::feed_status,
            engine::engine_state,
            engine::wizard_probe_folder,
            engine::wizard_detect_clients,
            engine::profile_create,
            engine::profile_remove,
            engine::engine_check,
            engine::engine_update,
            engine::engine_repair,
            engine::engine_pause,
            engine::engine_resume,
            engine::engine_set_bandwidth,
            engine::engine_verify,
            engine::rollback_previous,
            engine::unpin,
            engine::components_set,
            engine::addon_set_apply,
            engine::addons_user,
            engine::play,
            engine::cache_clear,
            engine::foreign_scan,
            engine::foreign_disable,
            engine::wtf_backup,
            engine::wtf_backups_list,
            engine::wtf_restore,
            engine::autostart_set,
            engine::autostart_get,
            engine::system_info,
            engine::realm_status,
            engine::diagnostics_preview,
            engine::diagnostics_summary,
            engine::diagnostics_export,
            engine::open_folder,
            engine::tray_menu,
            engine::releases_list,
            engine::rollback_to,
            engine::wizard_plan,
            engine::logs_tail,
            account::auth_login,
            account::auth_session,
            account::auth_logout,
            account::auth_refresh,
            account::accounts_saved,
            account::account_switch,
            account::account_forget,
            account::account_characters,
            account::account_characters_deleted,
            account::character_service,
            account::character_delete,
            account::character_restore,
            account::account_stats,
            account::account_friends,
            account::armory_search,
            account::armory_character,
            account::db_search,
            account::content_get,
            account::feed_channels,
            account::realm_status_api,
            art::client_art_status,
            art::client_art_extract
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
                    .visible(!minimized_start)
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
            if let Err(e) = engine::build_tray(app) {
                tracing::warn!("tray icon unavailable: {e}");
            }
            engine::start_scheduler(app.handle().clone());
            art::ensure(app.handle());
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                let state = window.state::<AppState>();
                save_window_geometry(window, &state);
                let (to_tray, to_min) = {
                    let s = state.settings.lock().expect("settings lock");
                    (
                        s.launch_behavior == "tray" || s.close_behavior == "tray",
                        s.close_behavior == "minimize",
                    )
                };
                if to_min {
                    api.prevent_close();
                    let _ = window.minimize();
                    tracing::info!("close button: minimized (closeBehavior)");
                } else if to_tray {
                    // tray mode: the close button hides; "Quit" in the tray menu exits
                    api.prevent_close();
                    let _ = window.hide();
                    tracing::info!("window hidden to tray");
                } else {
                    tracing::info!("launcher closing");
                }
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
        assert!(
            !ok("http://bbart.localhost/x.png"),
            "art is loaded as images, never navigated to"
        );
    }

    /// D-032: the bundle never contains client-origin art. Checks the folder tauri embeds
    /// (`frontendDist` = ../ui-v3/build) on every run, and, when built with
    /// `--features tauri/custom-protocol` (the release configuration; ci.ps1 runs it), the embedded
    /// asset table itself.
    #[test]
    fn bundle_contains_no_client_art() {
        fn bad_name(p: &str) -> bool {
            let l = p.to_ascii_lowercase();
            l.contains("client-art")
                || [".png", ".webp", ".blp", ".jpg", ".jpeg", ".mpq", ".dbc"]
                    .iter()
                    .any(|e| l.ends_with(e))
        }
        fn bad_magic(b: &[u8]) -> bool {
            b.starts_with(b"\x89PNG")
                || b.starts_with(b"BLP")
                || b.starts_with(b"MPQ")
                || b.starts_with(&[0xff, 0xd8, 0xff])
                || (b.len() > 12 && &b[..4] == b"RIFF" && &b[8..12] == b"WEBP")
        }
        let dist = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../ui-v3/build");
        let mut files = 0;
        let mut stack = vec![dist.clone()];
        while let Some(d) = stack.pop() {
            for e in std::fs::read_dir(&d)
                .expect("ui-v3/build exists (build.rs or npm run build)")
                .flatten()
            {
                let p = e.path();
                if p.is_dir() {
                    stack.push(p);
                    continue;
                }
                files += 1;
                let rel = p
                    .strip_prefix(&dist)
                    .unwrap()
                    .to_string_lossy()
                    .replace('\\', "/");
                assert!(
                    !bad_name(&rel),
                    "client art or raster image in the bundle: {rel}"
                );
                assert!(
                    !bad_magic(&std::fs::read(&p).unwrap()),
                    "image bytes in the bundle: {rel}"
                );
            }
        }
        assert!(files > 0);
        #[cfg(not(dev))]
        {
            let ctx: tauri::Context<tauri::Wry> = tauri::generate_context!();
            let keys: Vec<String> = ctx.assets().iter().map(|(k, _)| k.to_string()).collect();
            assert!(
                keys.iter().any(|k| k.ends_with("index.html")),
                "assets embedded: {keys:?}"
            );
            for k in &keys {
                assert!(!bad_name(k), "client art embedded in the app: {k}");
            }
            eprintln!("embedded assets checked: {}", keys.len());
        }
    }
}
