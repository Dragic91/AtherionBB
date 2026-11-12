//! Bronzebeard publisher (LAUNCHER.md Â§4). Builds on Windows and Linux; shares `bb-manifest`,
//! `bb-sign` and `bb-update` with the launcher.

pub mod build;
pub mod def;
pub mod error;
pub mod feeddir;
pub mod launcher;
pub mod mpq;
pub mod ops;
pub mod sync;

pub use error::{PublishError, Result};
