//! Crash injection for tests (feature `failpoints`). Without the feature `check` is always Ok.

#[cfg(feature = "failpoints")]
use std::sync::Arc;

use crate::error::{Error, Result};

#[cfg(feature = "failpoints")]
pub type Hook = Arc<dyn Fn(&str) -> bool + Send + Sync>;

/// Named points after every apply/recovery step. When the hook returns true for a name, the
/// operation returns `Error::Failpoint` immediately, leaving the disk exactly as a crash would.
#[derive(Clone, Default)]
pub struct Failpoints {
    #[cfg(feature = "failpoints")]
    hook: Option<Hook>,
}

impl Failpoints {
    #[cfg(feature = "failpoints")]
    pub fn new(hook: Hook) -> Self {
        Self { hook: Some(hook) }
    }

    #[inline]
    pub fn check(&self, _name: &str) -> Result<()> {
        #[cfg(feature = "failpoints")]
        if let Some(h) = &self.hook
            && h(_name)
        {
            return Err(Error::Failpoint(_name.to_string()));
        }
        Ok(())
    }
}

impl std::fmt::Debug for Failpoints {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("Failpoints")
    }
}

#[allow(dead_code)]
fn _assert_error_used(e: Error) -> Error {
    e
}
