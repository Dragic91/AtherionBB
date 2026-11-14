//! diff / promote / rollback / verify / list / gc / keygen / sign-file (§4.3).

use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::path::{Path, PathBuf};

use bb_manifest::Manifest;
use bb_sign::TrustedKeys;
use serde::Serialize;

use crate::error::{PublishError, Result, io};
use crate::feeddir::{FeedDir, Signer};

// ------------------------------------------------------------------------------------------ diff

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DiffReport {
    pub from: Option<String>,
    pub to: String,
    pub added: Vec<String>,
    pub changed: Vec<String>,
    pub removed: Vec<String>,
    pub mode_changes: Vec<String>,
    pub origins: BTreeMap<String, usize>,
    pub new_object_bytes: u64,
}

pub fn diff(feed: &FeedDir, old: Option<&Manifest>, new: &Manifest) -> DiffReport {
    let o: HashMap<&str, &bb_manifest::FileEntry> = old
        .map(|m| m.files.iter().map(|f| (f.path.as_str(), f)).collect())
        .unwrap_or_default();
    let n: HashMap<&str, &bb_manifest::FileEntry> =
        new.files.iter().map(|f| (f.path.as_str(), f)).collect();
    let mut r = DiffReport {
        from: old.map(|m| m.version.clone()),
        to: new.version.clone(),
        ..Default::default()
    };
    let mut seen = HashSet::new();
    for f in &new.files {
        *r.origins.entry(f.origin.as_str().into()).or_default() += 1;
        match o.get(f.path.as_str()) {
            None => r.added.push(f.path.clone()),
            Some(p) => {
                if p.sha256 != f.sha256 {
                    r.changed.push(f.path.clone());
                }
                if p.mode() != f.mode() || p.linkable() != f.linkable() {
                    r.mode_changes
                        .push(format!("{}: {:?} → {:?}", f.path, p.mode(), f.mode()));
                }
            }
        }
        if seen.insert(&f.sha256) && !feed.has_object(&f.sha256, f.size) {
            r.new_object_bytes += f.size;
        }
    }
    if let Some(m) = old {
        for f in &m.files {
            if !n.contains_key(f.path.as_str()) {
                r.removed.push(f.path.clone());
            }
        }
    }
    r
}

impl DiffReport {
    pub fn print(&self) {
        println!(
            "diff {} → {}",
            self.from.as_deref().unwrap_or("(nothing)"),
            self.to
        );
        for (label, list) in [
            ("added", &self.added),
            ("changed", &self.changed),
            ("removed", &self.removed),
            ("mode", &self.mode_changes),
        ] {
            for p in list {
                println!("  {label:<8} {p}");
            }
        }
        println!(
            "  {} added, {} changed, {} removed, {} mode changes; new object bytes {}",
            self.added.len(),
            self.changed.len(),
            self.removed.len(),
            self.mode_changes.len(),
            self.new_object_bytes
        );
        for (o, c) in &self.origins {
            println!("  origin {o}: {c} files");
        }
    }
}

// ------------------------------------------------------------------------- promote / rollback

fn require_objects(feed: &FeedDir, m: &Manifest) -> Result<()> {
    for f in &m.files {
        if !feed.has_object(&f.sha256, f.size) {
            return Err(PublishError::Inconsistent(format!(
                "object for {} missing",
                f.path
            )));
        }
    }
    Ok(())
}

/// Re-sign release `version` (published on `from`) for channel `to` with the next sequence.
pub fn promote(
    feed: &FeedDir,
    from: &str,
    to: &str,
    version: &str,
    signer: &Signer,
    now: Option<String>,
) -> Result<Manifest> {
    let src = feed
        .release(version)?
        .ok_or_else(|| PublishError::Validation(format!("release {version} not found")))?;
    let on_from = src.channel == from
        || feed.history(from)?.iter().any(|(_, rel)| {
            feed.manifest(rel)
                .ok()
                .flatten()
                .is_some_and(|m| m.version == version)
        });
    if !on_from {
        return Err(PublishError::Validation(format!(
            "release {version} was never published on {from}"
        )));
    }
    require_objects(feed, &src)?;
    let mut m = src;
    m.channel = to.into();
    m.sequence = feed.next_sequence(to)?;
    m.previous_version = feed.channel(to)?.map(|c| c.version);
    m.rollback_of = None;
    m.created_at = now.unwrap_or_else(bb_update::now_rfc3339);
    bb_manifest::validate(&m, &bb_manifest::ValidateOptions::for_product_of(&m))?;
    feed.publish_channel(&m, signer)?;
    Ok(m)
}

/// Publish release `to`'s file list on `channel` as a new sequence with `rollbackOf`.
pub fn rollback(
    feed: &FeedDir,
    channel: &str,
    to: &str,
    signer: &Signer,
    now: Option<String>,
) -> Result<Manifest> {
    let src = feed
        .release(to)?
        .ok_or_else(|| PublishError::Validation(format!("release {to} not found")))?;
    require_objects(feed, &src)?;
    let cur = feed.channel(channel)?;
    let mut m = src;
    m.channel = channel.into();
    m.sequence = feed.next_sequence(channel)?;
    m.previous_version = cur.map(|c| c.version);
    m.rollback_of = Some(to.into());
    m.created_at = now.unwrap_or_else(bb_update::now_rfc3339);
    bb_manifest::validate(&m, &bb_manifest::ValidateOptions::for_product_of(&m))?;
    feed.publish_channel(&m, signer)?;
    Ok(m)
}

// ---------------------------------------------------------------------------------------- verify

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct VerifyReport {
    pub manifests: usize,
    pub objects_checked: usize,
    pub bad_signatures: Vec<String>,
    pub problems: Vec<String>,
}

impl VerifyReport {
    pub fn result(&self) -> Result<()> {
        if !self.bad_signatures.is_empty() {
            return Err(PublishError::Signing(self.bad_signatures.join("; ")));
        }
        if !self.problems.is_empty() {
            return Err(PublishError::Inconsistent(self.problems.join("; ")));
        }
        Ok(())
    }
}

pub fn verify(feed: &FeedDir, keys: &TrustedKeys, deep: bool) -> Result<VerifyReport> {
    let mut r = VerifyReport::default();
    let releases: BTreeSet<String> = feed.release_versions()?.into_iter().collect();
    let mut rels: Vec<(String, bool)> = releases
        .iter()
        .map(|v| (FeedDir::release_rel(v), true))
        .collect();
    for ch in feed.channels()? {
        rels.push((format!("channels/{ch}.json"), true));
        let hist = feed.history(&ch)?;
        for (_, rel) in &hist {
            rels.push((rel.clone(), false));
        }
        // pointer must equal the newest history entry
        if let (Some((_, last)), Some(ptr)) =
            (hist.last(), feed.read(&format!("channels/{ch}.json"))?)
            && feed.read(last)?.as_deref() != Some(&ptr[..])
        {
            r.problems.push(format!(
                "channels/{ch}.json is not the newest history entry"
            ));
        }
    }
    let mut checked: HashSet<String> = HashSet::new();
    for (rel, objects_required) in rels {
        let Some(bytes) = feed.read(&rel)? else {
            r.problems.push(format!("{rel} missing"));
            continue;
        };
        r.manifests += 1;
        let Some(sig) = feed.read(&format!("{rel}.sig"))? else {
            r.bad_signatures.push(format!("{rel}.sig missing"));
            continue;
        };
        if let Err(e) = keys.verify(&bytes, &sig) {
            r.bad_signatures.push(format!("{rel}: {e}"));
            continue;
        }
        let m = match bb_manifest::parse(&bytes).and_then(|m| {
            bb_manifest::validate(&m, &bb_manifest::ValidateOptions::for_product_of(&m)).map(|_| m)
        }) {
            Ok(m) => m,
            Err(e) => {
                r.problems.push(format!("{rel}: {e}"));
                continue;
            }
        };
        // History entries whose release was garbage-collected are audit records only.
        if !objects_required && !releases.contains(&m.version) {
            continue;
        }
        for f in &m.files {
            if !checked.insert(f.sha256.clone()) {
                continue;
            }
            r.objects_checked += 1;
            let p = feed.object(&f.sha256);
            match std::fs::metadata(&p) {
                Err(_) => r
                    .problems
                    .push(format!("{rel}: object {} for {} missing", f.sha256, f.path)),
                Ok(md) if md.len() != f.size => r.problems.push(format!(
                    "{rel}: object {} has size {} not {}",
                    f.sha256,
                    md.len(),
                    f.size
                )),
                Ok(_) if deep => {
                    let h = bb_update::fsx::sha256_file(&p)
                        .map_err(|e| PublishError::Io(e.to_string()))?;
                    if h != f.sha256 {
                        r.problems
                            .push(format!("object {} is corrupt (hash {h})", f.sha256));
                    }
                }
                Ok(_) => {}
            }
        }
    }
    Ok(r)
}

// ------------------------------------------------------------------------------------------ list

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ListEntry {
    pub channel: String,
    pub sequence: u64,
    pub version: String,
    pub created_at: String,
    pub bytes: u64,
    pub rollback_of: Option<String>,
    pub current: bool,
}

pub fn list(feed: &FeedDir) -> Result<Vec<ListEntry>> {
    let mut out = vec![];
    for ch in feed.channels()? {
        let cur = feed.channel(&ch)?.map(|m| m.sequence);
        for (seq, rel) in feed.history(&ch)? {
            if let Some(m) = feed.manifest(&rel)? {
                out.push(ListEntry {
                    channel: ch.clone(),
                    sequence: seq,
                    version: m.version.clone(),
                    created_at: m.created_at.clone(),
                    bytes: m.total_size(),
                    rollback_of: m.rollback_of.clone(),
                    current: cur == Some(seq),
                });
            }
        }
    }
    Ok(out)
}

// -------------------------------------------------------------------------------------------- gc

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct GcReport {
    pub kept_releases: Vec<String>,
    pub removed_releases: Vec<String>,
    pub removed_objects: usize,
    pub removed_bytes: u64,
    pub dry_run: bool,
}

/// Keep the newest `keep` releases (by createdAt, then version) plus every release a channel
/// currently points at; remove other release folders and every object they alone referenced.
pub fn gc(feed: &FeedDir, keep: usize, dry_run: bool) -> Result<GcReport> {
    let mut rel: Vec<Manifest> = vec![];
    for v in feed.release_versions()? {
        if let Some(m) = feed.release(&v)? {
            rel.push(m);
        }
    }
    rel.sort_by(|a, b| {
        b.created_at.cmp(&a.created_at).then_with(|| {
            bb_manifest::parse_version(&b.version).cmp(&bb_manifest::parse_version(&a.version))
        })
    });
    let mut kept: BTreeSet<String> = rel.iter().take(keep).map(|m| m.version.clone()).collect();
    let mut referenced: HashSet<String> = HashSet::new();
    for ch in feed.channels()? {
        if let Some(m) = feed.channel(&ch)? {
            kept.insert(m.version.clone());
            referenced.extend(m.files.iter().map(|f| f.sha256.clone()));
        }
    }
    let mut r = GcReport {
        dry_run,
        ..Default::default()
    };
    for m in &rel {
        if kept.contains(&m.version) {
            referenced.extend(m.files.iter().map(|f| f.sha256.clone()));
            r.kept_releases.push(m.version.clone());
        } else {
            r.removed_releases.push(m.version.clone());
        }
    }
    let objdir = feed.root.join("objects");
    if let Ok(rd) = std::fs::read_dir(&objdir) {
        for e in rd.flatten() {
            let name = e.file_name().to_string_lossy().to_string();
            if bb_manifest::is_sha256_hex(&name) && !referenced.contains(&name) {
                r.removed_objects += 1;
                r.removed_bytes += e.metadata().map(|m| m.len()).unwrap_or(0);
                if !dry_run {
                    std::fs::remove_file(e.path()).map_err(io(name))?;
                }
            }
        }
    }
    if !dry_run {
        for v in &r.removed_releases {
            let d = feed.root.join("releases").join(v);
            std::fs::remove_dir_all(&d).map_err(io(d.display()))?;
        }
    }
    Ok(r)
}

// ------------------------------------------------------------------------------ keygen / sign

pub enum Protection<'a> {
    Dpapi,
    Passphrase { pass: &'a [u8], log_n: u8 },
}

/// New key → `<out>/<key-id>.key.json` (protected) and the public entry.
pub fn keygen(
    key_id: &str,
    out_dir: &Path,
    prot: Protection<'_>,
) -> Result<(PathBuf, bb_sign::PublicKeyEntry)> {
    if !bb_manifest::is_component_id(key_id) {
        return Err(PublishError::Validation(format!(
            "key id {key_id:?} must match ^[a-z0-9][a-z0-9._-]{{0,63}}$"
        )));
    }
    let key = bb_sign::generate_key();
    let f = match prot {
        Protection::Dpapi => bb_sign::keyfile::SecretKeyFile::seal_dpapi(&key, key_id)?,
        Protection::Passphrase { pass, log_n } => {
            bb_sign::keyfile::SecretKeyFile::seal_passphrase(&key, key_id, pass, log_n)?
        }
    };
    let path = out_dir.join(format!("{key_id}.key.json"));
    bb_sign::keyfile::write_key_file(&path, &f)?;
    Ok((path, f.public_entry()))
}

/// Add/replace a public key in a `feed-keys.pub.json` file.
pub fn merge_pub_key(pub_file: &Path, entry: bb_sign::PublicKeyEntry) -> Result<()> {
    let mut f: bb_sign::PublicKeyFile = match std::fs::read(pub_file) {
        Ok(b) => serde_json::from_slice(&b).map_err(|e| PublishError::Validation(e.to_string()))?,
        Err(_) => bb_sign::PublicKeyFile {
            schema: 1,
            keys: vec![],
        },
    };
    f.keys.retain(|k| k.key_id != entry.key_id);
    f.keys.push(entry);
    let mut b = serde_json::to_vec_pretty(&f).expect("serialises");
    b.push(b'\n');
    bb_update::fsx::atomic_write(pub_file, &b).map_err(|e| PublishError::Io(e.to_string()))
}

/// Sign an auxiliary file (realm.json, news.json) in place: writes `<file>.sig`.
pub fn sign_file(file: &Path, signer: &Signer) -> Result<PathBuf> {
    let bytes = std::fs::read(file).map_err(io(file.display()))?;
    serde_json::from_slice::<serde_json::Value>(&bytes)
        .map_err(|e| PublishError::Validation(format!("{} is not JSON: {e}", file.display())))?;
    let sig = bb_sign::sign(&bytes, &signer.key, &signer.key_id).to_json_bytes();
    let out = PathBuf::from(format!("{}.sig", file.display()));
    bb_update::fsx::atomic_write(&out, &sig).map_err(|e| PublishError::Io(e.to_string()))?;
    Ok(out)
}

/// Checks `<file>.sig` (written by [`sign_file`]) against `keys`; returns the signing key id.
pub fn verify_file(file: &Path, keys: &bb_sign::TrustedKeys) -> Result<String> {
    let bytes = std::fs::read(file).map_err(io(file.display()))?;
    let sig_path = PathBuf::from(format!("{}.sig", file.display()));
    let sig = std::fs::read(&sig_path).map_err(io(sig_path.display()))?;
    keys.verify(&bytes, &sig)
        .map_err(|e| PublishError::Signing(format!("{}: {e}", file.display())))
}

/// Offline backup: re-seal a loaded key with a passphrase (scrypt + XChaCha20-Poly1305).
pub fn key_export(signer: &Signer, out: &Path, pass: &[u8]) -> Result<()> {
    if out.exists() {
        return Err(PublishError::Validation(format!(
            "{} exists; refusing to overwrite",
            out.display()
        )));
    }
    let f = bb_sign::keyfile::SecretKeyFile::seal_passphrase(
        &signer.key,
        &signer.key_id,
        pass,
        bb_sign::keyfile::DEFAULT_LOG_N,
    )?;
    bb_sign::keyfile::write_key_file(out, &f)?;
    // read back and open once, so a bad backup is noticed now and not on the day it is needed
    let back = bb_sign::keyfile::read_key_file(out)?;
    let k = back.open(Some(pass))?;
    if k.verifying_key() != signer.key.verifying_key() {
        return Err(PublishError::Signing("backup does not round-trip".into()));
    }
    Ok(())
}
