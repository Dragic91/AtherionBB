use thiserror::Error;

/// Publisher error; `exit_code()` follows LAUNCHER.md §4.3 (0 ok, 1 validation, 2 IO, 3 signing,
/// 4 feed inconsistent).
#[derive(Debug, Error)]
pub enum PublishError {
    #[error("validation: {0}")]
    Validation(String),
    #[error("io: {0}")]
    Io(String),
    #[error("signing: {0}")]
    Signing(String),
    #[error("feed inconsistent: {0}")]
    Inconsistent(String),
}

impl PublishError {
    pub fn exit_code(&self) -> i32 {
        match self {
            PublishError::Validation(_) => 1,
            PublishError::Io(_) => 2,
            PublishError::Signing(_) => 3,
            PublishError::Inconsistent(_) => 4,
        }
    }
}

pub type Result<T> = std::result::Result<T, PublishError>;

pub(crate) fn io<E: std::fmt::Display>(
    ctx: impl std::fmt::Display,
) -> impl FnOnce(E) -> PublishError {
    move |e| PublishError::Io(format!("{ctx}: {e}"))
}

impl From<bb_manifest::ManifestError> for PublishError {
    fn from(e: bb_manifest::ManifestError) -> Self {
        PublishError::Validation(e.to_string())
    }
}

impl From<bb_sign::keyfile::KeyFileError> for PublishError {
    fn from(e: bb_sign::keyfile::KeyFileError) -> Self {
        PublishError::Signing(e.to_string())
    }
}

impl From<bb_update::Error> for PublishError {
    fn from(e: bb_update::Error) -> Self {
        PublishError::Io(e.to_string())
    }
}
