//! E2E-0 (LAUNCHER.md §6.4): publish fixture v1 → launcher core installs into a temp profile →
//! publish v2 → update → corrupt + delete files → repair → rollback to v1 → kill mid-apply →
//! restart recovers. Over HTTP with a feed token, signatures and anti-rollback in force.
//! Synthetic data only (never client files).

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::time::Instant;

use bb_manifest::Manifest;
use bb_publish::build::{BuildOptions, build};
use bb_publish::feeddir::{FeedDir, Signer};
use bb_publish::mpq::FakeMpq;
use bb_publish::ops;
use bb_testkit::{FeedServer, det_bytes, tree_hashes, write_tree};
use bb_update::apply::ApplyOptions;
use bb_update::download::DownloadOptions;
use bb_update::engine;
use bb_update::failpoint::Failpoints;
use bb_update::feed::FeedClient;
use bb_update::plan::{PlanInput, PlanMode};
use bb_update::trust::{Request, TrustStore};

const TOKEN: &str = "e2e-device-token";

struct World {
    _d: tempfile::TempDir,
    root: PathBuf,
    feed: PathBuf,
    profile: PathBuf,
    signer: Signer,
    keys: bb_sign::TrustedKeys,
    trust: TrustStore,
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
                ("Data/common.MPQ", det_bytes(3, 2_000_000)),
                ("Data/expansion.MPQ", det_bytes(4, 1_500_000)),
                ("Data/enUS/locale-enUS.MPQ", det_bytes(5, 400_000)),
                ("WTF/Config.wtf", b"SET realmList \"old\"\r\n".to_vec()),
            ],
        );
        write_tree(
            &root.join("overlay"),
            &[
                (
                    "Data/patch-BB.MPQ",
                    FakeMpq::bytes(&[("Interface\\FrameXML\\bb.lua", "01")]),
                ),
                ("bronzebeard.txt", b"v1".to_vec()),
            ],
        );
        World {
            feed: root.join("feed"),
            profile: root.join("Games/Bronzebeard/pristine"),
            _d: d,
            root,
            signer,
            keys,
            trust: TrustStore::default(),
        }
    }

    fn publish(&self, version: &str) -> Manifest {
        let toml = format!(
            r#"schema = 1
version = "{version}"
channel = "test"
notes = "E2E {version}"

[[layer]]
source = "client"
origin = "client"
exclude = ["WTF/**"]

[[layer]]
source = "overlay"
origin = "own"

[modes]
"Ascension.exe" = "required"
"Extensions.dll" = "required"
"#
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
            go_live: None,
        };
        build(&p, &o).unwrap().manifest
    }

    async fn fetch(&mut self, server: &FeedServer) -> Result<Manifest, bb_update::Error> {
        let c = FeedClient::new(url::Url::parse(&server.url()).unwrap(), Some(TOKEN.into()))?;
        let (m, _) = c
            .fetch_manifest(
                Request::Channel("test"),
                &self.keys,
                &mut self.trust,
                time::OffsetDateTime::now_utc(),
            )
            .await?;
        Ok(m)
    }

    fn dl(&self, server: &FeedServer) -> DownloadOptions {
        let mut o = DownloadOptions::new(url::Url::parse(&server.url()).unwrap());
        o.token = Some(TOKEN.into());
        o
    }

    fn input<'a>(&'a self, m: &'a Manifest, mode: PlanMode) -> PlanInput<'a> {
        let mut i = PlanInput::new(&self.profile, m, "pristine");
        i.mode = mode;
        i
    }

    fn player_files(&self) -> Vec<(&'static str, Vec<u8>)> {
        vec![
            ("WTF/Config.wtf", b"SET gxWindow \"1\"\r\n".to_vec()),
            ("WTF/Account/ME/SavedVariables/x.lua", b"x = 1".to_vec()),
            (
                "Interface/AddOns/MyAddon/MyAddon.toc",
                b"## Title: Mine".to_vec(),
            ),
            ("Screenshots/shot.jpg", b"jpeg".to_vec()),
        ]
    }
}

fn expected(m: &Manifest, player: &[(&str, Vec<u8>)]) -> BTreeMap<String, String> {
    let none = Default::default();
    let mut e: BTreeMap<String, String> = m
        .targets("pristine", &none)
        .map(|f| (f.path.clone(), f.sha256.clone()))
        .collect();
    for (p, d) in player {
        e.insert(p.to_string(), bb_testkit::sha256_hex(d));
    }
    e
}

fn rel(root: &Path, p: &str) -> PathBuf {
    bb_testkit::rel_path(root, p)
}

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn e2e0_publish_install_update_repair_rollback_crash_recover() {
    let t0 = Instant::now();
    let mut w = World::new();
    let ap = ApplyOptions::default();

    // 1. publish v1 to test, serve the feed with a device token
    let v1 = w.publish("1.0.0");
    let server = FeedServer::start(&w.feed, Some(TOKEN)).await;

    // 2. fresh install into an empty profile
    let m = w.fetch(&server).await.unwrap();
    assert_eq!(m, v1);
    let out = engine::run(&w.input(&m, PlanMode::Update), Some(w.dl(&server)), &ap)
        .await
        .unwrap();
    let dl = out.download.unwrap();
    println!(
        "E2E-0 step 2 install v1: {} files, {} objects, {} bytes downloaded in {} ms",
        out.plan.add.len(),
        dl.objects,
        dl.bytes_received,
        dl.elapsed_ms
    );
    assert_eq!(dl.bytes_received, v1.total_size());
    assert_eq!(tree_hashes(&w.profile), expected(&v1, &[]));
    write_tree(&w.profile, &w.player_files());
    let player = w.player_files();

    // up to date: second check downloads nothing and writes nothing
    server.clear_requests();
    let out = engine::run(&w.input(&m, PlanMode::Update), Some(w.dl(&server)), &ap)
        .await
        .unwrap();
    assert!(!out.plan.needs_update && !out.applied);
    assert_eq!(server.object_requests(), 0);

    // 3. publish v2: patch changed, file added, file removed, exe patched
    std::fs::write(
        w.root.join("overlay/Data/patch-BB.MPQ"),
        FakeMpq::bytes(&[("Interface\\FrameXML\\bb.lua", "02")]),
    )
    .unwrap();
    std::fs::write(w.root.join("overlay/bronzebeard.txt"), b"v2").unwrap();
    std::fs::write(w.root.join("overlay/Ascension.exe"), det_bytes(11, 300_100)).unwrap();
    write_tree(
        &w.root.join("overlay"),
        &[("Data/patch-BB-2.MPQ", FakeMpq::bytes(&[]))],
    );
    std::fs::remove_file(w.root.join("client/Data/expansion.MPQ")).unwrap();
    let v2 = w.publish("1.1.0");
    server.clear_requests();
    let m = w.fetch(&server).await.unwrap();
    assert_eq!(m.version, "1.1.0");
    let out = engine::run(&w.input(&m, PlanMode::Update), Some(w.dl(&server)), &ap)
        .await
        .unwrap();
    println!(
        "E2E-0 step 3 update v1→v2: add {} replace {} delete {} keep {}; {} objects fetched",
        out.plan.add.len(),
        out.plan.replace.len(),
        out.plan.delete.len(),
        out.plan.keep.len(),
        server.object_requests()
    );
    assert_eq!(
        server.object_requests(),
        4,
        "only the changed/new objects are fetched"
    );
    assert_eq!(tree_hashes(&w.profile), expected(&v2, &player));

    // 4. corrupt one file, delete another → repair restores both, player files untouched
    let mut b = std::fs::read(rel(&w.profile, "Data/common.MPQ")).unwrap();
    b[12345] ^= 0xFF;
    std::fs::write(rel(&w.profile, "Data/common.MPQ"), b).unwrap();
    std::fs::remove_file(rel(&w.profile, "Extensions.dll")).unwrap();
    let verify = engine::run(&w.input(&m, PlanMode::Verify), None, &ap)
        .await
        .unwrap();
    assert_eq!(verify.plan.replace.len() + verify.plan.add.len(), 2);
    let out = engine::run(&w.input(&m, PlanMode::Repair), Some(w.dl(&server)), &ap)
        .await
        .unwrap();
    assert_eq!(out.plan.replace.len(), 1);
    assert_eq!(out.plan.add.len(), 1);
    assert_eq!(tree_hashes(&w.profile), expected(&v2, &player));

    // 5. server-side rollback of test to 1.0.0 (new sequence) reaches the launcher as an update
    let rb = ops::rollback(&FeedDir::new(&w.feed), "test", "1.0.0", &w.signer, None).unwrap();
    assert_eq!(rb.sequence, 3);
    let m = w.fetch(&server).await.unwrap();
    assert_eq!(m.rollback_of.as_deref(), Some("1.0.0"));
    let out = engine::run(&w.input(&m, PlanMode::Update), Some(w.dl(&server)), &ap)
        .await
        .unwrap();
    assert!(out.applied);
    assert_eq!(tree_hashes(&w.profile), expected(&v1, &player));
    // a replay of the older v2 channel file is refused now
    let hist2 = std::fs::read(w.feed.join("history/test/00000002.json")).unwrap();
    let sig2 = std::fs::read(w.feed.join("history/test/00000002.json.sig")).unwrap();
    let e = bb_update::trust::accept(
        &hist2,
        &sig2,
        &w.keys,
        Request::Channel("test"),
        &mut w.trust,
        time::OffsetDateTime::now_utc(),
    )
    .unwrap_err();
    assert_eq!(e.code(), "rollback_refused");

    // 6. publish v3, kill the launcher mid-apply, restart → recovery + update converge on v3
    std::fs::write(w.root.join("overlay/bronzebeard.txt"), b"v3").unwrap();
    let v3 = w.publish("1.2.0");
    let m = w.fetch(&server).await.unwrap();
    assert_eq!(m.version, "1.2.0");
    let crash = ApplyOptions {
        failpoints: Failpoints::new(Arc::new(|n: &str| n == "placed:1")),
        ..ApplyOptions::default()
    };
    let e = engine::run(&w.input(&m, PlanMode::Update), Some(w.dl(&server)), &crash)
        .await
        .unwrap_err();
    assert!(matches!(e, bb_update::Error::Failpoint(_)), "{e}");
    assert!(
        w.profile.join(".bronzebeard/transaction.json").exists(),
        "journal left behind by the crash"
    );
    let rec = bb_update::apply::recover(&w.profile, &Failpoints::default()).unwrap();
    assert_eq!(rec, bb_update::apply::Recovery::RolledBack);
    assert_eq!(
        tree_hashes(&w.profile),
        expected(&v1, &player),
        "recovery restores the exact old release"
    );
    server.clear_requests();
    let out = engine::run(&w.input(&m, PlanMode::Update), Some(w.dl(&server)), &ap)
        .await
        .unwrap();
    assert!(out.applied);
    assert_eq!(tree_hashes(&w.profile), expected(&v3, &player));
    println!(
        "E2E-0 step 6 after crash: re-fetched {} objects (the rest were kept in downloads/)",
        server.object_requests()
    );

    // 7. the feed itself is consistent
    ops::verify(&FeedDir::new(&w.feed), &w.keys, true)
        .unwrap()
        .result()
        .unwrap();
    println!("E2E-0 PASSED in {} ms", t0.elapsed().as_millis());
}

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn e2e0_parallel_vs_sequential_timing() {
    // Same release installed with maxParallelDownloads=1 and =4 against a feed that adds
    // per-chunk latency (stand-in for the LAN live check in P16.3, which needs the owner's feed host).
    let w = World::new();
    w.publish("1.0.0");
    let server = FeedServer::start(&w.feed, Some(TOKEN)).await;
    server.set_chunk_delay(Some(std::time::Duration::from_millis(2)));
    let mut times = vec![];
    for par in [1usize, 4] {
        let mut w2 = World {
            profile: w.root.join(format!("p{par}")),
            trust: TrustStore::default(),
            ..World::new_shared(&w)
        };
        let m = w2.fetch(&server).await.unwrap();
        let mut dl = w2.dl(&server);
        dl.parallel = par;
        let t = Instant::now();
        engine::run(
            &w2.input(&m, PlanMode::Update),
            Some(dl),
            &ApplyOptions::default(),
        )
        .await
        .unwrap();
        times.push(t.elapsed().as_millis());
        assert_eq!(tree_hashes(&w2.profile).len(), m.files.len());
    }
    println!(
        "E2E-0 timing: maxParallelDownloads=1 → {} ms, =4 → {} ms",
        times[0], times[1]
    );
    assert!(
        times[1] < times[0],
        "parallel should beat sequential with per-chunk latency"
    );
}

impl World {
    /// Same feed/keys, separate profile (for the timing test).
    fn new_shared(w: &World) -> World {
        World {
            _d: tempfile::tempdir().unwrap(),
            root: w.root.clone(),
            feed: w.feed.clone(),
            profile: w.profile.clone(),
            signer: Signer {
                key: w.signer.key.clone(),
                key_id: w.signer.key_id.clone(),
            },
            keys: w.keys.clone(),
            trust: TrustStore::default(),
        }
    }
}
