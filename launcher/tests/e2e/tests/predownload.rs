//! E2E pre-download (LAUNCHER.md §3.13): the real publisher schedules a release with `--go-live`, an old
//! launcher (channel pointer only) keeps 1.0.0, a new one pre-downloads 1.1.0 without touching the game,
//! the publisher's `go-live` moves the channel pointer (exact signed bytes) and the update then applies
//! with zero object downloads. Over HTTP with a feed token; synthetic data only.

use std::path::PathBuf;

use bb_manifest::Manifest;
use bb_publish::build::{BuildOptions, build};
use bb_publish::feeddir::{FeedDir, Signer};
use bb_publish::mpq::FakeMpq;
use bb_publish::ops;
use bb_testkit::{FeedServer, det_bytes, tree_hashes, write_tree};
use bb_update::apply::ApplyOptions;
use bb_update::download::DownloadOptions;
use bb_update::engine;
use bb_update::feed::FeedClient;
use bb_update::plan::{PlanInput, PlanMode};
use bb_update::trust::{Request, TrustStore};
use time::format_description::well_known::Rfc3339;

const TOKEN: &str = "e2e-predl-token";

struct World {
    _d: tempfile::TempDir,
    root: PathBuf,
    feed: PathBuf,
    profile: PathBuf,
    signer: Signer,
    keys: bb_sign::TrustedKeys,
}

impl World {
    fn new() -> World {
        let d = tempfile::tempdir().unwrap();
        let root = d.path().to_path_buf();
        let signer = Signer {
            key: bb_sign::generate_key(),
            key_id: "bb-feed-e2e".into(),
        };
        let mut keys = bb_sign::TrustedKeys::new();
        keys.insert(&signer.key_id, signer.key.verifying_key());
        write_tree(
            &root.join("client"),
            &[
                ("Ascension.exe", det_bytes(1, 300_000)),
                ("Extensions.dll", det_bytes(2, 120_000)),
                ("Data/common.MPQ", det_bytes(3, 1_000_000)),
            ],
        );
        write_tree(
            &root.join("overlay"),
            &[(
                "Data/patch-BB.MPQ",
                FakeMpq::bytes(&[("Interface\\FrameXML\\bb.lua", "01")]),
            )],
        );
        World {
            feed: root.join("feed"),
            profile: root.join("profile"),
            _d: d,
            root,
            signer,
            keys,
        }
    }

    fn publish(&self, version: &str, go_live: Option<String>) -> Manifest {
        let toml = format!(
            "schema = 1\nversion = \"{version}\"\nchannel = \"test\"\n\n[[layer]]\nsource = \"client\"\norigin = \"client\"\n\n[[layer]]\nsource = \"overlay\"\norigin = \"own\"\n\n[modes]\n\"Ascension.exe\" = \"required\"\n\"Extensions.dll\" = \"required\"\n"
        );
        let p = self.root.join(format!("release-{version}.toml"));
        std::fs::write(&p, toml).unwrap();
        let o = BuildOptions {
            feed: &self.feed,
            dry_run: false,
            public: false,
            signer: Some(&self.signer),
            mpq: Some(&FakeMpq),
            now: None,
            go_live,
        };
        build(&p, &o).unwrap().manifest
    }

    async fn channel(&self, server: &FeedServer, trust: &mut TrustStore) -> Manifest {
        let c =
            FeedClient::new(url::Url::parse(&server.url()).unwrap(), Some(TOKEN.into())).unwrap();
        c.fetch_manifest(
            Request::Channel("test"),
            &self.keys,
            trust,
            time::OffsetDateTime::now_utc(),
        )
        .await
        .unwrap()
        .0
    }

    fn dl(&self, server: &FeedServer) -> DownloadOptions {
        let mut o = DownloadOptions::new(url::Url::parse(&server.url()).unwrap());
        o.token = Some(TOKEN.into());
        o
    }

    fn input<'a>(&'a self, m: &'a Manifest) -> PlanInput<'a> {
        let mut i = PlanInput::new(&self.profile, m, "pristine");
        i.mode = PlanMode::Update;
        i
    }
}

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn e2e_predownload_schedule_stage_go_live_apply() {
    let w = World::new();
    let ap = ApplyOptions::default();
    let v1 = w.publish("1.0.0", None);
    let server = FeedServer::start(&w.feed, Some(TOKEN)).await;
    let mut trust = TrustStore::default();
    let m = w.channel(&server, &mut trust).await;
    engine::run(&w.input(&m), Some(w.dl(&server)), &ap)
        .await
        .unwrap();

    // schedule 1.1.0 (a changed patch MPQ + a new big one) for tomorrow
    std::fs::write(
        w.root.join("overlay/Data/patch-BB.MPQ"),
        FakeMpq::bytes(&[("Interface\\FrameXML\\bb.lua", "02")]),
    )
    .unwrap();
    write_tree(
        &w.root.join("overlay"),
        &[("Data/patch-BB-2.MPQ", FakeMpq::bytes(&[("x", "y")]))],
    );
    let tomorrow = (time::OffsetDateTime::now_utc() + time::Duration::days(1))
        .replace_nanosecond(0)
        .unwrap()
        .format(&Rfc3339)
        .unwrap();
    let v2 = w.publish("1.1.0", Some(tomorrow.clone()));
    assert_eq!(v2.go_live.as_deref(), Some(tomorrow.as_str()));
    let fd = FeedDir::new(&w.feed);
    ops::verify(&fd, &w.keys, true).unwrap().result().unwrap();

    // old launcher: channel pointer only → still 1.0.0, nothing to do
    let old = w.channel(&server, &mut trust).await;
    assert_eq!(old, v1);

    // new launcher: the scheduled pointer is upcoming; pre-download it
    let c = FeedClient::new(url::Url::parse(&server.url()).unwrap(), Some(TOKEN.into())).unwrap();
    let s = c
        .fetch_scheduled(&old, &w.keys, &mut trust, time::OffsetDateTime::now_utc())
        .await
        .unwrap()
        .unwrap();
    assert_eq!(s.manifest, v2);
    assert!(!s.manifest.is_live_at(time::OffsetDateTime::now_utc()));
    let before = tree_hashes(&w.profile);
    server.clear_requests();
    let out = engine::predownload(&w.input(&s.manifest), w.dl(&server))
        .await
        .unwrap();
    println!(
        "E2E pre-download: {} objects, {} bytes staged, {} object requests",
        out.record.objects.len(),
        out.record.bytes,
        server.object_requests()
    );
    assert!(out.record.complete);
    assert_eq!(server.object_requests(), 2);
    assert_eq!(
        tree_hashes(&w.profile),
        before,
        "nothing unreleased in the game folder"
    );

    // the owner's go-live (here: with a clock past goLive) moves the pointer, no key needed
    let r = ops::go_live(&fd, "test", None, Some("2100-01-01T00:00:00Z".into())).unwrap();
    assert!(
        matches!(
            r,
            ops::GoLive::Published {
                resigned: false,
                ..
            }
        ),
        "{r:?}"
    );
    ops::verify(&fd, &w.keys, true).unwrap().result().unwrap();

    // every launcher now sees 1.1.0 on the channel; the update downloads nothing
    let now = w.channel(&server, &mut trust).await;
    assert_eq!(now, v2);
    server.clear_requests();
    let run = engine::run(&w.input(&now), Some(w.dl(&server)), &ap)
        .await
        .unwrap();
    assert!(run.applied);
    assert!(run.download.is_none());
    assert_eq!(server.object_requests(), 0);
    let expect: std::collections::BTreeMap<String, String> = v2
        .files
        .iter()
        .map(|f| (f.path.clone(), f.sha256.clone()))
        .collect();
    assert_eq!(tree_hashes(&w.profile), expect);
}
