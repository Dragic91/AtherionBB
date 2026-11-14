//! Launcher-art layer (D-036): the launcher's own UI art that is in no MPQ (the cinematic hero loops
//! `hero-<id>.webm` + `hero-<id>-poster.png`, cut by `tools/assets/make_hero_loops.py` from the client's loose
//! `Interface\Cinematics` AVIs). It is published by bb-publish as product [`ART_PRODUCT`] into the private feed's
//! `launcher-art/` sub-feed (same layout, signing key and token gate as the game feed) and installed by the
//! same engine (signature, anti-rollback, SHA-256, transactional apply) into a local folder outside any game
//! profile: `%LOCALAPPDATA%\Bronzebeard\Launcher\launcher-art`. Nothing of it is in the exe or the installer,
//! and the player's PC never runs ffmpeg.

use std::path::Path;

use bb_manifest::{ART_PRODUCT, Manifest};
use bb_sign::TrustedKeys;
use bb_update::plan::PlanMode;

use crate::error::{ClientError, Result};
use crate::service::{self, Engine, FeedConfig, ProfileSpec, Release, RunReport, Transfer};

/// The sub-feed below the configured feed URL.
pub const FEED_DIR: &str = "launcher-art/";
/// The art layer always follows its `stable` channel (it is not tied to the game's Live/PTR choice).
pub const CHANNEL: &str = "stable";

/// The engine for the art feed: its own anti-rollback store and manifest cache (its sequence numbers are
/// independent of the game feed's), and it accepts only [`ART_PRODUCT`] manifests.
pub fn engine(keys: TrustedKeys, config_dir: &Path) -> Engine {
    Engine {
        keys,
        trust_file: config_dir.join("trust-launcher-art.json"),
        cache_dir: config_dir.join("manifests-launcher-art"),
        product: Some(ART_PRODUCT.into()),
    }
}

/// The art feed for a configured game feed: same host and token, `launcher-art/`, stable, never pinned.
pub fn feed(game: &FeedConfig) -> Result<FeedConfig> {
    let mut base = game.url.clone();
    if !base.path().ends_with('/') {
        let p = format!("{}/", base.path());
        base.set_path(&p);
    }
    Ok(FeedConfig {
        url: base
            .join(FEED_DIR)
            .map_err(|e| ClientError::new("invalid_input", e.to_string()))?,
        token: game.token.clone(),
        channel: CHANNEL.into(),
        pinned: None,
        ca_pin: game.ca_pin.clone(),
    })
}

/// The files the shell's `bbart` protocol can serve: flat `[a-z0-9-]+.(webm|png)` only (the manifest
/// rules already force flat lowercase names; this narrows the extensions to what is served).
pub fn files_ok(m: &Manifest) -> Result<()> {
    if m.files.is_empty() {
        return Err(ClientError::new(
            "manifest_invalid",
            "launcher-art release has no files",
        ));
    }
    for f in &m.files {
        let stem = f
            .path
            .strip_suffix(".webm")
            .or_else(|| f.path.strip_suffix(".png"));
        let ok = stem.is_some_and(crate::clientart::name_ok)
            && f.profile.is_none()
            && f.component.is_none();
        if !ok {
            return Err(ClientError::new(
                "manifest_invalid",
                format!("not a launcher-art file: {}", f.path),
            ));
        }
    }
    Ok(())
}

/// Fetch + verify the art release and bring `dir` up to date. `Ok(None)` = the feed has no art release.
pub async fn sync(
    engine: &Engine,
    feed: &FeedConfig,
    dir: &Path,
    launcher_version: &str,
    t: &Transfer,
) -> Result<Option<(Release, RunReport)>> {
    let rel = match engine.fetch(feed).await {
        Ok(r) => r,
        Err(e) if e.code == "no_release" => return Ok(None),
        Err(e) => return Err(e),
    };
    files_ok(&rel.manifest)?;
    if let Some(min) = &rel.manifest.minimum_launcher_version
        && bb_manifest::parse_version(launcher_version) < bb_manifest::parse_version(min)
    {
        return Err(ClientError::new(
            "launcher_update_required",
            format!(
                "launcher art {} needs launcher {min} (this is {launcher_version})",
                rel.manifest.version
            ),
        ));
    }
    let mut spec = ProfileSpec::new("pristine", dir);
    spec.allow_hardlinks = false;
    let r = service::run(&spec, &rel, PlanMode::Update, Some(feed), t).await?;
    Ok(Some((rel, r)))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::{Value, json};

    fn m(paths: &[&str]) -> Manifest {
        let files: Vec<Value> = paths
            .iter()
            .map(|p| json!({"path": p, "size": 1, "sha256": "a".repeat(64), "origin": "client"}))
            .collect();
        serde_json::from_value(json!({
            "schema": 1, "product": ART_PRODUCT, "version": "1.0.0", "channel": "stable", "sequence": 1,
            "createdAt": "2026-11-12T00:00:00Z", "files": files,
        }))
        .unwrap()
    }

    #[test]
    fn only_flat_webm_and_png_files() {
        assert!(files_ok(&m(&["hero-a-poster.png", "hero-a.webm"])).is_ok());
        for bad in [
            &["Wow.exe"][..],
            &["Data/patch-Z.MPQ"],
            &["sub/hero.webm"],
            &["manifest.json"],
            &["hero.mp4"],
            &["Hero.webm"],
            &[],
        ] {
            assert!(files_ok(&m(bad)).is_err(), "{bad:?}");
        }
        let mut p = m(&["hero-a.webm"]);
        p.files[0].component = Some("x".into());
        assert!(files_ok(&p).is_err());
    }

    #[test]
    fn art_feed_sits_below_the_game_feed() {
        let game = FeedConfig {
            url: url::Url::parse("http://127.0.0.1:8380").unwrap(),
            token: Some("t".into()),
            channel: "test".into(),
            pinned: Some("0.2.0".into()),
            ca_pin: Some("ab".repeat(32)),
        };
        let f = feed(&game).unwrap();
        assert_eq!(f.url.as_str(), "http://127.0.0.1:8380/launcher-art/");
        assert_eq!((f.channel.as_str(), f.pinned.as_deref()), ("stable", None));
        assert_eq!(f.token.as_deref(), Some("t"));
        assert_eq!(
            f.ca_pin, game.ca_pin,
            "the art sub-feed is on the same host: same feedCaPin"
        );
        let e = engine(TrustedKeys::new(), Path::new("C:\\cfg"));
        assert_eq!(
            e.trust_file,
            Path::new("C:\\cfg").join("trust-launcher-art.json")
        );
        assert_eq!(e.product.as_deref(), Some(ART_PRODUCT));
    }
}
