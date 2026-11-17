//! Bronzebeard update engine (LAUNCHER.md §3). Tauri-free so the publisher and tests reuse it
//! on Windows and Linux.

pub mod apply;
pub mod download;
pub mod engine;
pub mod error;
pub mod failpoint;
pub mod feed;
pub mod fsx;
pub mod plan;
pub mod predownload;
pub mod state;
pub mod tlspin;
pub mod trust;

pub use error::{Error, Result};

/// Current UTC time as RFC 3339 (`2026-11-11T12:00:00Z`).
pub fn now_rfc3339() -> String {
    let now = time::OffsetDateTime::now_utc()
        .replace_nanosecond(0)
        .expect("valid");
    now.format(&time::format_description::well_known::Rfc3339)
        .expect("formats")
}
