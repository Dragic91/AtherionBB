//! Typed client error `{code, message}` (§3.11). Engine errors keep their `bb_update` code.

use std::path::Path;

use serde::Serialize;

#[derive(Debug, Clone, Serialize, thiserror::Error)]
#[error("{message}")]
pub struct ClientError {
    pub code: &'static str,
    pub message: String,
}

impl ClientError {
    pub fn new(code: &'static str, message: impl Into<String>) -> Self {
        Self {
            code,
            message: message.into(),
        }
    }
    pub fn io(path: &Path, e: std::io::Error) -> Self {
        Self::new("io", format!("{}: {e}", path.display()))
    }
}

impl From<bb_update::Error> for ClientError {
    fn from(e: bb_update::Error) -> Self {
        Self::new(e.code(), e.to_string())
    }
}

impl From<bb_sign::SignError> for ClientError {
    fn from(e: bb_sign::SignError) -> Self {
        Self::new(e.code(), e.to_string())
    }
}

impl From<bb_manifest::ManifestError> for ClientError {
    fn from(e: bb_manifest::ManifestError) -> Self {
        Self::new(e.code(), e.to_string())
    }
}

pub type Result<T> = std::result::Result<T, ClientError>;
