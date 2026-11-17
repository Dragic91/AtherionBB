//! Atherion launcher shell (LAUNCHER.md §6). P16.2 scope: frameless window with custom title
//! bar, settings load/save with the §2.8 sanitiser, single instance, structured logging.

pub mod account;
pub mod art;
pub mod commands;
pub mod deeplink;
pub mod engine;
pub mod logging;
pub mod model;
pub mod paths;
pub mod predownload;
pub mod qol;
pub mod selfupdate;
pub mod settings;
pub mod shop;
pub mod taskbar;

use std::sync::Mutex;

use tauri::{Emitter, Manager, WebviewUrl, WebviewWindowBuilder, WindowEvent};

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

/// Reads the geometry of a `Window` or a `WebviewWindow` (same method names, no shared trait).
macro_rules! window_geometry {
    ($w:expr) => {{
        let w = $w;
        let scale = w.scale_factor().unwrap_or(1.0);
        (
            w.is_maximized().unwrap_or(false),
            w.outer_position().ok().map(|p| p.to_logical::<f64>(scale)),
            w.inner_size().ok().map(|z| z.to_logical::<f64>(scale)),
        )
    }};
}

fn save_window_geometry(window: &tauri::Window, state: &AppState) {
    save_geometry(window_geometry!(window), state);
}

type Geometry = (
    bool,
    Option<tauri::LogicalPosition<f64>>,
    Option<tauri::LogicalSize<f64>>,
);

fn save_geometry((maximized, pos, size): Geometry, state: &AppState) {
    let mut s = state.settings.lock().expect("settings lock");
    let mut geom = s.window.clone();
    geom.maximized = maximized;
    // a minimized window reports 0×0 at (-32000, -32000): keep the last real geometry then
    let real = size.is_some_and(|z| {
        z.width >= settings::MIN_W as f64 - 1.0 && z.height >= settings::MIN_H as f64 - 1.0
    });
    if !maximized && real {
        if let Some(p) = pos {
            geom.x = Some(p.x.round() as i32);
            geom.y = Some(p.y.round() as i32);
        }
        if let Some(sz) = size {
            geom.w = (sz.width.round() as u32).max(settings::MIN_W);
            geom.h = (sz.height.round() as u32).max(settings::MIN_H);
        }
    }
    let mut patch = settings::to_value(&s);
    patch["window"] = serde_json::to_value(&geom).expect("geometry serialises");
    match settings::save(&state.paths.settings_file(), &patch, &state.defaults) {
        Ok((stored, _)) => *s = stored,
        Err(e) => tracing::error!("saving window geometry failed: {e}"),
    }
}

/// What the window close button (and Alt+F4 / taskbar "Close window") does, from `closeBehavior`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum CloseAction {
    Quit,
    Minimize,
    Tray,
    /// The UI shows its "Close the launcher?" prompt (event `close-requested`); the window stays.
    Ask,
}

pub(crate) fn close_action(close_behavior: &str) -> CloseAction {
    match close_behavior {
        "minimize" => CloseAction::Minimize,
        "tray" => CloseAction::Tray,
        "close" => CloseAction::Quit,
        _ => CloseAction::Ask,
    }
}

/// Quit for real (app menu "Exit", the close prompt's "Quit"): saves the window geometry, stops a running
/// download (it resumes next time) and exits, whatever `closeBehavior` says.
pub fn quit(app: &tauri::AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        save_geometry(window_geometry!(&w), &app.state::<AppState>());
    }
    let sh = app.state::<engine::Shell>();
    if sh.op.lock().expect("op").is_some() {
        sh.cancel
            .lock()
            .expect("cancel")
            .store(true, std::sync::atomic::Ordering::Relaxed);
    }
    // a pre-download keeps its .part files and resumes on the next start (scheduler)
    sh.predl_cancel
        .lock()
        .expect("predl")
        .store(true, std::sync::atomic::Ordering::Relaxed);
    tracing::info!("launcher quitting");
    app.exit(0);
}

pub fn run() {
    let paths = paths::Paths::detect();
    // non-Windows: the key that protects session.bin / feed-token.bin lives in the config folder
    bb_sign::userseal::set_key_dir(&paths.config_dir);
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
    if std::env::args().any(|a| a == "--uninstall-game-files") {
        // run by the NSIS uninstaller only after the player said "yes, delete the game files" (nsis-hooks.nsh)
        uninstall_game_files(&settings);
        return;
    }
    let minimized_start = std::env::args().any(|a| a == "--minimized");
    // portable/scratch instances lock their own data dir instead of the per-user single-instance mutex
    let _portable_lock = match &paths.portable_home {
        Some(h) => match portable_lock(&paths.local_dir) {
            Ok(f) => {
                tracing::info!(home = %h.display(), "portable mode");
                Some(f)
            }
            Err(e) => {
                tracing::warn!(error = %e, "another launcher uses this portable data dir; exiting");
                return;
            }
        },
        None => None,
    };
    let portable = paths.portable_home.is_some();
    if portable && let Some(port) = paths::portable_debug_port(exe_dir.as_deref()) {
        tracing::warn!(port, "portable test hook: WebView2 DevTools on 127.0.0.1");
        // SAFETY: still single-threaded here (before Tauri starts any thread)
        unsafe {
            std::env::set_var(
                "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
                format!("--remote-debugging-port={port}"),
            )
        };
    }
    let shell = engine::Shell::new(&paths.config_dir, exe_dir.clone());
    let accounts = account::AccountState::load(&paths.config_dir);
    let art_state = art::ArtState::new(&paths.local_dir);
    let shop_state = shop::ShopState::new(&paths.local_dir, &paths.config_dir);
    let qol_state = qol::QolState::new(&paths.config_dir, &paths.local_dir);
    let state = AppState {
        paths: paths.clone(),
        defaults,
        settings: Mutex::new(settings),
        load_report: report,
    };

    let mut builder = tauri::Builder::default();
    if !portable {
        // must be the first plugin: a second launch focuses the running window and exits
        // feature `deep-link`: an `atherion://` argv of the second process reaches deeplink::handle (on_open_url below)
        builder = builder.plugin(tauri_plugin_single_instance::init(|app, _argv, _cwd| {
            tracing::info!("second instance started; focusing the running launcher");
            if let Some(w) = app.get_webview_window("main") {
                let _ = w.unminimize();
                let _ = w.show();
                let _ = w.set_focus();
            }
        }));
    }
    builder
        // `atherion://` links (deeplink.rs); the scheme is registered by the installer, not at runtime
        .plugin(tauri_plugin_deep_link::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(selfupdate::SelfUpdate::default())
        .manage(state)
        .manage(shell)
        .manage(accounts)
        .manage(art_state)
        .manage(shop_state)
        .manage(qol_state)
        .manage(model::ModelState::new(&paths.local_dir))
        .manage(deeplink::DeepLinkState::default())
        // client-origin art lives outside the bundle (D-032), served from %LOCALAPPDATA% only
        .register_uri_scheme_protocol(art::SCHEME, |ctx, req| {
            art::protocol(ctx.app_handle(), &req)
        })
        // armory 3D: dressed characters built from the player's own client (D-032), cached in %LOCALAPPDATA% only
        .register_asynchronous_uri_scheme_protocol(model::SCHEME, |ctx, req, responder| {
            model::protocol(ctx.app_handle(), req, responder)
        })
        .invoke_handler(tauri::generate_handler![
            commands::bootstrap,
            commands::settings_get,
            commands::settings_save,
            commands::app_quit,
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
            predownload::predownload_start,
            predownload::predownload_pause,
            engine::engine_resume,
            engine::engine_set_bandwidth,
            engine::engine_verify,
            engine::rollback_previous,
            engine::unpin,
            engine::components_set,
            engine::addon_set_apply,
            engine::addons_user,
            engine::addons_catalog,
            engine::addons_enable,
            engine::addons_delete,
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
            engine::wine_status,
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
            account::character_unstuck,
            account::bug_report_submit,
            account::bug_reports_mine,
            account::account_stats,
            account::account_friends,
            account::armory_search,
            account::armory_character,
            account::db_search,
            account::db_detail,
            account::content_get,
            account::feed_channels,
            account::realm_status_api,
            art::client_art_status,
            art::client_art_extract,
            model::model_status,
            model::talent_data,
            shop::shop_config,
            shop::shop_catalog,
            shop::shop_offer,
            shop::shop_suggest,
            shop::shop_packs,
            shop::shop_wallet,
            shop::shop_ledger,
            shop::shop_order_create,
            shop::shop_orders,
            shop::shop_order,
            shop::shop_order_cancel,
            shop::shop_refund_request,
            shop::shop_order_resend,
            shop::shop_preview,
            shop::shop_wishlist,
            shop::shop_wishlist_put,
            shop::shop_wishlist_delete,
            shop::shop_notices,
            shop::shop_notices_seen,
            shop::shop_notices_poll,
            shop::shop_checkout,
            shop::shop_payments,
            shop::shop_payment,
            shop::shop_art_ensure,
            selfupdate::launcher_update_check,
            selfupdate::launcher_update_status,
            selfupdate::launcher_update_install,
            qol::whats_new_get,
            qol::whats_new_dismiss,
            qol::news_seen_get,
            qol::news_seen_mark,
            qol::play_sessions_get,
            deeplink::deep_link_take
        ])
        .setup(move |app| {
            let st = app.state::<AppState>();
            let geom = st.settings.lock().expect("settings lock").window.clone();
            let mut b =
                WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                    .title("Atherion")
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
            selfupdate::start_scheduler(app.handle().clone());
            art::ensure(app.handle());
            shop::start_poll(app.handle().clone());
            {
                use tauri_plugin_deep_link::DeepLinkExt as _;
                let h = app.handle().clone();
                app.deep_link()
                    .on_open_url(move |e| deeplink::handle(&h, &e.urls()));
                // Linux: no installer registered the scheme for an AppImage; the plugin writes the
                // x-scheme-handler .desktop entry itself (the .deb's own entry carries it too). UNVERIFIED on a desktop.
                #[cfg(target_os = "linux")]
                if let Err(e) = app.deep_link().register_all() {
                    tracing::warn!("atherion:// link registration failed: {e}");
                }
                // cold start from a link: kept as pending until the UI takes it (deep_link_take)
                if let Ok(Some(urls)) = app.deep_link().get_current() {
                    deeplink::handle(app.handle(), &urls);
                }
            }
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                let state = window.state::<AppState>();
                save_window_geometry(window, &state);
                // closeBehavior alone decides (launchBehavior = what happens when the game starts)
                let action =
                    close_action(&state.settings.lock().expect("settings lock").close_behavior);
                match action {
                    CloseAction::Minimize => {
                        api.prevent_close();
                        let _ = window.minimize();
                        tracing::info!("close button: minimized (closeBehavior)");
                    }
                    CloseAction::Tray => {
                        // tray mode: the close button hides; "Quit" in the tray menu exits
                        api.prevent_close();
                        let _ = window.hide();
                        tracing::info!("window hidden to tray");
                    }
                    CloseAction::Ask => {
                        api.prevent_close();
                        let _ = window.unminimize();
                        let _ = window.show();
                        let _ = window.set_focus();
                        let _ = window.emit("close-requested", ());
                        tracing::info!("close requested: asking (closeBehavior = ask)");
                    }
                    CloseAction::Quit => tracing::info!("launcher closing"),
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running the Atherion launcher");
}

/// Exclusive lock file in a portable data dir (released when the process exits).
fn portable_lock(local_dir: &std::path::Path) -> std::io::Result<std::fs::File> {
    use fs4::fs_std::FileExt as _;
    std::fs::create_dir_all(local_dir)?;
    let f = std::fs::OpenOptions::new()
        .create(true)
        .truncate(false)
        .write(true)
        .open(local_dir.join("instance.lock"))?;
    if !f.try_lock_exclusive()? {
        return Err(std::io::Error::other("locked"));
    }
    Ok(f)
}

/// Uninstaller option "also delete the game files": every launcher-managed profile loses the files the launcher
/// installed (`bb_client::service::uninstall`, user data WTF/Screenshots/Interface kept); the baseline snapshot
/// and a running game are refused there. Without that answer the uninstaller never calls this (game files stay).
fn uninstall_game_files(s: &settings::Settings) {
    for (id, p) in &s.profiles {
        match bb_client::service::uninstall(std::path::Path::new(&p.path), false) {
            Ok(r) => {
                tracing::info!(profile = %id, path = %p.path, report = ?r, "uninstaller removed the game files")
            }
            Err(e) => {
                tracing::warn!(profile = %id, path = %p.path, error = %e, "uninstaller could not remove the game files")
            }
        }
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn close_button_follows_close_behavior_only() {
        use super::{CloseAction, close_action};
        assert_eq!(close_action("ask"), CloseAction::Ask);
        assert_eq!(close_action("close"), CloseAction::Quit);
        assert_eq!(close_action("minimize"), CloseAction::Minimize);
        assert_eq!(close_action("tray"), CloseAction::Tray);
    }

    /// Every shell command is registered, named in build.rs (permissions) and allowed in the capability.
    #[test]
    fn commands_registered_in_build_and_capability() {
        let lib = include_str!("lib.rs");
        let build = include_str!("../build.rs");
        let cap = include_str!("../capabilities/default.json");
        let start = lib.find("generate_handler![").unwrap();
        let end = start + lib[start..].find(']').unwrap();
        let names: Vec<&str> = lib[start + 18..end]
            .split(',')
            .map(|n| n.trim())
            .filter(|n| !n.is_empty())
            .map(|n| n.rsplit("::").next().unwrap())
            .collect();
        assert!(names.len() > 50 && names.contains(&"app_quit"));
        for n in names {
            assert!(
                build.contains(&format!("\"{n}\"")),
                "{n} missing in build.rs"
            );
            let perm = format!("\"allow-{}\"", n.replace('_', "-"));
            assert!(
                cap.contains(&perm),
                "{perm} missing in capabilities/default.json"
            );
        }
    }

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

    /// The shell CSP (tauri.conf.json) lets images and media (hero loops, D-036) come from the bbart scheme
    /// only, and matches ui-v3's svelte.config.js for both directives.
    #[test]
    fn csp_allows_art_images_and_media_from_bbart_only() {
        let conf: serde_json::Value =
            serde_json::from_str(include_str!("../tauri.conf.json")).unwrap();
        let csp = conf["app"]["security"]["csp"].as_str().unwrap();
        let dir = |name: &str| -> Vec<String> {
            csp.split(';')
                .map(str::trim)
                .find_map(|d| {
                    d.strip_prefix(name)
                        .map(|r| r.split_whitespace().map(String::from).collect())
                })
                .unwrap_or_else(|| panic!("{name} missing in {csp}"))
        };
        assert_eq!(dir("media-src "), ["'self'", "http://bbart.localhost"]);
        assert_eq!(
            dir("img-src "),
            [
                "'self'",
                "data:",
                "blob:",
                "http://bbart.localhost",
                "http://bbmodel.localhost"
            ]
        );
        // armory 3D: the GLB comes from the bbmodel scheme, its embedded textures are unpacked through blob: URLs
        assert_eq!(
            dir("connect-src "),
            [
                "ipc:",
                "http://ipc.localhost",
                "http://bbmodel.localhost",
                "blob:"
            ]
        );
        assert_eq!(dir("default-src "), ["'self'"]);
        assert!(
            !csp.contains("unsafe-inline") && !csp.contains('*'),
            "{csp}"
        );
        let svelte = include_str!("../../ui-v3/svelte.config.js");
        assert!(
            svelte.contains(r#""media-src": ["self", "http://bbart.localhost"]"#),
            "ui-v3 svelte.config.js media-src differs from the shell CSP"
        );
        assert!(
            svelte.contains(r#""img-src": ["self", "data:", "blob:", "http://bbart.localhost", "http://bbmodel.localhost"]"#)
                && svelte.contains(r#""connect-src": ["self", "ipc:", "http://ipc.localhost", "http://bbmodel.localhost", "blob:"]"#),
            "ui-v3 svelte.config.js img-src / connect-src differ from the shell CSP"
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
        // The one exception: the owner's Atherion logo art (not client art), `brand/atherion-{crest,emblem}-<n>.webp`,
        // only when byte-identical to the committed brand kit (repo brand/atherion/web/).
        let kit = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../brand/atherion/web");
        let brand_name = |rel: &str| -> Option<String> {
            let name = rel.trim_start_matches('/').strip_prefix("brand/")?;
            let ok = (name.starts_with("atherion-crest-") || name.starts_with("atherion-emblem-"))
                && name.ends_with(".webp")
                && !name.contains('/');
            ok.then(|| name.to_string())
        };
        let brand_ok = |rel: &str, bytes: &[u8]| -> bool {
            brand_name(rel).is_some_and(|n| std::fs::read(kit.join(n)).is_ok_and(|k| k == bytes))
        };
        let dist = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../ui-v3/build");
        let mut files = 0;
        let mut brand_files = 0;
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
                let bytes = std::fs::read(&p).unwrap();
                if brand_ok(&rel, &bytes) {
                    brand_files += 1;
                    continue;
                }
                assert!(
                    !bad_name(&rel),
                    "client art or raster image in the bundle: {rel}"
                );
                assert!(!bad_magic(&bytes), "image bytes in the bundle: {rel}");
            }
        }
        assert!(files > 0);
        eprintln!("brand files (identical to brand/atherion/web): {brand_files}");
        #[cfg(not(dev))]
        {
            let ctx: tauri::Context<tauri::Wry> = tauri::generate_context!();
            let keys: Vec<String> = ctx.assets().iter().map(|(k, _)| k.to_string()).collect();
            assert!(
                keys.iter().any(|k| k.ends_with("index.html")),
                "assets embedded: {keys:?}"
            );
            for k in &keys {
                if let Some(n) = brand_name(k) {
                    let embedded = ctx
                        .assets()
                        .get(&k.as_str().into())
                        .expect("embedded asset");
                    assert!(
                        std::fs::read(kit.join(&n)).is_ok_and(|b| b == embedded.as_ref()),
                        "brand asset differs from brand/atherion/web: {k}"
                    );
                    continue;
                }
                assert!(!bad_name(k), "client art embedded in the app: {k}");
            }
            eprintln!("embedded assets checked: {}", keys.len());
        }
    }

    /// D-032 / D-010 for the installer (P16.6): the committed config bundles no resources at all (build-launcher.ps1
    /// adds exactly tools/mpqcli.exe + feed.json), and when an NSIS build exists, the generated installer script
    /// packs only the allow-listed files. tools/publish/check-installer.ps1 additionally installs the real
    /// installer into a temp folder and scans every installed file's bytes.
    #[test]
    fn installer_contains_no_client_art() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
        let conf: serde_json::Value =
            serde_json::from_str(include_str!("../tauri.conf.json")).unwrap();
        assert!(
            conf["bundle"].get("resources").is_none(),
            "tauri.conf.json must not bundle resources; build-launcher.ps1 adds the allow-list"
        );
        assert_eq!(conf["bundle"]["targets"], serde_json::json!(["nsis"]));
        assert_eq!(
            conf["bundle"]["windows"]["nsis"]["installMode"],
            "currentUser"
        );
        let nsi = root.join("../target/release/nsis/x64/installer.nsi");
        let Ok(text) = std::fs::read_to_string(&nsi) else {
            eprintln!("no NSIS build at {}; config checked only", nsi.display());
            return;
        };
        let mut packed = vec![];
        for line in text.lines().map(str::trim) {
            // `File "<src>"` (main binary) and `File /a "/oname=<dst>" "<src>"` (resources / binaries)
            if let Some(rest) = line.strip_prefix("File ") {
                let dst = rest
                    .split("/oname=")
                    .nth(1)
                    .map(|r| r.split('"').next().unwrap_or("").to_string())
                    .unwrap_or_else(|| "<main binary>".into());
                packed.push(dst.replace('\\', "/"));
            }
        }
        assert!(!packed.is_empty(), "no File lines in {}", nsi.display());
        for p in &packed {
            let l = p.to_ascii_lowercase();
            assert!(
                [
                    "<main binary>",
                    "tools/mpqcli.exe",
                    "feed.json",
                    // Microsoft's WebView2 setup, unpacked to %TEMP% only when WebView2 is missing (lines under
                    // !if INSTALLWEBVIEW2MODE; with downloadBootstrapper only the small bootstrapper is defined)
                    "$temp/microsoftedgewebview2setup.exe",
                    "$temp/microsoftedgewebview2runtimeinstaller.exe",
                ]
                .contains(&l.as_str()),
                "installer packs a file outside the allow-list: {p}"
            );
        }
        eprintln!("installer packs: {packed:?}");
    }
}
