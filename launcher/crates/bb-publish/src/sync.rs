//! `bb-publish sync` (§4.3): copy a feed directory to another feed root in the order that keeps
//! every client consistent: objects → releases → history → aux files → channel pointers (last).
//!
//! Targets: a local / UNC directory (copied by this binary) or an rsync destination
//! (`user@host:/path`, `rsync://…`; runs the system `rsync`, Linux/P17). Nothing is ever deleted on
//! the target (`gc` is a separate, explicit step) except a scheduled pointer
//! (`channels/<ch>.scheduled.json`, §3.13) that the source no longer has (gone live or unscheduled), so a
//! cancelled release cannot go live on the target; dot-files (e.g. `.publish-cache.json`, which
//! holds local source paths) and `*.tmp` files are never sent, and an existing object of the right
//! size is never re-sent (objects are immutable, content-addressed).
//!
//! Sub-feeds (`SUB_FEEDS`, today `launcher-art/`, D-036) are complete feeds of their own below the
//! game feed root. A sync sends each one present (same order, its own `channels` last) **before** the
//! game feed, so `bb-publish sync` mirrors everything a launcher reads from that host.

use std::path::{Path, PathBuf};
use std::process::Command;

use serde::Serialize;

use crate::error::{PublishError, Result, io};
use crate::feeddir::FeedDir;

/// Upload order (§4.3). `channels` must stay last.
pub const ORDER: [&str; 8] = [
    "objects", "releases", "history", "realm", "news", "keys", "launcher", "channels",
];

/// Feeds below the game feed root that a sync carries along (launcher-art sub-feed, D-036).
pub const SUB_FEEDS: [&str; 1] = ["launcher-art"];

/// The sub-feeds present in `feed` (a directory with `channels/`).
pub fn sub_feeds(feed: &FeedDir) -> Vec<(&'static str, FeedDir)> {
    SUB_FEEDS
        .iter()
        .filter(|s| feed.root.join(s).join("channels").is_dir())
        .map(|s| (*s, FeedDir::new(&feed.root.join(s))))
        .collect()
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum SyncTarget {
    Dir(PathBuf),
    Rsync(String),
}

impl SyncTarget {
    /// The same target one directory down (`<to>/<sub>`).
    pub fn join(&self, sub: &str) -> SyncTarget {
        match self {
            SyncTarget::Dir(p) => SyncTarget::Dir(p.join(sub)),
            SyncTarget::Rsync(d) => SyncTarget::Rsync(format!("{d}/{sub}")),
        }
    }

    pub fn parse(s: &str) -> SyncTarget {
        let is_drive =
            s.len() >= 2 && s.as_bytes()[1] == b':' && s.as_bytes()[0].is_ascii_alphabetic();
        if s.starts_with("rsync://") || (!is_drive && !s.starts_with('\\') && s.contains(':')) {
            SyncTarget::Rsync(s.trim_end_matches('/').to_string())
        } else {
            SyncTarget::Dir(PathBuf::from(s))
        }
    }
}

#[derive(Debug, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SyncReport {
    /// (section, files sent, bytes sent)
    pub sections: Vec<(String, usize, u64)>,
    pub skipped_existing_objects: usize,
    pub dry_run: bool,
}

impl SyncReport {
    pub fn print(&self) {
        for (s, n, b) in &self.sections {
            println!("  {s:<9} {n:>7} files {b:>15} bytes");
        }
        println!(
            "sync{}: {} objects already present on the target",
            if self.dry_run { " [dry run]" } else { "" },
            self.skipped_existing_objects
        );
    }
}

fn hidden(name: &str) -> bool {
    name.starts_with('.') || name.ends_with(".tmp")
}

/// Every regular file below `dir`, relative with `/`, skipping hidden names at any depth.
fn files_below(dir: &Path) -> Result<Vec<(String, PathBuf, u64)>> {
    let mut out = vec![];
    if !dir.is_dir() {
        return Ok(out);
    }
    let walker = walkdir::WalkDir::new(dir)
        .follow_links(false)
        .sort_by_file_name()
        .into_iter()
        .filter_entry(|e| e.depth() == 0 || !hidden(&e.file_name().to_string_lossy()));
    for e in walker {
        let e = e.map_err(io(dir.display()))?;
        if e.file_type().is_symlink() {
            return Err(PublishError::Validation(format!(
                "symlink in feed: {}",
                e.path().display()
            )));
        }
        if !e.file_type().is_file() {
            continue;
        }
        let rel = e
            .path()
            .strip_prefix(dir)
            .expect("below dir")
            .to_string_lossy()
            .replace('\\', "/");
        let len = e.metadata().map_err(io(e.path().display()))?.len();
        out.push((rel, e.path().to_path_buf(), len));
    }
    Ok(out)
}

fn copy_atomic(src: &Path, dst: &Path) -> Result<()> {
    if let Some(p) = dst.parent() {
        std::fs::create_dir_all(p).map_err(io(p.display()))?;
    }
    let tmp = PathBuf::from(format!("{}.sync.tmp", dst.display()));
    // stream copy (not fs::copy): objects are read-only in the feed and that attribute must not
    // make the tmp file unflushable; the target's permissions are its own business
    {
        let mut r = std::fs::File::open(src).map_err(io(src.display()))?;
        let mut w = std::fs::File::create(&tmp).map_err(io(tmp.display()))?;
        std::io::copy(&mut r, &mut w).map_err(io(tmp.display()))?;
        w.sync_all().map_err(io(tmp.display()))?;
    }
    if dst.exists() {
        // replacing an aux file / pointer; clear a read-only bit first
        if let Ok(md) = std::fs::metadata(dst) {
            let mut p = md.permissions();
            #[allow(clippy::permissions_set_readonly_false)]
            p.set_readonly(false);
            let _ = std::fs::set_permissions(dst, p);
        }
    }
    std::fs::rename(&tmp, dst).map_err(io(dst.display()))
}

/// Delete `<ch>.scheduled.json` (+ `.sig`) in `to` when `from` has no such file. Returns files removed.
fn remove_stale_scheduled(from: &Path, to: &Path, dry_run: bool) -> Result<usize> {
    let Ok(rd) = std::fs::read_dir(to) else {
        return Ok(0);
    };
    let mut n = 0;
    for e in rd.flatten() {
        let name = e.file_name().to_string_lossy().to_string();
        let ptr = name.strip_suffix(".sig").unwrap_or(&name);
        if ptr.ends_with(".scheduled.json") && !from.join(ptr).exists() {
            if !dry_run {
                std::fs::remove_file(e.path()).map_err(io(e.path().display()))?;
            }
            n += 1;
        }
    }
    Ok(n)
}

fn same_file(src: &Path, dst: &Path) -> bool {
    match (std::fs::read(src), std::fs::read(dst)) {
        (Ok(a), Ok(b)) => a == b,
        _ => false,
    }
}

/// Copy the feed to `target`. The source feed should pass `verify` first (the CLI does that).
pub fn sync(feed: &FeedDir, target: &SyncTarget, dry_run: bool) -> Result<SyncReport> {
    if !feed.root.join("channels").is_dir() {
        return Err(PublishError::Validation(format!(
            "{} is not a feed (no channels/)",
            feed.root.display()
        )));
    }
    let mut rep = SyncReport {
        dry_run,
        ..Default::default()
    };
    // sub-feeds first (each complete with its own pointers), then the game feed
    for (name, sub) in sub_feeds(feed) {
        let r = sync_one(&sub, &target.join(name), dry_run)?;
        rep.sections.extend(
            r.sections
                .into_iter()
                .map(|(s, n, b)| (format!("{name}/{s}"), n, b)),
        );
        rep.skipped_existing_objects += r.skipped_existing_objects;
    }
    let r = sync_one(feed, target, dry_run)?;
    rep.sections.extend(r.sections);
    rep.skipped_existing_objects += r.skipped_existing_objects;
    Ok(rep)
}

/// One feed (no sub-feeds): `ORDER`, channels last.
fn sync_one(feed: &FeedDir, target: &SyncTarget, dry_run: bool) -> Result<SyncReport> {
    let mut rep = SyncReport {
        dry_run,
        ..Default::default()
    };
    match target {
        SyncTarget::Dir(to) => {
            let norm = |p: &Path| {
                std::path::absolute(p).map(|a| PathBuf::from(a.to_string_lossy().to_lowercase()))
            };
            if let (Ok(a), Ok(b)) = (norm(&feed.root), norm(to))
                && (b.starts_with(&a) || a.starts_with(&b))
            {
                return Err(PublishError::Validation(
                    "sync target overlaps the source feed".into(),
                ));
            }
            for sec in ORDER {
                let mut n = 0;
                let mut bytes = 0;
                for (rel, src, len) in files_below(&feed.root.join(sec))? {
                    let dst = to.join(sec).join(&rel);
                    let present = std::fs::metadata(&dst).ok().map(|m| m.len());
                    let skip = if sec == "objects" {
                        present == Some(len)
                    } else {
                        present == Some(len) && same_file(&src, &dst)
                    };
                    if skip {
                        if sec == "objects" {
                            rep.skipped_existing_objects += 1;
                        }
                        continue;
                    }
                    if !dry_run {
                        copy_atomic(&src, &dst)?;
                    }
                    n += 1;
                    bytes += len;
                }
                if sec == "channels" {
                    n += remove_stale_scheduled(&feed.root.join(sec), &to.join(sec), dry_run)?;
                }
                rep.sections.push((sec.to_string(), n, bytes));
            }
        }
        SyncTarget::Rsync(dest) => {
            for sec in ORDER {
                let src = feed.root.join(sec);
                if !src.is_dir() {
                    continue;
                }
                let mut c = Command::new("rsync");
                c.args(["-rt", "--mkpath", "--exclude=.*", "--exclude=*.tmp"]);
                if sec == "objects" {
                    c.arg("--ignore-existing");
                } else {
                    c.arg("--checksum");
                }
                if sec == "channels" {
                    // delete only stale scheduled pointers on the target (§3.13), protect everything else
                    c.args([
                        "--delete",
                        "--filter=R /*.scheduled.json",
                        "--filter=R /*.scheduled.json.sig",
                        "--filter=P /**",
                    ]);
                }
                if dry_run {
                    c.arg("--dry-run");
                }
                c.arg("--stats");
                c.arg(format!("{}/", src.display()));
                c.arg(format!("{dest}/{sec}/"));
                let st = c
                    .status()
                    .map_err(|e| PublishError::Io(format!("rsync: {e}")))?;
                if !st.success() {
                    return Err(PublishError::Io(format!("rsync {sec} failed: {st}")));
                }
                let local = files_below(&src)?;
                rep.sections.push((
                    sec.to_string(),
                    local.len(),
                    local.iter().map(|f| f.2).sum(),
                ));
            }
        }
    }
    Ok(rep)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn target_parse() {
        assert_eq!(
            SyncTarget::parse("E:\\feed"),
            SyncTarget::Dir(PathBuf::from("E:\\feed"))
        );
        assert_eq!(
            SyncTarget::parse("\\\\nas\\feed"),
            SyncTarget::Dir(PathBuf::from("\\\\nas\\feed"))
        );
        assert_eq!(
            SyncTarget::parse("/srv/feed"),
            SyncTarget::Dir(PathBuf::from("/srv/feed"))
        );
        assert_eq!(
            SyncTarget::parse("bb@prod:/srv/feed/"),
            SyncTarget::Rsync("bb@prod:/srv/feed".into())
        );
        assert_eq!(
            SyncTarget::parse("rsync://prod/feed"),
            SyncTarget::Rsync("rsync://prod/feed".into())
        );
    }
}
