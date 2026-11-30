//! `<profile>/.bronzebeard/` layout and `state.json` (§3.7).

use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

use bb_manifest::Mode;
use serde::{Deserialize, Serialize};

use crate::error::{Error, IoCtx, Result};
use crate::fsx::{self, Fingerprint};

pub const META_DIR: &str = ".bronzebeard";
pub const STATE_SCHEMA: u32 = 1;

/// Paths inside a profile's metadata dir.
#[derive(Debug, Clone)]
pub struct Meta {
    pub root: PathBuf,
    pub dir: PathBuf,
}

impl Meta {
    pub fn new(root: &Path) -> Self {
        Self {
            root: root.to_path_buf(),
            dir: root.join(META_DIR),
        }
    }
    pub fn state(&self) -> PathBuf {
        self.dir.join("state.json")
    }
    pub fn state_new(&self) -> PathBuf {
        self.dir.join("state.json.new")
    }
    pub fn journal(&self) -> PathBuf {
        self.dir.join("transaction.json")
    }
    pub fn downloads(&self) -> PathBuf {
        self.dir.join("downloads")
    }
    pub fn object(&self, sha: &str) -> PathBuf {
        self.downloads().join(format!("{sha}.obj"))
    }
    pub fn part(&self, sha: &str) -> PathBuf {
        self.downloads().join(format!("{sha}.part"))
    }
    pub fn stage(&self) -> PathBuf {
        self.dir.join("stage")
    }
    pub fn backup(&self) -> PathBuf {
        self.dir.join("backup")
    }
    pub fn preserved(&self) -> PathBuf {
        self.dir.join("preserved")
    }
    pub fn target(&self, rel: &str) -> PathBuf {
        fsx::rel_path(&self.root, rel)
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct StateFile {
    /// Hash of the content the launcher last installed at this path.
    pub sha256: String,
    pub size: u64,
    #[serde(default)]
    pub mode: Mode,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub fingerprint: Option<Fingerprint>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub component: Option<String>,
}

/// What is installed in this profile. `files` is the owned set.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct State {
    pub schema: u32,
    pub channel: String,
    pub version: String,
    pub sequence: u64,
    pub profile: String,
    #[serde(default)]
    pub components: BTreeSet<String>,
    #[serde(default)]
    pub pending_clear_cache: bool,
    /// The installed release's `gameExe` (D-042). Absent (state written before the field, or a release without it)
    /// = Ascension.exe.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub game_exe: Option<bb_manifest::GameExe>,
    pub updated_at: String,
    pub files: BTreeMap<String, StateFile>,
}

impl State {
    pub fn load(meta: &Meta) -> Result<Option<State>> {
        let p = meta.state();
        match std::fs::read(&p) {
            Ok(b) => {
                let s: State = serde_json::from_slice(&b).map_err(|_| Error::StateCorrupt)?;
                if s.schema != STATE_SCHEMA {
                    return Err(Error::StateCorrupt);
                }
                Ok(Some(s))
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
            Err(e) => Err(e).ctx(p),
        }
    }

    pub fn save_to(&self, path: &Path) -> Result<()> {
        fsx::atomic_write_json(path, self)
    }
}
