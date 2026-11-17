//! T-PREDL: pre-download of a scheduled release (LAUNCHER.md §3.13) over the fixture HTTP feed.
//! Synthetic data only.

mod common;

use std::collections::HashSet;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, AtomicU32};
use std::time::{Duration, Instant};

use bb_manifest::Manifest;
use bb_testkit::{FeedServer, FixFile, FixtureFeed, det_bytes, manifest_for, tree_hashes};
use bb_update::Error;
use bb_update::apply::ApplyOptions;
use bb_update::download::DownloadOptions;
use bb_update::engine;
use bb_update::feed::FeedClient;
use bb_update::plan::PlanMode;
use bb_update::predownload::{self, Record, Selection};
use bb_update::state::{Meta, State};
use bb_update::trust::{Request, TrustStore};
use time::OffsetDateTime;
use time::format_description::well_known::Rfc3339;

const TOKEN: &str = "predl-token-123";
const GO_LIVE: &str = "2026-11-20T18:00:00Z";

fn at(s: &str) -> OffsetDateTime {
    OffsetDateTime::parse(s, &Rfc3339).unwrap()
}

/// v1 files and v2 files: v2 changes one MPQ, adds a big one, keeps the rest.
fn releases() -> (Vec<FixFile>, Vec<FixFile>) {
    let v1 = common::base_files(10);
    let mut v2: Vec<FixFile> = v1
        .iter()
        .filter(|f| f.path != "Data/common.MPQ")
        .cloned()
        .collect();
    v2.push(FixFile::new("Data/common.MPQ", det_bytes(77, 9000)));
    v2.push(FixFile::new("Data/patch-BB.MPQ", det_bytes(78, 120_000)));
    (v1, v2)
}

fn scheduled(v2: &[FixFile], seq: u64) -> Manifest {
    let mut m = manifest_for("test", "1.1.0", seq, v2);
    m.go_live = Some(GO_LIVE.into());
    m.previous_version = Some("1.0.0".into());
    m
}

struct World {
    _d: tempfile::TempDir,
    feed: FixtureFeed,
    server: FeedServer,
    profile: std::path::PathBuf,
    v1: Manifest,
    v2: Manifest,
    v2_files: Vec<FixFile>,
}

async fn world() -> World {
    let d = tempfile::tempdir().unwrap();
    let feed = FixtureFeed::new(&d.path().join("feed"));
    let (f1, f2) = releases();
    let v1 = manifest_for("test", "1.0.0", 1, &f1);
    feed.publish(&v1, &f1);
    let v2 = scheduled(&f2, 2);
    feed.schedule(&v2, &f2);
    let profile = d.path().join("profile");
    common::install(&profile, &v1, &f1);
    let server = FeedServer::start(&feed.root, Some(TOKEN)).await;
    World {
        _d: d,
        feed,
        server,
        profile,
        v1,
        v2,
        v2_files: f2,
    }
}

impl World {
    fn client(&self) -> FeedClient {
        FeedClient::new(
            url::Url::parse(&self.server.url()).unwrap(),
            Some(TOKEN.into()),
        )
        .unwrap()
    }
    fn dl(&self) -> DownloadOptions {
        let mut o = DownloadOptions::new(url::Url::parse(&self.server.url()).unwrap());
        o.token = Some(TOKEN.into());
        o.backoff_base = Duration::from_millis(5);
        o
    }
    fn input<'a>(&'a self, m: &'a Manifest) -> bb_update::plan::PlanInput<'a> {
        common::input(&self.profile, m, "pristine")
    }
    fn meta(&self) -> Meta {
        Meta::new(&self.profile)
    }
}

#[tokio::test]
async fn old_launcher_path_ignores_the_scheduled_release() {
    let w = world().await;
    let mut trust = TrustStore::default();
    // the channel fetch is exactly what a launcher without pre-download does
    let (m, _) = w
        .client()
        .fetch_manifest(
            Request::Channel("test"),
            &w.feed.trusted_keys(),
            &mut trust,
            at("2030-01-01T00:00:00Z"),
        )
        .await
        .unwrap();
    assert_eq!(
        m, w.v1,
        "even long after goLive the channel pointer still serves 1.0.0"
    );
    assert!(
        w.server
            .requests()
            .iter()
            .all(|r| !r.path.contains("scheduled")),
        "the channel path never touches the scheduled pointer"
    );
    // its plan: up to date, nothing to download
    let p = common::plan_of(&w.input(&m));
    assert!(!p.needs_update);
}

#[tokio::test]
async fn scheduled_pointer_is_verified_and_bound() {
    let w = world().await;
    let keys = w.feed.trusted_keys();
    let mut trust = TrustStore::default();
    let now = at("2026-11-17T12:00:00Z");
    let s = w
        .client()
        .fetch_scheduled(&w.v1, &keys, &mut trust, now)
        .await
        .unwrap()
        .expect("scheduled release");
    assert_eq!(s.manifest, w.v2);
    assert_eq!(trust.highest_sequence.get("test.scheduled"), Some(&2));
    assert_eq!(
        trust.highest_sequence.get("test"),
        None,
        "channel sequence untouched"
    );
    assert_eq!(
        predownload::select(Some(&s.manifest), now),
        Selection::Upcoming
    );
    assert_eq!(
        predownload::select(Some(&s.manifest), at(GO_LIVE)),
        Selection::ScheduledLive
    );
    assert_eq!(predownload::select(None, now), Selection::Channel);

    let sign = |m: &Manifest| {
        let b = m.to_json_bytes();
        let sig = bb_sign::sign(&b, &w.feed.key, &w.feed.key_id).to_json_bytes();
        (b, sig)
    };
    // not newer than the channel's release → ignored
    let (b, sig) = sign(&scheduled(&w.v2_files, 3));
    let mut cur = w.v1.clone();
    cur.version = "1.1.0".into();
    assert!(
        predownload::accept_scheduled(&b, &sig, &keys, &cur, &mut TrustStore::default(), now)
            .unwrap()
            .is_none()
    );
    // a stable manifest is not accepted as test's scheduled release
    let mut st = scheduled(&w.v2_files, 3);
    st.channel = "stable".into();
    let (b, sig) = sign(&st);
    assert!(matches!(
        predownload::accept_scheduled(&b, &sig, &keys, &w.v1, &mut TrustStore::default(), now),
        Err(Error::Manifest(
            bb_manifest::ManifestError::WrongChannel { .. }
        ))
    ));
    // no goLive → refused (a scheduled pointer must say when)
    let mut ng = scheduled(&w.v2_files, 3);
    ng.go_live = None;
    let (b, sig) = sign(&ng);
    assert!(matches!(
        predownload::accept_scheduled(&b, &sig, &keys, &w.v1, &mut TrustStore::default(), now),
        Err(Error::FeedMisconfigured(_))
    ));
    // replay of an older scheduled pointer → refused
    let mut t = TrustStore::default();
    t.highest_sequence.insert("test.scheduled".into(), 5);
    let (b, sig) = sign(&scheduled(&w.v2_files, 4));
    assert!(matches!(
        predownload::accept_scheduled(&b, &sig, &keys, &w.v1, &mut t, now),
        Err(Error::RollbackRefused { .. })
    ));
    // tampered bytes → signature error
    let (mut b, sig) = sign(&scheduled(&w.v2_files, 6));
    b[10] ^= 1;
    assert!(matches!(
        predownload::accept_scheduled(&b, &sig, &keys, &w.v1, &mut TrustStore::default(), now),
        Err(Error::Signature(_))
    ));
    // nothing scheduled → None
    std::fs::remove_file(w.feed.root.join("channels/test.scheduled.json")).unwrap();
    assert!(
        w.client()
            .fetch_scheduled(&w.v1, &keys, &mut TrustStore::default(), now)
            .await
            .unwrap()
            .is_none()
    );
}

#[test]
fn feed_clock_can_only_delay_go_live() {
    let local = at("2026-11-20T18:05:00Z");
    let server = predownload::parse_http_date("Fri, 20 Nov 2026 17:59:00 GMT").unwrap();
    assert_eq!(server, at("2026-11-20T17:59:00Z"));
    // PC clock set forward: the feed's clock wins, the release is not live yet
    assert_eq!(predownload::effective_now(local, Some(server)), server);
    // PC clock behind: the local clock wins (late, never early)
    let behind = at("2026-11-20T17:00:00Z");
    assert_eq!(predownload::effective_now(behind, Some(server)), behind);
    assert_eq!(predownload::effective_now(local, None), local);
    assert!(predownload::parse_http_date("yesterday").is_none());
}

#[tokio::test]
async fn predownload_fetches_objects_but_never_touches_the_game() {
    let w = world().await;
    let before_tree = tree_hashes(&w.profile);
    let before_state = std::fs::read(w.meta().state()).unwrap();
    let out = engine::predownload(&w.input(&w.v2), w.dl()).await.unwrap();
    let r = &out.record;
    assert!(r.complete);
    assert_eq!((r.version.as_str(), r.go_live.as_str()), ("1.1.0", GO_LIVE));
    assert_eq!(r.objects.len(), 2, "only the changed and the new object");
    assert_eq!(r.bytes, 9000 + 120_000);
    assert_eq!(w.server.object_requests(), 2);
    // hash-verified objects are in downloads/, the game folder and state.json are unchanged
    for o in &r.objects {
        let b = std::fs::read(w.meta().object(&o.sha256)).unwrap();
        assert_eq!(bb_testkit::sha256_hex(&b), o.sha256);
    }
    assert_eq!(tree_hashes(&w.profile), before_tree);
    assert_eq!(std::fs::read(w.meta().state()).unwrap(), before_state);
    assert_eq!(Record::load(&w.meta()).unwrap(), *r);
    assert_eq!(r.bytes_present(&w.meta()), r.bytes);
    assert!(!w.meta().stage().exists() && !w.meta().journal().exists());

    // running it again downloads nothing
    w.server.clear_requests();
    let again = engine::predownload(&w.input(&w.v2), w.dl()).await.unwrap();
    assert!(again.download.is_none() && again.record.complete);
    assert_eq!(again.record.objects, r.objects);
    assert_eq!(w.server.object_requests(), 0);

    // at go-live: the normal update applies from the downloaded objects with no network traffic
    w.server.clear_requests();
    let ap = ApplyOptions::default();
    let run = engine::run(&w.input(&w.v2), None, &ap).await.unwrap();
    assert!(run.applied && run.download.is_none());
    assert_eq!(w.server.object_requests(), 0);
    assert_eq!(
        tree_hashes(&w.profile),
        common::expected_tree(&w.v2_files, &[])
    );
    let st = State::load(&w.meta()).unwrap().unwrap();
    assert_eq!((st.version.as_str(), st.sequence), ("1.1.0", 2));
    // and the record is gone once reconciled against the installed release
    assert!(predownload::reconcile(&w.meta(), &w.v2, None).unwrap());
    assert!(Record::load(&w.meta()).is_none());
}

#[tokio::test]
async fn channel_pointer_moving_to_the_version_uses_the_same_objects() {
    let w = world().await;
    engine::predownload(&w.input(&w.v2), w.dl()).await.unwrap();
    // the owner's go-live copies the scheduled bytes to the channel pointer
    let bytes = std::fs::read(w.feed.root.join("channels/test.scheduled.json")).unwrap();
    w.feed.write_signed("channels/test.json", &bytes);
    let mut trust = TrustStore::default();
    let (m, _) = w
        .client()
        .fetch_manifest(
            Request::Channel("test"),
            &w.feed.trusted_keys(),
            &mut trust,
            at("2026-11-17T12:00:00Z"),
        )
        .await
        .unwrap();
    assert_eq!(
        m, w.v2,
        "the pointer applies even if the PC clock is before goLive"
    );
    // the record survives reconcile: it is the current release now
    assert!(!predownload::reconcile(&w.meta(), &m, None).unwrap());
    w.server.clear_requests();
    let run = engine::run(&w.input(&m), Some(w.dl()), &ApplyOptions::default())
        .await
        .unwrap();
    assert!(run.applied);
    assert_eq!(w.server.object_requests(), 0, "nothing downloaded twice");
}

#[tokio::test]
async fn pause_resume_and_bandwidth_limit() {
    let w = world().await;
    // paused before the first object: Paused, the record stays incomplete, nothing applied
    let mut o = w.dl();
    o.cancel = Arc::new(AtomicBool::new(true));
    let e = engine::predownload(&w.input(&w.v2), o).await.unwrap_err();
    assert!(matches!(e, Error::Paused));
    let rec = Record::load(&w.meta()).unwrap();
    assert!(!rec.complete);
    assert_eq!(rec.bytes_present(&w.meta()), 0);

    // a partial object (.part) is resumed with a Range request
    let big = w
        .v2_files
        .iter()
        .find(|f| f.path == "Data/patch-BB.MPQ")
        .unwrap();
    std::fs::write(w.meta().part(&big.entry.sha256), &big.data[..50_000]).unwrap();
    assert_eq!(
        Record::load(&w.meta()).unwrap().bytes_present(&w.meta()),
        50_000
    );

    // the shared live limit is honoured: 79 000 bytes left at 64 KiB/s with a 1/4 s burst take > 0.8 s
    let mut o = w.dl();
    o.bandwidth_live = Some(Arc::new(AtomicU32::new(64)));
    w.server.clear_requests();
    let t = Instant::now();
    let out = engine::predownload(&w.input(&w.v2), o).await.unwrap();
    let el = t.elapsed();
    assert!(out.record.complete);
    assert!(
        el >= Duration::from_millis(800),
        "bandwidth limit ignored ({el:?})"
    );
    let ranged = w
        .server
        .requests()
        .iter()
        .any(|r| r.range.as_deref() == Some("bytes=50000-"));
    assert!(ranged, "resumed from the .part");
    assert_eq!(
        tree_hashes(&w.profile),
        common::expected_tree(&releases().0, &[])
    );
}

#[tokio::test]
async fn hotfix_before_go_live_keeps_predownload_progress() {
    let w = world().await;
    // half-done pre-download: one .part on disk
    let mut o = w.dl();
    o.cancel = Arc::new(AtomicBool::new(true));
    let _ = engine::predownload(&w.input(&w.v2), o).await;
    let big = w
        .v2_files
        .iter()
        .find(|f| f.path == "Data/patch-BB.MPQ")
        .unwrap();
    std::fs::write(w.meta().part(&big.entry.sha256), &big.data[..30_000]).unwrap();
    // an unrelated stray .part is pruned as before
    std::fs::write(w.meta().part(&"f".repeat(64)), b"junk").unwrap();

    // hotfix 1.0.1 on the channel (Extensions.dll changed), applied normally
    let (f1, _) = releases();
    let mut hf: Vec<FixFile> = f1
        .iter()
        .filter(|f| f.path != "Extensions.dll")
        .cloned()
        .collect();
    hf.push(FixFile::new("Extensions.dll", det_bytes(91, 2100)).mode(bb_manifest::Mode::Required));
    let m = manifest_for("test", "1.0.1", 3, &hf);
    w.feed.publish(&m, &hf);
    engine::run(&w.input(&m), Some(w.dl()), &ApplyOptions::default())
        .await
        .unwrap();
    assert!(
        w.meta().part(&big.entry.sha256).exists(),
        "pre-download .part kept"
    );
    assert!(
        !w.meta().part(&"f".repeat(64)).exists(),
        "other .part pruned"
    );

    // the scheduled 1.1.0 is still newer than the hotfix → still upcoming, record kept
    assert!(!predownload::reconcile(&w.meta(), &m, Some(&w.v2)).unwrap());
    // the owner cancels the schedule → the next online check discards the objects
    let freed = {
        assert!(predownload::reconcile(&w.meta(), &m, None).unwrap());
        Record::load(&w.meta()).is_none()
    };
    assert!(freed);
    assert!(!w.meta().part(&big.entry.sha256).exists());
    let left: HashSet<String> = std::fs::read_dir(w.meta().downloads())
        .unwrap()
        .flatten()
        .map(|e| e.file_name().to_string_lossy().to_string())
        .collect();
    assert!(left.is_empty(), "downloads/ is clean: {left:?}");
}

#[tokio::test]
async fn predownload_refuses_a_release_without_go_live() {
    let w = world().await;
    let e = engine::predownload(&w.input(&w.v1), w.dl())
        .await
        .unwrap_err();
    assert!(matches!(e, Error::Internal(_)));
    let mut i = w.input(&w.v2);
    i.mode = PlanMode::Repair;
    assert!(engine::predownload(&i, w.dl()).await.is_err());
    assert!(Record::load(&w.meta()).is_none());
}
