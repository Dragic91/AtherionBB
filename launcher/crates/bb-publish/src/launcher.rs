//! Launcher self-update feed (LAUNCHER.md §2.11, §3.2): `launcher/files/<installer>` (immutable) + `.sig`, then
//! `launcher/<channel>/update.json` (written last) in the Tauri updater's static JSON format. The installer is
//! signed with the updater key (minisign format of the same ed25519 key, `bb_sign::minisign`); the trusted comment
//! carries `version:` (the app requires it) and `rollback:true` for a signed downgrade.

use std::path::{Path, PathBuf};

use serde_json::json;

use crate::feeddir::Signer;
use crate::{PublishError, Result};

pub struct LauncherRelease<'a> {
    pub installer: &'a Path,
    pub version: &'a str,
    pub channel: &'a str,
    pub notes: &'a str,
    /// Absolute feed URL the update.json points at (`http://127.0.0.1:8380/`); the app rewrites the host to
    /// its own configured feed, so one feed works on LAN and Tailscale.
    pub base_url: &'a str,
    pub rollback: bool,
    /// Override for tests (`createdAt`-style UTC timestamp).
    pub now: Option<String>,
}

pub struct LauncherPublished {
    pub file: PathBuf,
    pub update_json: PathBuf,
    pub sha256: String,
    pub bytes: u64,
}

fn io<E: std::fmt::Display>(what: impl std::fmt::Display) -> impl FnOnce(E) -> PublishError {
    move |e| PublishError::Io(format!("{what}: {e}"))
}

/// Unix seconds of an RFC 3339 `YYYY-MM-DDTHH:MM:SSZ` timestamp (days-from-civil, no time crate here).
fn unix_secs(ts: &str) -> Option<i64> {
    let b = ts.as_bytes();
    if b.len() < 20 || b[4] != b'-' || b[10] != b'T' || !ts.ends_with('Z') {
        return None;
    }
    let n = |r: std::ops::Range<usize>| ts.get(r)?.parse::<i64>().ok();
    let (y, m, d) = (n(0..4)?, n(5..7)?, n(8..10)?);
    let (hh, mm, ss) = (n(11..13)?, n(14..16)?, n(17..19)?);
    let y2 = if m <= 2 { y - 1 } else { y };
    let era = y2.div_euclid(400);
    let yoe = y2 - era * 400;
    let mp = (m + 9) % 12;
    let doy = (153 * mp + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146097 + doe - 719468;
    Some(days * 86400 + hh * 3600 + mm * 60 + ss)
}

pub fn publish_launcher(
    feed: &Path,
    r: &LauncherRelease<'_>,
    signer: &Signer,
) -> Result<LauncherPublished> {
    if !matches!(r.channel, "stable" | "test") {
        return Err(PublishError::Validation(format!(
            "channel must be stable or test, not {:?}",
            r.channel
        )));
    }
    let v = semver::Version::parse(r.version)
        .map_err(|e| PublishError::Validation(format!("version {:?}: {e}", r.version)))?;
    if !v.build.is_empty() {
        return Err(PublishError::Validation(
            "build metadata is not allowed".into(),
        ));
    }
    if !(r.base_url.starts_with("https://") || r.base_url.starts_with("http://"))
        || !r.base_url.ends_with('/')
    {
        return Err(PublishError::Validation(
            "--base-url must be an http(s) URL ending in /".into(),
        ));
    }
    let name = r
        .installer
        .file_name()
        .and_then(|n| n.to_str())
        .filter(|n| {
            n.ends_with("-setup.exe")
                && n.bytes()
                    .all(|c| c.is_ascii_alphanumeric() || matches!(c, b'.' | b'_' | b'-'))
        })
        .ok_or_else(|| {
            PublishError::Validation(
                "installer must be the NSIS <name>-setup.exe (letters, digits, . _ -)".into(),
            )
        })?;
    if !name.contains(&format!("_{}_", r.version)) {
        return Err(PublishError::Validation(format!(
            "installer {name} is not version {}",
            r.version
        )));
    }
    let bytes = std::fs::read(r.installer).map_err(io(r.installer.display()))?;
    if !bytes.starts_with(b"MZ") {
        return Err(PublishError::Validation(format!(
            "{name} is not a Windows executable"
        )));
    }
    // the current pointer must not move backwards unless this is a declared rollback
    let ch_file = feed.join("launcher").join(r.channel).join("update.json");
    if let Ok(old) = std::fs::read(&ch_file)
        && let Ok(j) = serde_json::from_slice::<serde_json::Value>(&old)
        && let Some(cur) = j["version"]
            .as_str()
            .and_then(|s| semver::Version::parse(s).ok())
        && v <= cur
        && !r.rollback
    {
        return Err(PublishError::Validation(format!(
            "{} is not newer than the channel's {cur}; use --rollback for a signed downgrade",
            r.version
        )));
    }
    let now = r.now.clone().unwrap_or_else(bb_update::now_rfc3339);
    let ts = unix_secs(&now).ok_or_else(|| PublishError::Validation(format!("bad time {now}")))?;
    let mut comment = format!("timestamp:{ts}\tfile:{name}\tversion:{}", r.version);
    if r.rollback {
        comment.push_str("\trollback:true");
    }
    let sig = bb_sign::minisign::tauri_signature(&bytes, &signer.key, &comment);

    let files = feed.join("launcher").join("files");
    std::fs::create_dir_all(&files).map_err(io(files.display()))?;
    let dst = files.join(name);
    match std::fs::read(&dst) {
        Ok(existing) if existing != bytes => {
            return Err(PublishError::Validation(format!(
                "{} already exists with other bytes (files are immutable; bump the version)",
                dst.display()
            )));
        }
        Ok(_) => {}
        Err(_) => bb_update::fsx::atomic_write(&dst, &bytes)
            .map_err(|e| PublishError::Io(e.to_string()))?,
    }
    let sig_path = files.join(format!("{name}.sig"));
    bb_update::fsx::atomic_write(&sig_path, sig.as_bytes())
        .map_err(|e| PublishError::Io(e.to_string()))?;
    // re-verify what landed on disk before the pointer moves
    let landed = std::fs::read(&dst).map_err(io(dst.display()))?;
    verify_tauri(&landed, &sig, &signer.key.verifying_key())?;

    let update = json!({
        "version": r.version,
        "notes": r.notes,
        "pub_date": now,
        "rollback": r.rollback,
        "platforms": {
            "windows-x86_64": {
                "signature": sig,
                "url": format!("{}launcher/files/{name}", r.base_url),
            }
        }
    });
    let ch_dir = feed.join("launcher").join(r.channel);
    std::fs::create_dir_all(&ch_dir).map_err(io(ch_dir.display()))?;
    let body = serde_json::to_vec_pretty(&update).expect("json");
    bb_update::fsx::atomic_write(&ch_file, &body).map_err(|e| PublishError::Io(e.to_string()))?;
    use sha2::Digest as _;
    Ok(LauncherPublished {
        file: dst,
        update_json: ch_file,
        sha256: hex::encode(sha2::Sha256::digest(&bytes)),
        bytes: bytes.len() as u64,
    })
}

/// Same check the app's updater runs (key id, ed25519 over the bytes, global signature over the comment).
pub fn verify_tauri(
    data: &[u8],
    tauri_sig: &str,
    vk: &bb_sign::ed25519_dalek::VerifyingKey,
) -> Result<()> {
    use base64::Engine as _;
    use bb_sign::ed25519_dalek::{Signature, Verifier};
    let b64 = base64::engine::general_purpose::STANDARD;
    let bad = |m: &str| PublishError::Signing(format!("updater signature: {m}"));
    let text = String::from_utf8(b64.decode(tauri_sig).map_err(|_| bad("base64"))?)
        .map_err(|_| bad("utf-8"))?;
    let mut l = text.lines();
    let _untrusted = l.next().ok_or_else(|| bad("short"))?;
    let bin1 = b64
        .decode(l.next().ok_or_else(|| bad("short"))?)
        .map_err(|_| bad("base64"))?;
    let comment = l
        .next()
        .and_then(|c| c.strip_prefix("trusted comment: "))
        .ok_or_else(|| bad("comment"))?;
    let bin2 = b64
        .decode(l.next().ok_or_else(|| bad("short"))?)
        .map_err(|_| bad("base64"))?;
    if bin1.len() != 74 || &bin1[..2] != b"Ed" || bin1[2..10] != bb_sign::minisign::key_id(vk) {
        return Err(bad("algorithm or key id"));
    }
    let sig = Signature::from_slice(&bin1[10..]).map_err(|_| bad("sig"))?;
    vk.verify(data, &sig).map_err(|_| bad("does not verify"))?;
    let mut g = bin1[10..].to_vec();
    g.extend_from_slice(comment.as_bytes());
    let gs = Signature::from_slice(&bin2).map_err(|_| bad("global sig"))?;
    vk.verify(&g, &gs).map_err(|_| bad("global signature"))?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn signer() -> Signer {
        Signer {
            key: bb_sign::ed25519_dalek::SigningKey::from_bytes(&[3u8; 32]),
            key_id: "test-updater".into(),
        }
    }

    #[test]
    fn unix_time() {
        assert_eq!(unix_secs("1970-01-01T00:00:00Z"), Some(0));
        assert_eq!(unix_secs("2026-11-11T22:36:03Z"), Some(1794436563));
        assert_eq!(unix_secs("2026-11-11"), None);
    }

    #[test]
    fn publish_then_refuse_downgrade_unless_rollback() {
        let t = tempfile::tempdir().unwrap();
        let feed = t.path().join("feed");
        let mk = |v: &str| {
            let p = t
                .path()
                .join(format!("Bronzebeard.Launcher_{v}_x64-setup.exe"));
            std::fs::write(&p, format!("MZ fake installer {v}")).unwrap();
            p
        };
        let rel = |inst: &'static Path, v: &'static str, rollback| LauncherRelease {
            installer: inst,
            version: v,
            channel: "test",
            notes: "n",
            base_url: "http://127.0.0.1:8380/",
            rollback,
            now: Some("2026-11-11T22:36:03Z".into()),
        };
        let i030: &'static Path = Box::leak(mk("0.3.0").into_boxed_path());
        let i031: &'static Path = Box::leak(mk("0.3.1").into_boxed_path());
        let s = signer();
        publish_launcher(&feed, &rel(i030, "0.3.0", false), &s).unwrap();
        let out = publish_launcher(&feed, &rel(i031, "0.3.1", false), &s).unwrap();
        let j: serde_json::Value =
            serde_json::from_slice(&std::fs::read(&out.update_json).unwrap()).unwrap();
        assert_eq!(j["version"], "0.3.1");
        let p = &j["platforms"]["windows-x86_64"];
        assert_eq!(
            p["url"],
            "http://127.0.0.1:8380/launcher/files/Bronzebeard.Launcher_0.3.1_x64-setup.exe"
        );
        let sig = p["signature"].as_str().unwrap();
        verify_tauri(&std::fs::read(i031).unwrap(), sig, &s.key.verifying_key()).unwrap();
        assert!(verify_tauri(b"MZ other", sig, &s.key.verifying_key()).is_err());
        let c = bb_sign::minisign::trusted_comment_of(sig).unwrap();
        assert_eq!(
            bb_sign::minisign::comment_field(&c, "version"),
            Some("0.3.1")
        );
        // downgrade refused, signed rollback allowed and marked
        assert!(publish_launcher(&feed, &rel(i030, "0.3.0", false), &s).is_err());
        let rb = publish_launcher(&feed, &rel(i030, "0.3.0", true), &s).unwrap();
        let j: serde_json::Value =
            serde_json::from_slice(&std::fs::read(&rb.update_json).unwrap()).unwrap();
        assert_eq!(j["rollback"], true);
        let c = bb_sign::minisign::trusted_comment_of(
            j["platforms"]["windows-x86_64"]["signature"]
                .as_str()
                .unwrap(),
        )
        .unwrap();
        assert_eq!(
            bb_sign::minisign::comment_field(&c, "rollback"),
            Some("true")
        );
        // a wrong name / version mismatch is refused
        assert!(publish_launcher(&feed, &rel(i030, "0.3.2", false), &s).is_err());
    }
}
