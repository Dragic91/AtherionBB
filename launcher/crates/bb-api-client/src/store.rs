//! Launcher session storage (LAUNCHER.md §2.3): `%APPDATA%\Bronzebeard\Launcher\session.bin` (the caller passes the
//! path), Windows DPAPI CurrentUser with app entropy `bronzebeard-session-v1`, written atomically (tmp + fsync +
//! rename). Content: session token + expiresAt + account {id, name} + feed token {token, expiresAt, channels} +
//! deviceId (+ device name, last use). Never the password.
//!
//! If DPAPI fails on save, the session is kept in memory for this run only and [`SessionStore::warning`] says so
//! (the UI shows it). A file that DPAPI cannot open (other user / PC, or tampered) is an error, never a session.
//!
//! The device id ([`device_id`]) is a random per-PC id in a plain file beside the session (not secret): it lets the
//! API keep one launcher session per device and survives logout.

use std::fmt;
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};
use zeroize::Zeroizing;

use crate::{Account, FeedToken};

pub const SESSION_ENTROPY: &[u8] = b"bronzebeard-session-v1";
pub const SCHEMA: u32 = 1;

#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct StoredSession {
    pub schema: u32,
    pub session_token: String,
    pub expires_at: String,
    pub account: Account,
    pub feed_token: Option<FeedToken>,
    pub device_id: String,
    #[serde(default)]
    pub device_name: String,
    /// Unix seconds of the last sign-in / switch (saved-accounts list order).
    #[serde(default)]
    pub last_used: i64,
}

impl fmt::Debug for StoredSession {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("StoredSession")
            .field("session_token", &"<redacted>")
            .field("expires_at", &self.expires_at)
            .field("account", &self.account)
            .field("feed_token", &self.feed_token)
            .field("device_id", &self.device_id)
            .field("device_name", &self.device_name)
            .finish()
    }
}

#[derive(Debug, Clone, PartialEq, Eq, thiserror::Error)]
pub enum StoreError {
    #[error("the saved session cannot be opened by this Windows user (DPAPI: {0})")]
    Unprotect(String),
    #[error("the saved session could not be protected with DPAPI ({0})")]
    Protect(String),
    #[error("the saved session is corrupt")]
    Corrupt,
    #[error("session file: {0}")]
    Io(String),
}

/// Read one DPAPI session file. `Ok(None)` = no file.
pub fn read_file(path: &Path) -> Result<Option<StoredSession>, StoreError> {
    let blob = match std::fs::read(path) {
        Ok(b) => b,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(e) => return Err(StoreError::Io(e.to_string())),
    };
    let plain = Zeroizing::new(
        bb_sign::dpapi::unprotect(&blob, SESSION_ENTROPY)
            .map_err(|e| StoreError::Unprotect(e.to_string()))?,
    );
    let s: StoredSession = serde_json::from_slice(&plain).map_err(|_| StoreError::Corrupt)?;
    if s.schema != SCHEMA || s.session_token.is_empty() {
        return Err(StoreError::Corrupt);
    }
    Ok(Some(s))
}

/// Write one DPAPI session file atomically.
pub fn write_file(path: &Path, s: &StoredSession) -> Result<(), StoreError> {
    let plain = Zeroizing::new(serde_json::to_vec(s).map_err(|_| StoreError::Corrupt)?);
    let blob = bb_sign::dpapi::protect(&plain, SESSION_ENTROPY)
        .map_err(|e| StoreError::Protect(e.to_string()))?;
    bb_update::fsx::atomic_write(path, &blob).map_err(|e| StoreError::Io(e.to_string()))
}

/// The active session: on disk (DPAPI) or, when DPAPI failed or "remember me" is off, in memory for this run.
#[derive(Debug)]
pub struct SessionStore {
    path: PathBuf,
    memory: Option<StoredSession>,
    warning: Option<String>,
}

impl SessionStore {
    pub fn new(path: impl Into<PathBuf>) -> Self {
        SessionStore {
            path: path.into(),
            memory: None,
            warning: None,
        }
    }
    pub fn path(&self) -> &Path {
        &self.path
    }
    /// Some(text) while the session lives only in memory because DPAPI failed.
    pub fn warning(&self) -> Option<&str> {
        self.warning.as_deref()
    }
    /// The in-memory session, else the file.
    pub fn load(&self) -> Result<Option<StoredSession>, StoreError> {
        match &self.memory {
            Some(s) => Ok(Some(s.clone())),
            None => read_file(&self.path),
        }
    }
    /// `persist = true`: DPAPI file (falls back to memory + warning if DPAPI fails; returns false then).
    /// `persist = false`: memory only, and any old file is removed. Returns whether the session is on disk.
    pub fn save(&mut self, s: &StoredSession, persist: bool) -> Result<bool, StoreError> {
        if !persist {
            let _ = std::fs::remove_file(&self.path);
            self.memory = Some(s.clone());
            self.warning = None;
            return Ok(false);
        }
        match write_file(&self.path, s) {
            Ok(()) => {
                self.memory = None;
                self.warning = None;
                Ok(true)
            }
            Err(StoreError::Protect(e)) => {
                self.memory = Some(s.clone());
                self.warning = Some(format!(
                    "Windows could not protect the saved sign-in (DPAPI: {e}); you stay signed in until the launcher closes."
                ));
                Ok(false)
            }
            Err(e) => Err(e),
        }
    }
    /// Forget the session (memory and file).
    pub fn clear(&mut self) {
        self.memory = None;
        self.warning = None;
        let _ = std::fs::remove_file(&self.path);
    }
}

/// Random per-PC device id (32 hex characters) in `<dir>/device-id`, created on first use. Not secret.
pub fn device_id(dir: &Path) -> String {
    let p = dir.join("device-id");
    if let Ok(s) = std::fs::read_to_string(&p) {
        let t = s.trim();
        if t.len() == 32 && t.bytes().all(|b| b.is_ascii_hexdigit()) {
            return t.to_ascii_lowercase();
        }
    }
    let mut b = [0u8; 16];
    getrandom::fill(&mut b).expect("OS random generator available");
    let id = hex::encode(b);
    let _ = bb_update::fsx::atomic_write(&p, id.as_bytes());
    id
}
