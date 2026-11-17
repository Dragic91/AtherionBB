//! The static feed directory (§3.2): objects/, releases/<v>/manifest.json, history/<ch>/<seq>.json,
//! channels/<ch>.json — every JSON with a detached `.sig`.

use std::io::{Read, Write};
use std::path::{Path, PathBuf};

use bb_manifest::Manifest;
use bb_sign::ed25519_dalek::SigningKey;
use sha2::{Digest, Sha256};

use crate::error::{PublishError, Result, io};

pub struct Signer {
    pub key: SigningKey,
    pub key_id: String,
}

impl Signer {
    /// Load a protected key file; passphrase from `passphrase` when the file needs one.
    pub fn from_key_file(path: &Path, passphrase: Option<&[u8]>) -> Result<Signer> {
        let f = bb_sign::keyfile::read_key_file(path)?;
        let key = f.open(passphrase)?;
        Ok(Signer {
            key,
            key_id: f.key_id,
        })
    }
}

pub struct FeedDir {
    pub root: PathBuf,
}

impl FeedDir {
    pub fn new(root: &Path) -> Self {
        Self {
            root: root.to_path_buf(),
        }
    }

    pub fn path(&self, rel: &str) -> PathBuf {
        bb_update::fsx::rel_path(&self.root, rel)
    }

    pub fn object(&self, sha: &str) -> PathBuf {
        self.root.join("objects").join(sha)
    }

    pub fn has_object(&self, sha: &str, size: u64) -> bool {
        std::fs::metadata(self.object(sha)).is_ok_and(|m| m.len() == size)
    }

    /// Copy `src` into `objects/<sha>` (tmp + rename), hashing while copying. Returns false if present.
    pub fn put_object(&self, src: &Path, sha: &str, size: u64) -> Result<bool> {
        if self.has_object(sha, size) {
            return Ok(false);
        }
        let dir = self.root.join("objects");
        std::fs::create_dir_all(&dir).map_err(io(dir.display()))?;
        let tmp = dir.join(format!("{sha}.tmp"));
        {
            let mut r = std::fs::File::open(src).map_err(io(src.display()))?;
            let mut w = std::fs::File::create(&tmp).map_err(io(tmp.display()))?;
            let mut h = Sha256::new();
            let mut buf = vec![0u8; 1 << 20];
            loop {
                let n = r.read(&mut buf).map_err(io(src.display()))?;
                if n == 0 {
                    break;
                }
                h.update(&buf[..n]);
                w.write_all(&buf[..n]).map_err(io(tmp.display()))?;
            }
            w.sync_all().map_err(io(tmp.display()))?;
            let got = hex::encode(h.finalize());
            if got != sha {
                drop(w);
                let _ = std::fs::remove_file(&tmp);
                return Err(PublishError::Validation(format!(
                    "{} changed while publishing (hash {got}, expected {sha})",
                    src.display()
                )));
            }
        }
        std::fs::rename(&tmp, self.object(sha)).map_err(io(sha))?;
        Ok(true)
    }

    /// Write `rel` and `rel.sig` atomically (json first, then sig).
    pub fn write_signed(&self, rel: &str, bytes: &[u8], signer: &Signer) -> Result<()> {
        let sig = bb_sign::sign(bytes, &signer.key, &signer.key_id).to_json_bytes();
        bb_update::fsx::atomic_write(&self.path(rel), bytes)
            .map_err(|e| PublishError::Io(e.to_string()))?;
        bb_update::fsx::atomic_write(&self.path(&format!("{rel}.sig")), &sig)
            .map_err(|e| PublishError::Io(e.to_string()))?;
        Ok(())
    }

    pub fn read(&self, rel: &str) -> Result<Option<Vec<u8>>> {
        match std::fs::read(self.path(rel)) {
            Ok(b) => Ok(Some(b)),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
            Err(e) => Err(PublishError::Io(format!("{rel}: {e}"))),
        }
    }

    /// Parse a manifest stored in the feed (structure only; `verify` checks signatures).
    pub fn manifest(&self, rel: &str) -> Result<Option<Manifest>> {
        match self.read(rel)? {
            None => Ok(None),
            Some(b) => {
                Ok(Some(bb_manifest::parse(&b).map_err(|e| {
                    PublishError::Inconsistent(format!("{rel}: {e}"))
                })?))
            }
        }
    }

    pub fn channel(&self, ch: &str) -> Result<Option<Manifest>> {
        self.manifest(&format!("channels/{ch}.json"))
    }

    pub fn release(&self, version: &str) -> Result<Option<Manifest>> {
        self.manifest(&format!("releases/{version}/manifest.json"))
    }

    pub fn release_rel(version: &str) -> String {
        format!("releases/{version}/manifest.json")
    }

    pub fn history_rel(ch: &str, seq: u64) -> String {
        format!("history/{ch}/{seq:08}.json")
    }

    /// Versions under releases/.
    pub fn release_versions(&self) -> Result<Vec<String>> {
        list_dir(&self.root.join("releases"), true)
    }

    /// `(sequence, rel)` of history entries for a channel, ascending.
    pub fn history(&self, ch: &str) -> Result<Vec<(u64, String)>> {
        let mut out: Vec<(u64, String)> = list_dir(&self.root.join("history").join(ch), false)?
            .into_iter()
            .filter_map(|n| {
                let s = n.strip_suffix(".json")?;
                Some((s.parse().ok()?, format!("history/{ch}/{n}")))
            })
            .collect();
        out.sort();
        Ok(out)
    }

    /// Channel names with a pointer (`channels/<ch>.json`); scheduled pointers are not channels.
    pub fn channels(&self) -> Result<Vec<String>> {
        Ok(list_dir(&self.root.join("channels"), false)?
            .into_iter()
            .filter_map(|n| n.strip_suffix(".json").map(str::to_string))
            .filter(|n| !n.contains('.'))
            .collect())
    }

    /// `channels/<ch>.scheduled.json`: a release signed with a future `goLive` (pre-download, §3.13).
    pub fn scheduled_rel(ch: &str) -> String {
        bb_update::predownload::scheduled_rel(ch)
    }

    pub fn scheduled(&self, ch: &str) -> Result<Option<Manifest>> {
        self.manifest(&Self::scheduled_rel(ch))
    }

    /// Channels that have a scheduled pointer.
    pub fn scheduled_channels(&self) -> Result<Vec<String>> {
        Ok(list_dir(&self.root.join("channels"), false)?
            .into_iter()
            .filter_map(|n| n.strip_suffix(".scheduled.json").map(str::to_string))
            .collect())
    }

    /// `channels/.cancelled/`: scheduled pointers removed by `unschedule` (audit; never synced or served).
    pub fn cancelled_dir(&self) -> PathBuf {
        self.root.join("channels").join(".cancelled")
    }

    /// Highest sequence a cancelled scheduled pointer of `ch` used (sequences are never reused).
    fn cancelled_max(&self, ch: &str) -> Result<u64> {
        let pre = format!("{ch}-");
        Ok(list_dir(&self.cancelled_dir(), false)?
            .iter()
            .filter_map(|n| n.strip_prefix(&pre)?.strip_suffix(".json")?.parse().ok())
            .max()
            .unwrap_or(0))
    }

    /// Next channel sequence: above every history entry, the pointer, a scheduled pointer and every
    /// cancelled scheduled pointer of the channel.
    pub fn next_sequence(&self, ch: &str) -> Result<u64> {
        let h = self.history(ch)?.last().map(|(s, _)| *s).unwrap_or(0);
        let c = self.channel(ch)?.map(|m| m.sequence).unwrap_or(0);
        let s = self.scheduled(ch)?.map(|m| m.sequence).unwrap_or(0);
        Ok(h.max(c).max(s).max(self.cancelled_max(ch)?) + 1)
    }

    /// Publish a scheduled release: only `channels/<ch>.scheduled.json` (+ sig). The channel pointer,
    /// history and `releases/` are written at go-live ([`crate::ops::go_live`]).
    pub fn publish_scheduled(&self, m: &Manifest, signer: &Signer) -> Result<()> {
        if m.go_live.is_none() {
            return Err(PublishError::Validation(
                "a scheduled release needs goLive".into(),
            ));
        }
        for f in &m.files {
            if !self.has_object(&f.sha256, f.size) {
                return Err(PublishError::Inconsistent(format!(
                    "object for {} ({}) missing; refusing to schedule a manifest whose objects are absent",
                    f.path, f.sha256
                )));
            }
        }
        self.write_signed(&Self::scheduled_rel(&m.channel), &m.to_json_bytes(), signer)
    }

    /// Copy `rel` + `rel.sig` (exact bytes) to `to` + `to.sig`, json first.
    pub fn copy_signed(&self, rel: &str, to: &str) -> Result<()> {
        for (a, b) in [
            (rel.to_string(), to.to_string()),
            (format!("{rel}.sig"), format!("{to}.sig")),
        ] {
            let bytes = self
                .read(&a)?
                .ok_or_else(|| PublishError::Inconsistent(format!("{a} missing")))?;
            bb_update::fsx::atomic_write(&self.path(&b), &bytes)
                .map_err(|e| PublishError::Io(e.to_string()))?;
        }
        Ok(())
    }

    /// Remove `rel` and then `rel.sig`.
    pub fn remove_signed(&self, rel: &str) -> Result<()> {
        for r in [rel.to_string(), format!("{rel}.sig")] {
            bb_update::fsx::remove_file_if_exists(&self.path(&r))
                .map_err(|e| PublishError::Io(e.to_string()))?;
        }
        Ok(())
    }

    /// Publish a manifest to a channel: history entry, then the channel pointer (written LAST).
    pub fn publish_channel(&self, m: &Manifest, signer: &Signer) -> Result<()> {
        for f in &m.files {
            if !self.has_object(&f.sha256, f.size) {
                return Err(PublishError::Inconsistent(format!(
                    "object for {} ({}) missing; refusing to publish a manifest whose objects are absent",
                    f.path, f.sha256
                )));
            }
        }
        let bytes = m.to_json_bytes();
        self.write_signed(&Self::history_rel(&m.channel, m.sequence), &bytes, signer)?;
        self.write_signed(&format!("channels/{}.json", m.channel), &bytes, signer)?;
        Ok(())
    }
}

fn list_dir(dir: &Path, dirs: bool) -> Result<Vec<String>> {
    let rd = match std::fs::read_dir(dir) {
        Ok(r) => r,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(vec![]),
        Err(e) => return Err(PublishError::Io(format!("{}: {e}", dir.display()))),
    };
    let mut v = vec![];
    for e in rd.flatten() {
        let is_dir = e.file_type().is_ok_and(|t| t.is_dir());
        if is_dir == dirs {
            v.push(e.file_name().to_string_lossy().to_string());
        }
    }
    v.sort();
    Ok(v)
}
