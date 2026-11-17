//! Pre-download of a scheduled release (LAUNCHER.md §3.13).
//!
//! The publisher can sign a release with a future `goLive` and publish it as the **scheduled pointer**
//! `channels/<channel>.scheduled.json` (+ `.sig`) next to the channel pointer. The channel pointer is not
//! touched, so a launcher that predates this file never sees the release until the owner moves the pointer.
//!
//! A launcher that knows the file:
//! 1. accepts it only when it is signed, bound to the channel, carries `goLive`, is newer (semver) than the
//!    channel's release and does not lower `highestSequence["<channel>.scheduled"]` ([`accept_scheduled`]);
//! 2. before `goLive` plans it against the profile and downloads the missing objects into
//!    `.bronzebeard/downloads/<sha256>.obj` (streaming SHA-256, resumable `.part`, shared bandwidth limit and
//!    pause), and records them in `.bronzebeard/predownload.json` ([`Record`]). Nothing is staged into the
//!    game folder, so the game never loads unreleased content;
//! 3. at or after `goLive` treats the scheduled release as the channel's current release ([`select`]); the
//!    normal update then finds every object already downloaded ([`crate::plan::Source::Downloaded`]) and applies
//!    without network traffic. If the owner moves the channel pointer to that version first, the same
//!    objects are used the same way.
//!
//! "Now" for the go-live decision is the earlier of the local clock and the feed's `Date` header
//! ([`effective_now`]), so a PC clock set forward cannot apply a release early.

use std::collections::HashSet;
use std::path::PathBuf;

use bb_manifest::Manifest;
use bb_sign::TrustedKeys;
use serde::{Deserialize, Serialize};
use time::OffsetDateTime;

use crate::error::{Error, Result};
use crate::fsx;
use crate::plan::{ObjectReq, Plan, Source};
use crate::state::Meta;
use crate::trust::TrustStore;

pub const RECORD_SCHEMA: u32 = 1;

/// Feed path of the scheduled pointer of `channel`.
pub fn scheduled_rel(channel: &str) -> String {
    format!("channels/{channel}.scheduled.json")
}

/// Anti-rollback key of the scheduled pointer in `trust.json` (separate from the channel's own sequence).
pub fn trust_key(channel: &str) -> String {
    format!("{channel}.scheduled")
}

/// Verify a scheduled pointer against the channel's current release.
///
/// `Ok(None)`: validly signed but not (or no longer) an upcoming release for this channel (its version is not
/// newer than `current`), so it is ignored. `Err`: bad signature, wrong channel / product, no `goLive`, expired,
/// or a lower sequence than a scheduled pointer seen before (replay). Raises `highestSequence["<ch>.scheduled"]`.
pub fn accept_scheduled(
    bytes: &[u8],
    sig: &[u8],
    keys: &TrustedKeys,
    current: &Manifest,
    trust: &mut TrustStore,
    now: OffsetDateTime,
) -> Result<Option<Manifest>> {
    keys.verify(bytes, sig)?;
    let opts = bb_manifest::ValidateOptions {
        expected_channel: Some(current.channel.clone()),
        now: Some(now),
        product: Some(current.product.clone()),
    };
    let m = bb_manifest::parse_validated(bytes, &opts)?;
    if m.go_live.is_none() {
        return Err(Error::FeedMisconfigured(format!(
            "{} has no goLive",
            scheduled_rel(&m.channel)
        )));
    }
    let key = trust_key(&m.channel);
    let highest = trust.highest_sequence.get(&key).copied().unwrap_or(0);
    if m.sequence < highest {
        return Err(Error::RollbackRefused {
            channel: key,
            got: m.sequence,
            highest,
        });
    }
    trust.highest_sequence.insert(key, m.sequence);
    let newer = match (
        bb_manifest::parse_version(&m.version),
        bb_manifest::parse_version(&current.version),
    ) {
        (Some(s), Some(c)) => s > c,
        _ => false,
    };
    Ok(newer.then_some(m))
}

/// The earlier of the local clock and the feed's `Date` header: the go-live decision may be late, never early.
pub fn effective_now(local: OffsetDateTime, server: Option<OffsetDateTime>) -> OffsetDateTime {
    match server {
        Some(s) if s < local => s,
        _ => local,
    }
}

/// Parse an HTTP `Date` header (IMF-fixdate, RFC 9110 §5.6.7), e.g. `Sun, 06 Nov 1994 08:49:37 GMT`.
pub fn parse_http_date(s: &str) -> Option<OffsetDateTime> {
    let fmt = time::macros::format_description!(
        "[weekday repr:short], [day] [month repr:short] [year] [hour]:[minute]:[second] GMT"
    );
    time::PrimitiveDateTime::parse(s.trim(), &fmt)
        .ok()
        .map(|p| p.assume_utc())
}

/// What the launcher should do with a channel release and an optional accepted scheduled one.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Selection {
    /// Nothing scheduled: the channel release is current.
    Channel,
    /// The scheduled release is current (its `goLive` has passed).
    ScheduledLive,
    /// The channel release is current; the scheduled one may be pre-downloaded.
    Upcoming,
}

/// Decide between the channel release and an accepted scheduled release at `now` (see [`effective_now`]).
pub fn select(scheduled: Option<&Manifest>, now: OffsetDateTime) -> Selection {
    match scheduled {
        None => Selection::Channel,
        Some(s) if s.is_live_at(now) => Selection::ScheduledLive,
        Some(_) => Selection::Upcoming,
    }
}

/// `.bronzebeard/predownload.json`: the scheduled release whose objects sit in `downloads/`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Record {
    pub schema: u32,
    pub channel: String,
    pub version: String,
    pub sequence: u64,
    pub go_live: String,
    /// Objects this release needs from the feed (what the plan said when the pre-download started).
    pub objects: Vec<ObjectReq>,
    pub bytes: u64,
    /// Every object is downloaded and hash-verified.
    pub complete: bool,
    pub updated_at: String,
}

impl Record {
    /// Every object of `plan` that comes from the feed or is already downloaded (what go-live will read from
    /// `downloads/`), largest first. `complete` = nothing left to fetch.
    pub fn for_plan(m: &Manifest, plan: &Plan) -> Record {
        let mut seen = HashSet::new();
        let mut objects: Vec<ObjectReq> = plan
            .changes()
            .filter(|c| matches!(c.source, Some(Source::Feed | Source::Downloaded)))
            .filter_map(|c| {
                let sha = c.sha256.clone()?;
                seen.insert(sha.clone()).then_some(ObjectReq {
                    sha256: sha,
                    size: c.size,
                })
            })
            .collect();
        objects.sort_by(|a, b| b.size.cmp(&a.size).then(a.sha256.cmp(&b.sha256)));
        Record {
            schema: RECORD_SCHEMA,
            channel: m.channel.clone(),
            version: m.version.clone(),
            sequence: m.sequence,
            go_live: m.go_live.clone().unwrap_or_default(),
            bytes: objects.iter().map(|o| o.size).sum(),
            objects,
            complete: plan.objects.is_empty(),
            updated_at: crate::now_rfc3339(),
        }
    }

    pub fn path(meta: &Meta) -> PathBuf {
        meta.dir.join("predownload.json")
    }

    /// `None` when absent or unreadable (an unreadable record only costs a re-download).
    pub fn load(meta: &Meta) -> Option<Record> {
        let b = std::fs::read(Self::path(meta)).ok()?;
        serde_json::from_slice::<Record>(&b)
            .ok()
            .filter(|r| r.schema == RECORD_SCHEMA)
    }

    pub fn save(&self, meta: &Meta) -> Result<()> {
        fsx::atomic_write_json(&Self::path(meta), self)
    }

    pub fn is_for(&self, m: &Manifest) -> bool {
        self.channel == m.channel && self.version == m.version && self.sequence == m.sequence
    }

    /// Bytes of the recorded objects already complete in `downloads/` (`.obj`) or partly there (`.part`).
    pub fn bytes_present(&self, meta: &Meta) -> u64 {
        self.objects
            .iter()
            .map(|o| {
                if std::fs::metadata(meta.object(&o.sha256)).is_ok_and(|m| m.len() == o.size) {
                    o.size
                } else {
                    std::fs::metadata(meta.part(&o.sha256))
                        .map(|m| m.len().min(o.size))
                        .unwrap_or(0)
                }
            })
            .sum()
    }
}

/// Hashes a pre-download keeps in `downloads/`: [`crate::engine::prune_parts`] must not delete their `.part`
/// files when an ordinary update (e.g. a hotfix before go-live) runs.
pub fn protected_hashes(meta: &Meta) -> HashSet<String> {
    Record::load(meta)
        .map(|r| r.objects.into_iter().map(|o| o.sha256).collect())
        .unwrap_or_default()
}

/// Forget a pre-download: delete its `.obj` / `.part` files (except hashes in `keep`) and the record.
/// Used when the scheduled release was applied, cancelled or superseded. Returns the bytes freed.
pub fn discard(meta: &Meta, keep: &HashSet<String>) -> Result<u64> {
    let Some(r) = Record::load(meta) else {
        fsx::remove_file_if_exists(&Record::path(meta))?;
        return Ok(0);
    };
    let mut freed = 0;
    for o in &r.objects {
        if keep.contains(&o.sha256) {
            continue;
        }
        for p in [meta.object(&o.sha256), meta.part(&o.sha256)] {
            if let Ok(md) = std::fs::metadata(&p) {
                freed += md.len();
                fsx::remove_file_if_exists(&p)?;
            }
        }
    }
    fsx::remove_file_if_exists(&Record::path(meta))?;
    Ok(freed)
}

/// After `applied` was installed: a record of that version or an older one has served its purpose (its used
/// objects were consumed by the apply's cleanup); delete what is left. A record of a newer release (a hotfix
/// was applied before go-live) is kept.
pub fn after_apply(meta: &Meta, applied: &Manifest) -> Result<()> {
    if let Some(r) = Record::load(meta) {
        let done = match (
            bb_manifest::parse_version(&r.version),
            bb_manifest::parse_version(&applied.version),
        ) {
            (Some(a), Some(b)) => a <= b,
            _ => true,
        };
        if done {
            discard(meta, &HashSet::new())?;
        }
    }
    Ok(())
}

/// Keep the record in line with the feed: discard it when the profile already holds that release (or a newer
/// one), or when the feed no longer schedules it (`upcoming` = the accepted scheduled release, `None` when the
/// feed has none). Call only with an online answer from the feed. Returns true when something was discarded.
pub fn reconcile(meta: &Meta, current: &Manifest, upcoming: Option<&Manifest>) -> Result<bool> {
    let Some(r) = Record::load(meta) else {
        return Ok(false);
    };
    let still_scheduled = upcoming.is_some_and(|u| r.is_for(u));
    let installed = crate::state::State::load(meta).ok().flatten();
    let applied = installed.as_ref().is_some_and(|s| {
        match (
            bb_manifest::parse_version(&s.version),
            bb_manifest::parse_version(&r.version),
        ) {
            (Some(a), Some(b)) => a >= b,
            _ => false,
        }
    });
    // live now (the current release is the recorded one): keep the objects for the update that applies it
    let is_current = r.version == current.version && r.channel == current.channel;
    if applied || (!still_scheduled && !is_current) {
        discard(meta, &HashSet::new())?;
        return Ok(true);
    }
    Ok(false)
}
