fn main() {
    // `generate_context!` embeds ../ui/build. CI builds the UI first (ci.ps1); a bare
    // `cargo build` on a fresh checkout gets a placeholder page instead of a compile error.
    let dist = std::path::Path::new("../ui/build");
    if !dist.join("index.html").exists() {
        std::fs::create_dir_all(dist).expect("create ui/build");
        std::fs::write(
            dist.join("index.html"),
            "<!doctype html><title>Bronzebeard</title><p>UI not built: run npm ci &amp;&amp; npm run build in launcher/ui.</p>",
        )
        .expect("write placeholder");
    }
    println!("cargo:rerun-if-changed=../ui/build");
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
        ]),
    ))
    .expect("tauri build");
}
