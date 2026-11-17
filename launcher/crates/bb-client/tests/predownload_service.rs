//! Pre-download through the engine façade the shell uses (LAUNCHER.md §3.13): `Engine::fetch_full` picks
//! the channel or the live scheduled release, `predownload` stages objects without touching the game,
//! go-live applies without downloading. Fixture HTTP feed, synthetic data only.

use std::time::Duration;

use bb_client::service::{self, Engine, FeedConfig, ProfileSpec, Transfer};
use bb_manifest::Manifest;
use bb_testkit::{FeedServer, FixFile, FixtureFeed, det_bytes, manifest_for, tree_hashes};
use bb_update::plan::PlanMode;
use bb_update::predownload::Record;
use bb_update::state::Meta;
use time::OffsetDateTime;
use time::format_description::well_known::Rfc3339;

const TOKEN: &str = "predl-service-token";

fn ts(t: OffsetDateTime) -> String {
    t.replace_nanosecond(0).unwrap().format(&Rfc3339).unwrap()
}

fn http_date(t: OffsetDateTime) -> String {
    let f = time::macros::format_description!(
        "[weekday repr:short], [day] [month repr:short] [year] [hour]:[minute]:[second] GMT"
    );
    t.format(&f).unwrap()
}

fn files() -> (Vec<FixFile>, Vec<FixFile>) {
    let v1 = vec![
        FixFile::new("Ascension.exe", det_bytes(1, 3000)).mode(bb_manifest::Mode::Required),
        FixFile::new("Extensions.dll", det_bytes(2, 2000)).mode(bb_manifest::Mode::Required),
        FixFile::new("Data/common.MPQ", det_bytes(3, 5000)),
    ];
    let mut v2 = v1.clone();
    v2.push(FixFile::new("Data/patch-BB.MPQ", det_bytes(4, 64_000)));
    (v1, v2)
}

fn scheduled(files: &[FixFile], seq: u64, go_live: OffsetDateTime) -> Manifest {
    let mut m = manifest_for("test", "1.1.0", seq, files);
    m.go_live = Some(ts(go_live));
    m
}

struct W {
    _d: tempfile::TempDir,
    feed: FixtureFeed,
    server: FeedServer,
    engine: Engine,
    cfg: FeedConfig,
    spec: ProfileSpec,
    v2_files: Vec<FixFile>,
}

async fn world(go_live: OffsetDateTime, feed_date: Option<String>) -> W {
    let d = tempfile::tempdir().unwrap();
    let feed = FixtureFeed::new(&d.path().join("feed"));
    let (f1, f2) = files();
    feed.publish(&manifest_for("test", "1.0.0", 1, &f1), &f1);
    feed.schedule(&scheduled(&f2, 2, go_live), &f2);
    let server = FeedServer::start(&feed.root, Some(TOKEN)).await;
    server.set_date(feed_date.as_deref());
    let engine = Engine::new(feed.trusted_keys(), &d.path().join("config"));
    let cfg = FeedConfig {
        url: url::Url::parse(&server.url()).unwrap(),
        token: Some(TOKEN.into()),
        channel: "test".into(),
        pinned: None,
        ca_pin: None,
    };
    let spec = ProfileSpec::new("pristine", &d.path().join("profile"));
    // install 1.0.0
    let f = engine.fetch_full(&cfg).await.unwrap();
    assert_eq!(f.current.manifest.version, "1.0.0");
    service::run(
        &spec,
        &f.current,
        PlanMode::Update,
        Some(&cfg),
        &Transfer::default(),
    )
    .await
    .unwrap();
    W {
        _d: d,
        feed,
        server,
        engine,
        cfg,
        spec,
        v2_files: f2,
    }
}

#[tokio::test(flavor = "multi_thread", worker_threads = 2)]
async fn upcoming_then_predownload_then_go_live_without_downloading() {
    let now = OffsetDateTime::now_utc();
    let w = world(now + Duration::from_secs(3600), None).await;
    let f = w.engine.fetch_full(&w.cfg).await.unwrap();
    assert_eq!(f.current.manifest.version, "1.0.0", "not live yet");
    let up = f.upcoming.clone().expect("upcoming release");
    assert!(f.scheduled_checked);
    assert_eq!(up.manifest.version, "1.1.0");

    let st = service::predownload_status(&w.spec, &up).await.unwrap();
    assert_eq!(
        (st.bytes_total, st.bytes_present, st.complete),
        (64_000, 0, false)
    );

    let before = tree_hashes(&w.spec.root);
    w.server.clear_requests();
    let out = service::predownload(&w.spec, &up, &w.cfg, &Transfer::default())
        .await
        .unwrap();
    assert!(out.record.complete);
    assert_eq!(w.server.object_requests(), 1);
    assert_eq!(tree_hashes(&w.spec.root), before, "game folder untouched");
    let st = service::predownload_status(&w.spec, &up).await.unwrap();
    assert_eq!(
        (st.bytes_total, st.bytes_present, st.complete),
        (64_000, 64_000, true)
    );
    // still upcoming: the record is kept by reconcile
    assert!(!service::reconcile_predownload(&w.spec, &f).unwrap());

    // the owner moves goLive to the past (re-scheduled, new sequence): live now
    let m = scheduled(&w.v2_files, 3, now - Duration::from_secs(60));
    w.feed.schedule(&m, &w.v2_files);
    let f = w.engine.fetch_full(&w.cfg).await.unwrap();
    assert_eq!(
        f.current.manifest, m,
        "the scheduled release is current once live"
    );
    assert!(f.upcoming.is_none());
    // `fetch` (what update / Play / verify use) agrees
    assert_eq!(w.engine.fetch(&w.cfg).await.unwrap().manifest, m);

    w.server.clear_requests();
    let r = service::run(
        &w.spec,
        &f.current,
        PlanMode::Update,
        Some(&w.cfg),
        &Transfer::default(),
    )
    .await
    .unwrap();
    assert!(r.applied && r.download.is_none());
    assert_eq!(
        w.server.object_requests(),
        0,
        "applied from the pre-downloaded objects"
    );
    let installed = bb_update::state::State::load(&Meta::new(&w.spec.root))
        .unwrap()
        .unwrap();
    assert_eq!(installed.version, "1.1.0");
    assert!(
        Record::load(&Meta::new(&w.spec.root)).is_none(),
        "record cleared after apply"
    );
    // next check: still 1.1.0 (the channel pointer is older), nothing to do
    let f = w.engine.fetch_full(&w.cfg).await.unwrap();
    assert_eq!(f.current.manifest.version, "1.1.0");
    let p = service::check(&w.spec, &f.current, PlanMode::Update)
        .await
        .unwrap();
    assert!(!p.needs_update);
}

#[tokio::test]
async fn a_clock_set_forward_does_not_release_early() {
    let now = OffsetDateTime::now_utc();
    // goLive was a minute ago by this PC's clock, but the feed's clock says it is ten minutes earlier
    let w = world(
        now - Duration::from_secs(60),
        Some(http_date(now - Duration::from_secs(600))),
    )
    .await;
    let f = w.engine.fetch_full(&w.cfg).await.unwrap();
    assert_eq!(f.current.manifest.version, "1.0.0");
    assert_eq!(f.upcoming.unwrap().manifest.version, "1.1.0");
    // feed clock past goLive too: live
    w.server.set_date(Some(&http_date(now)));
    let f = w.engine.fetch_full(&w.cfg).await.unwrap();
    assert_eq!(f.current.manifest.version, "1.1.0");
}

#[tokio::test]
async fn pinned_or_failing_scheduled_pointer_never_breaks_the_check() {
    let now = OffsetDateTime::now_utc();
    let w = world(now + Duration::from_secs(3600), None).await;
    // pinned: the scheduled pointer is not even requested
    let mut pc = w.cfg.clone();
    pc.pinned = Some("1.0.0".into());
    w.server.clear_requests();
    let f = w.engine.fetch_full(&pc).await.unwrap();
    assert!(f.upcoming.is_none());
    assert!(
        w.server
            .requests()
            .iter()
            .all(|r| !r.path.contains("scheduled"))
    );
    // a broken scheduled pointer: logged and ignored, the channel release is still served
    w.server
        .add_fault("scheduled.json", bb_testkit::Fault::Status(500), 10);
    let f = w.engine.fetch_full(&w.cfg).await.unwrap();
    assert_eq!(f.current.manifest.version, "1.0.0");
    assert!(f.upcoming.is_none() && !f.scheduled_checked);
}
