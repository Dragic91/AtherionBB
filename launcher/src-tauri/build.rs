fn main() {
    // `generate_context!` embeds the UI named in tauri.conf.json `build.frontendDist` (keep UI_DIST
    // equal to it; today ../ui-v3/build, the next UI changes both). CI builds the UI first
    // (ci.ps1); a bare `cargo build` on a fresh checkout gets a placeholder page instead.
    const UI_DIST: &str = "../ui-v3/build";
    let dist = std::path::Path::new(UI_DIST);
    if !dist.join("index.html").exists() {
        std::fs::create_dir_all(dist).expect("create the UI build dir");
        std::fs::write(
            dist.join("index.html"),
            "<!doctype html><title>Bronzebeard</title><p>UI not built: run npm ci &amp;&amp; npm run build in the UI folder.</p>",
        )
        .expect("write placeholder");
    }
    println!("cargo:rerun-if-changed={UI_DIST}");
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(
        tauri_build::AppManifest::new().commands(&[
            "bootstrap",
            "settings_get",
            "settings_save",
            "open_external",
            "feed_token_set",
            "feed_token_clear",
            "feed_status",
            "engine_state",
            "wizard_probe_folder",
            "wizard_detect_clients",
            "profile_create",
            "profile_remove",
            "engine_check",
            "engine_update",
            "engine_repair",
            "engine_pause",
            "engine_resume",
            "engine_set_bandwidth",
            "engine_verify",
            "rollback_previous",
            "unpin",
            "components_set",
            "addon_set_apply",
            "addons_user",
            "play",
            "cache_clear",
            "foreign_scan",
            "foreign_disable",
            "wtf_backup",
            "wtf_backups_list",
            "wtf_restore",
            "autostart_set",
            "autostart_get",
            "system_info",
            "realm_status",
            "diagnostics_preview",
            "diagnostics_summary",
            "diagnostics_export",
            "open_folder",
            "tray_menu",
            "releases_list",
            "rollback_to",
            "wizard_plan",
            "logs_tail",
            "auth_login",
            "auth_session",
            "auth_logout",
            "auth_refresh",
            "accounts_saved",
            "account_switch",
            "account_forget",
            "account_characters",
            "account_characters_deleted",
            "character_service",
            "character_delete",
            "character_restore",
            "account_stats",
            "account_friends",
            "armory_search",
            "armory_character",
            "db_search",
            "content_get",
            "feed_channels",
            "realm_status_api",
            "client_art_status",
            "client_art_extract",
            "launcher_update_check",
            "launcher_update_status",
            "launcher_update_install",
        ]),
    ))
    .expect("tauri build");
}
