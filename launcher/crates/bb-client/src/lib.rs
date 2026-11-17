//! Bronzebeard client side (LAUNCHER.md §2.2, §2.6, §2.9, §2.12, §6.2): everything that touches a
//! game folder or the game process. Tauri-free: the shell (`src-tauri`) and the `bb-launch` CLI
//! both drive it. Windows-only parts are `cfg(windows)`-gated.
//!
//! Safety rule (§2.2): profile files may be hard links into a read-only seed (the baseline
//! client). Nothing in this crate writes a profile file in place; every write is tmp + rename.

pub mod addons;
pub mod artlayer;
pub mod autologin;
pub mod blp;
pub mod cache;
pub mod clientart;
pub mod diag;
pub mod error;
pub mod folder;
pub mod foreign;
pub mod keys;
pub mod process;
pub mod realmlist;
pub mod service;
pub mod system;
pub mod toggles;
pub mod wine;
pub mod wtf;
pub mod zip;

pub use error::{ClientError, Result};

/// Write `bytes` to `path` via tmp + rename (never in place; clears a read-only target first).
pub(crate) fn replace_file(path: &std::path::Path, bytes: &[u8]) -> Result<()> {
    use std::io::Write;
    let dir = path
        .parent()
        .ok_or_else(|| ClientError::new("internal", "no parent directory"))?;
    std::fs::create_dir_all(dir).map_err(|e| ClientError::io(dir, e))?;
    let tmp = dir.join(format!(
        ".{}.bb-tmp",
        path.file_name()
            .map(|n| n.to_string_lossy())
            .unwrap_or_default()
    ));
    {
        let mut f = std::fs::File::create(&tmp).map_err(|e| ClientError::io(&tmp, e))?;
        f.write_all(bytes).map_err(|e| ClientError::io(&tmp, e))?;
        f.sync_all().map_err(|e| ClientError::io(&tmp, e))?;
    }
    clear_readonly(path);
    std::fs::rename(&tmp, path).map_err(|e| {
        let _ = std::fs::remove_file(&tmp);
        ClientError::io(path, e)
    })
}

pub(crate) fn clear_readonly(path: &std::path::Path) {
    if let Ok(md) = std::fs::metadata(path)
        && md.permissions().readonly()
    {
        let mut p = md.permissions();
        #[allow(clippy::permissions_set_readonly_false)]
        p.set_readonly(false);
        let _ = std::fs::set_permissions(path, p);
    }
}

/// UTC timestamp for file names: `20261111T120000Z`.
pub fn stamp() -> String {
    let fmt = time::macros::format_description!("[year][month][day]T[hour][minute][second]Z");
    time::OffsetDateTime::now_utc()
        .format(&fmt)
        .expect("formats")
}
