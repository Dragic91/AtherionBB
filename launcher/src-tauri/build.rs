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
        ]),
    ))
    .expect("tauri build");
}
