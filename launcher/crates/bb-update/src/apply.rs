//! Staging, journaled transactional apply (§3.7) and crash recovery (§3.8).

use std::path::Path;
use std::time::Duration;

use serde::{Deserialize, Serialize};

use crate::error::{Error, IoCtx, Result};
use crate::failpoint::Failpoints;
use crate::fsx;
use crate::plan::{Op, Plan, Source};
use crate::state::Meta;

pub const JOURNAL_SCHEMA: u32 = 1;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Phase {
    Applying,
    Committed,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct JournalEntry {
    pub n: usize,
    pub path: String,
    pub op: Op,
    pub existed: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub sha256: Option<String>,
}

/// `transaction.json`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Journal {
    pub schema: u32,
    pub id: String,
    pub phase: Phase,
    pub from_version: Option<String>,
    pub to_version: String,
    pub created_dirs: Vec<String>,
    pub entries: Vec<JournalEntry>,
}

#[derive(Debug, Clone)]
pub struct ApplyOptions {
    pub rename_retries: u32,
    pub rename_delay: Duration,
    pub allow_hardlinks: bool,
    pub failpoints: Failpoints,
}

impl Default for ApplyOptions {
    fn default() -> Self {
        Self {
            rename_retries: 3,
            rename_delay: Duration::from_millis(500),
            allow_hardlinks: true,
            failpoints: Failpoints::default(),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Recovery {
    /// No journal.
    Nothing,
    /// `applying` journal: the old release was restored exactly.
    RolledBack,
    /// `committed` journal: the new release was finished exactly.
    Completed,
}

fn write_journal(meta: &Meta, j: &Journal) -> Result<()> {
    fsx::atomic_write_json(&meta.journal(), j)
}

pub fn read_journal(meta: &Meta) -> Result<Option<Journal>> {
    match std::fs::read(meta.journal()) {
        Ok(b) => {
            let j: Journal = serde_json::from_slice(&b).map_err(|_| Error::JournalCorrupt)?;
            if j.schema != JOURNAL_SCHEMA {
                return Err(Error::JournalCorrupt);
            }
            Ok(Some(j))
        }
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(e).ctx(meta.journal()),
    }
}

/// Link/copy every add/replace source to `stage/<n>`, build the journal entries.
pub fn stage(
    meta: &Meta,
    plan: &Plan,
    opts: &ApplyOptions,
) -> Result<(Vec<JournalEntry>, Vec<String>)> {
    fsx::remove_dir_all_if_exists(&meta.stage())?;
    std::fs::create_dir_all(meta.stage()).ctx(meta.stage())?;
    let mut entries = vec![];
    let mut dirs: Vec<String> = vec![];
    for (n, c) in plan.changes().enumerate() {
        let target = meta.target(&c.path);
        let existed = target.is_file();
        if matches!(c.op, Op::Add | Op::Replace) {
            let sha = c.sha256.as_deref().expect("content");
            let src = match &c.source {
                Some(Source::Local(p)) => p.clone(),
                _ => meta.object(sha),
            };
            let dst = meta.stage().join(n.to_string());
            fsx::link_or_copy(
                &src,
                &dst,
                opts.allow_hardlinks && plan.hard_links && c.linkable,
            )?;
            let len = std::fs::metadata(&dst).ctx(&dst)?.len();
            if len != c.size {
                return Err(Error::StageMismatch(c.path.clone()));
            }
            // Directories that the apply will create (outermost first).
            let segs: Vec<&str> = c.path.split('/').collect();
            for i in 1..segs.len() {
                let d = segs[..i].join("/");
                if !meta.target(&d).is_dir() && !dirs.contains(&d) {
                    dirs.push(d);
                }
            }
        }
        entries.push(JournalEntry {
            n,
            path: c.path.clone(),
            op: c.op,
            existed,
            sha256: c.sha256.clone(),
        });
    }
    opts.failpoints.check("staged")?;
    Ok((entries, dirs))
}

/// Apply a plan transactionally. Any error other than a simulated crash rolls back to the exact
/// old tree and returns `RolledBack`.
pub fn apply(meta: &Meta, plan: &Plan, opts: &ApplyOptions) -> Result<()> {
    if !plan.needs_state_write {
        return Ok(());
    }
    std::fs::create_dir_all(&meta.dir).ctx(&meta.dir)?;
    let (entries, created_dirs) = stage(meta, plan, opts)?;
    let fp = &opts.failpoints;
    let mut j = Journal {
        schema: JOURNAL_SCHEMA,
        id: uuid::Uuid::new_v4().to_string(),
        phase: Phase::Applying,
        from_version: plan.from_version.clone(),
        to_version: plan.to_version.clone(),
        created_dirs,
        entries,
    };
    write_journal(meta, &j)?;
    fp.check("journal-written")?;

    let run = |j: &mut Journal| -> Result<()> {
        for (i, d) in j.created_dirs.iter().enumerate() {
            let p = meta.target(d);
            std::fs::create_dir_all(&p).ctx(&p)?;
            fp.check(&format!("dir-created:{i}"))?;
        }
        std::fs::create_dir_all(meta.backup()).ctx(meta.backup())?;
        for e in &j.entries {
            let target = meta.target(&e.path);
            if e.existed {
                fsx::rename_retry(
                    &target,
                    &meta.backup().join(e.n.to_string()),
                    opts.rename_retries,
                    opts.rename_delay,
                )?;
                fp.check(&format!("backed-up:{}", e.n))?;
            }
            if matches!(e.op, Op::Add | Op::Replace) {
                fsx::rename_retry(
                    &meta.stage().join(e.n.to_string()),
                    &target,
                    opts.rename_retries,
                    opts.rename_delay,
                )?;
                fp.check(&format!("placed:{}", e.n))?;
            }
        }
        let mut st = plan.new_state.clone();
        for e in &j.entries {
            if matches!(e.op, Op::Add | Op::Replace)
                && let Some(f) = st.files.get_mut(&e.path)
            {
                f.fingerprint = Some(fsx::fingerprint(&meta.target(&e.path))?);
            }
        }
        st.save_to(&meta.state_new())?;
        fp.check("state-new-written")?;
        j.phase = Phase::Committed;
        write_journal(meta, j)?;
        fp.check("journal-committed")?;
        Ok(())
    };
    match run(&mut j) {
        Ok(()) => {}
        Err(e @ Error::Failpoint(_)) => return Err(e),
        Err(e) => {
            tracing::error!("apply failed, rolling back: {e}");
            rollback(meta, &j, &Failpoints::default())?;
            return Err(Error::RolledBack(e.to_string()));
        }
    }
    finish(meta, &j, fp)
}

/// Restore the old release from an `applying` journal. Idempotent.
fn rollback(meta: &Meta, j: &Journal, fp: &Failpoints) -> Result<()> {
    for e in j.entries.iter().rev() {
        let target = meta.target(&e.path);
        let b = meta.backup().join(e.n.to_string());
        if b.exists() {
            fsx::remove_file_if_exists(&target)?;
            std::fs::rename(&b, &target).ctx(&target)?;
            fp.check(&format!("rb-restored:{}", e.n))?;
        } else if !e.existed && matches!(e.op, Op::Add | Op::Replace) && target.exists() {
            fsx::remove_file_if_exists(&target)?;
            fp.check(&format!("rb-removed:{}", e.n))?;
        }
    }
    for d in j.created_dirs.iter().rev() {
        fsx::remove_dir_if_empty(&meta.target(d));
    }
    fsx::remove_file_if_exists(&meta.state_new())?;
    fsx::remove_dir_all_if_exists(&meta.stage())?;
    fsx::remove_dir_all_if_exists(&meta.backup())?;
    fp.check("rb-cleaned")?;
    fsx::remove_file_if_exists(&meta.journal())?;
    fp.check("rb-journal-deleted")?;
    Ok(())
}

/// Finish a `committed` journal: state rename, cleanup, journal delete. Idempotent.
fn finish(meta: &Meta, j: &Journal, fp: &Failpoints) -> Result<()> {
    if meta.state_new().exists() {
        std::fs::rename(meta.state_new(), meta.state()).ctx(meta.state())?;
        fsx::fsync_dir(&meta.dir)?;
    }
    fp.check("state-renamed")?;
    let ver = j.from_version.clone().unwrap_or_else(|| "unknown".into());
    for e in &j.entries {
        let b = meta.backup().join(e.n.to_string());
        if e.op == Op::Preserve && b.exists() {
            let dst = fsx::rel_path(&meta.preserved().join(&ver), &e.path);
            if let Some(d) = dst.parent() {
                std::fs::create_dir_all(d).ctx(d)?;
            }
            fsx::remove_file_if_exists(&dst)?;
            std::fs::rename(&b, &dst).ctx(&dst)?;
        }
    }
    fp.check("preserved")?;
    fsx::remove_dir_all_if_exists(&meta.backup())?;
    fsx::remove_dir_all_if_exists(&meta.stage())?;
    for e in &j.entries {
        if let Some(sha) = &e.sha256 {
            fsx::remove_file_if_exists(&meta.object(sha))?;
        }
    }
    // Deleting the .obj links changes the placed files' NTFS change time: refresh the
    // fingerprints so the next check takes the fast path (a crash here only costs a re-hash).
    refresh_fingerprints(meta, j)?;
    fp.check("cleaned")?;
    fsx::remove_file_if_exists(&meta.journal())?;
    fp.check("journal-deleted")?;
    Ok(())
}

fn refresh_fingerprints(meta: &Meta, j: &Journal) -> Result<()> {
    let Some(mut st) = crate::state::State::load(meta)? else {
        return Ok(());
    };
    if st.version != j.to_version {
        return Ok(());
    }
    let mut changed = false;
    for e in &j.entries {
        if !matches!(e.op, Op::Add | Op::Replace) {
            continue;
        }
        if let Some(f) = st.files.get_mut(&e.path)
            && let Ok(fpr) = fsx::fingerprint(&meta.target(&e.path))
            && f.fingerprint.as_ref() != Some(&fpr)
        {
            f.fingerprint = Some(fpr);
            changed = true;
        }
    }
    if changed {
        st.save_to(&meta.state())?;
    }
    Ok(())
}

/// Crash recovery (§3.8). Runs at start and before every check.
pub fn recover(root: &Path, fp: &Failpoints) -> Result<Recovery> {
    let meta = Meta::new(root);
    let Some(j) = read_journal(&meta)? else {
        return Ok(Recovery::Nothing);
    };
    match j.phase {
        Phase::Applying => {
            rollback(&meta, &j, fp)?;
            Ok(Recovery::RolledBack)
        }
        Phase::Committed => {
            finish(&meta, &j, fp)?;
            Ok(Recovery::Completed)
        }
    }
}
