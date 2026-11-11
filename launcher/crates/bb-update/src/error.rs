use std::path::PathBuf;

use thiserror::Error;

/// Typed engine error. `code()` is what the UI receives (§3.11 `{code, message, details?}`).
#[derive(Debug, Error)]
pub enum Error {
    #[error("IO error at {path}: {source}")]
    Io {
        path: PathBuf,
        #[source]
        source: std::io::Error,
    },
    #[error(transparent)]
    Manifest(#[from] bb_manifest::ManifestError),
    #[error(transparent)]
    Signature(#[from] bb_sign::SignError),
    #[error(
        "manifest sequence {got} is lower than the highest seen ({highest}) for channel {channel}"
    )]
    RollbackRefused {
        channel: String,
        got: u64,
        highest: u64,
    },
    #[error("pinned version {pinned} requested but the feed returned {got}")]
    PinMismatch { pinned: String, got: String },
    #[error("no release published yet")]
    NoRelease,
    #[error("login required (HTTP {0})")]
    Auth(u16),
    #[error("feed busy (HTTP {0})")]
    FeedBusy(u16),
    #[error("feed incomplete: object {0} is missing (404)")]
    FeedIncomplete(String),
    #[error("feed misconfigured: {0}")]
    FeedMisconfigured(String),
    #[error("feed unreachable: {0}")]
    Network(String),
    #[error("download of {sha256} failed after {attempts} attempts: {last}")]
    DownloadFailed {
        sha256: String,
        attempts: u32,
        last: String,
    },
    #[error("object {0} is larger than the manifest says")]
    Oversize(String),
    #[error("not enough disk space: need {needed} bytes, {free} free")]
    DiskSpace { needed: u64, free: u64 },
    #[error("operation paused")]
    Paused,
    #[error("file is locked: {0}")]
    Locked(String),
    #[error("transaction journal is unreadable; repair needed")]
    JournalCorrupt,
    #[error("update failed and was rolled back: {0}")]
    RolledBack(String),
    #[error("state.json is unreadable")]
    StateCorrupt,
    #[error("staged file {0} has the wrong size")]
    StageMismatch(String),
    #[error("internal: {0}")]
    Internal(String),
    /// Simulated crash (feature `failpoints`): returned without any in-process cleanup.
    #[error("failpoint hit: {0}")]
    Failpoint(String),
}

impl Error {
    pub fn code(&self) -> &'static str {
        match self {
            Error::Io { .. } => "io",
            Error::Manifest(e) => e.code(),
            Error::Signature(e) => e.code(),
            Error::RollbackRefused { .. } => "rollback_refused",
            Error::PinMismatch { .. } => "pin_mismatch",
            Error::NoRelease => "no_release",
            Error::Auth(_) => "login_required",
            Error::FeedBusy(_) => "feed_busy",
            Error::FeedIncomplete(_) => "feed_incomplete",
            Error::FeedMisconfigured(_) => "feed_misconfigured",
            Error::Network(_) => "feed_unreachable",
            Error::DownloadFailed { .. } => "download_failed",
            Error::Oversize(_) => "object_oversize",
            Error::DiskSpace { .. } => "disk_space",
            Error::Paused => "paused",
            Error::Locked(_) => "file_locked",
            Error::JournalCorrupt => "repair_needed",
            Error::RolledBack(_) => "rolled_back",
            Error::StateCorrupt => "state_corrupt",
            Error::StageMismatch(_) => "stage_mismatch",
            Error::Internal(_) => "internal",
            Error::Failpoint(_) => "failpoint",
        }
    }
}

pub type Result<T> = std::result::Result<T, Error>;

pub(crate) trait IoCtx<T> {
    fn ctx(self, path: impl Into<PathBuf>) -> Result<T>;
}

impl<T> IoCtx<T> for std::io::Result<T> {
    fn ctx(self, path: impl Into<PathBuf>) -> Result<T> {
        self.map_err(|source| Error::Io {
            path: path.into(),
            source,
        })
    }
}
