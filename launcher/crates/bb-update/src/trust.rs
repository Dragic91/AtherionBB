//! Signature check + anti-rollback / freeze protection (§3.4).

use std::collections::BTreeMap;
use std::path::Path;

use bb_manifest::{Manifest, ValidateOptions};
use bb_sign::TrustedKeys;
use serde::{Deserialize, Serialize};
use time::OffsetDateTime;

use crate::error::{Error, IoCtx, Result};
use crate::fsx;

/// `%APPDATA%\Bronzebeard\Launcher\trust.json`.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct TrustStore {
    pub schema: u32,
    pub highest_sequence: BTreeMap<String, u64>,
}

impl TrustStore {
    pub fn load(path: &Path) -> Result<TrustStore> {
        match std::fs::read(path) {
            Ok(b) => serde_json::from_slice(&b)
                .map_err(|_| Error::Internal("trust.json unreadable".into())),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(TrustStore {
                schema: 1,
                ..Default::default()
            }),
            Err(e) => Err(e).ctx(path),
        }
    }

    pub fn save(&self, path: &Path) -> Result<()> {
        fsx::atomic_write_json(path, self)
    }
}

/// What the caller asked the feed for.
#[derive(Debug, Clone)]
pub enum Request<'a> {
    /// The channel pointer `channels/<channel>.json`.
    Channel(&'a str),
    /// A user-pinned release `releases/<version>/manifest.json` (§3.9): channel binding is
    /// replaced by an exact version match, and a lower sequence is allowed.
    Pinned { channel: &'a str, version: &'a str },
}

/// Verify signature, schema/rules, channel binding, expiry and sequence; on success raise
/// `highestSequence[channel]` in `trust` (the caller persists it). Expects the game product.
pub fn accept(
    bytes: &[u8],
    sig: &[u8],
    keys: &TrustedKeys,
    req: Request<'_>,
    trust: &mut TrustStore,
    now: OffsetDateTime,
) -> Result<Manifest> {
    accept_product(bytes, sig, keys, req, trust, now, None)
}

/// [`accept`] for a given manifest `product` (`None` = the game client; D-036 launcher art).
pub fn accept_product(
    bytes: &[u8],
    sig: &[u8],
    keys: &TrustedKeys,
    req: Request<'_>,
    trust: &mut TrustStore,
    now: OffsetDateTime,
    product: Option<&str>,
) -> Result<Manifest> {
    keys.verify(bytes, sig)?;
    let (channel, pinned) = match req {
        Request::Channel(c) => (c, None),
        Request::Pinned { channel, version } => (channel, Some(version)),
    };
    let opts = ValidateOptions {
        expected_channel: pinned.is_none().then(|| channel.to_string()),
        now: Some(now),
        product: product.map(String::from),
    };
    let m = bb_manifest::parse_validated(bytes, &opts)?;
    let highest = trust.highest_sequence.get(channel).copied().unwrap_or(0);
    match pinned {
        Some(v) => {
            if m.version != v {
                return Err(Error::PinMismatch {
                    pinned: v.into(),
                    got: m.version.clone(),
                });
            }
        }
        None => {
            if m.sequence < highest {
                return Err(Error::RollbackRefused {
                    channel: channel.into(),
                    got: m.sequence,
                    highest,
                });
            }
            trust.highest_sequence.insert(channel.into(), m.sequence);
        }
    }
    Ok(m)
}
