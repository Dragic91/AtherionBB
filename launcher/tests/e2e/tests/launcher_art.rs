//! D-036 launcher-art layer, end to end over HTTP with a feed token: bb-publish builds an art release into the
//! feed's `launcher-art/` sub-feed (and refuses the wrong folder either way), the launcher side fetches it with
//! the art product, verifies the signature, installs the flat files with the normal engine, and a game
//! client and an art client each refuse the other's manifest. Synthetic bytes only (never client files).

use std::path::Path;

use bb_publish::build::{BuildOptions, build};
use bb_publish::feeddir::Signer;
use bb_publish::mpq::FakeMpq;
use bb_testkit::{FeedServer, det_bytes, sha256_hex, tree_hashes, write_tree};
use bb_update::apply::ApplyOptions;
use bb_update::download::DownloadOptions;
use bb_update::engine;
use bb_update::feed::FeedClient;
use bb_update::plan::PlanInput;
use bb_update::trust::{Request, TrustStore};

const TOKEN: &str = "e2e-art-token";

fn opts<'a>(feed: &'a Path, signer: &'a Signer) -> BuildOptions<'a> {
    BuildOptions {
        feed,
        dry_run: false,
        public: false,
        signer: Some(signer),
        mpq: Some(&FakeMpq),
        now: None,
        go_live: None,
    }
}

const ART_TOML: &str = r#"schema = 1
product = "bronzebeard-launcher-art"
version = "1.0.0"
channel = "stable"
notes = "art"

[[layer]]
source = "art"
origin = "client"
"#;

const GAME_TOML: &str = r#"schema = 1
version = "0.1.0"
channel = "stable"

[[layer]]
source = "client"
origin = "client"

[modes]
"Ascension.exe" = "required"
"Extensions.dll" = "required"
"#;

#[tokio::test(flavor = "multi_thread")]
async fn launcher_art_sub_feed_end_to_end() {
    let d = tempfile::tempdir().unwrap();
    let root = d.path();
    let signer = Signer {
        key: bb_sign::generate_key(),
        key_id: "bb-feed-e2e".into(),
    };
    let mut keys = bb_sign::TrustedKeys::new();
    keys.insert(&signer.key_id, signer.key.verifying_key());
    let art_files = [
        ("hero-a-poster.png", det_bytes(11, 40_000)),
        ("hero-a.webm", det_bytes(12, 700_000)),
        ("hero-b.webm", det_bytes(13, 300_000)),
    ];
    write_tree(&root.join("art"), &art_files);
    write_tree(
        &root.join("client"),
        &[
            ("Ascension.exe", det_bytes(1, 3000)),
            ("Extensions.dll", det_bytes(2, 2000)),
        ],
    );
    std::fs::write(root.join("art.toml"), ART_TOML).unwrap();
    std::fs::write(root.join("game.toml"), GAME_TOML).unwrap();
    let feed = root.join("feed");
    let art_feed = feed.join("launcher-art");

    // the publisher keeps each product in its own folder
    let Err(e) = build(&root.join("art.toml"), &opts(&feed, &signer)) else {
        panic!("art release accepted at the feed root")
    };
    assert!(e.to_string().contains("launcher-art"), "{e}");
    let Err(e) = build(&root.join("game.toml"), &opts(&art_feed, &signer)) else {
        panic!("game release accepted in launcher-art")
    };
    assert!(e.to_string().contains("feed root"), "{e}");
    let game = build(&root.join("game.toml"), &opts(&feed, &signer))
        .unwrap()
        .manifest;
    let art = build(&root.join("art.toml"), &opts(&art_feed, &signer))
        .unwrap()
        .manifest;
    assert_eq!(art.product, bb_manifest::ART_PRODUCT);
    assert_eq!(art.files.len(), 3);
    // a flat file that is not art-shaped is refused at build time
    write_tree(&root.join("bad"), &[("Data/x.MPQ", det_bytes(3, 10))]);
    std::fs::write(
        root.join("bad.toml"),
        ART_TOML
            .replace("source = \"art\"", "source = \"bad\"")
            .replace("1.0.0", "1.0.1"),
    )
    .unwrap();
    assert!(build(&root.join("bad.toml"), &opts(&art_feed, &signer)).is_err());

    let server = FeedServer::start(&feed, Some(TOKEN)).await;
    let base = url::Url::parse(&server.url()).unwrap();
    let art_url = base.join("launcher-art/").unwrap();
    let now = time::OffsetDateTime::now_utc();

    // the launcher's art client (product = art) accepts the art channel
    let mut art_client = FeedClient::new(art_url.clone(), Some(TOKEN.into())).unwrap();
    art_client.product = Some(bb_manifest::ART_PRODUCT.into());
    let mut art_trust = TrustStore::default();
    let (m, _) = art_client
        .fetch_manifest(Request::Channel("stable"), &keys, &mut art_trust, now)
        .await
        .unwrap();
    assert_eq!(m, art);
    assert_eq!(art_trust.highest_sequence["stable"], 1);

    // ...and refuses the game manifest; the game client refuses the art manifest
    let mut wrong = FeedClient::new(base.clone(), Some(TOKEN.into())).unwrap();
    wrong.product = Some(bb_manifest::ART_PRODUCT.into());
    let e = wrong
        .fetch_manifest(
            Request::Channel("stable"),
            &keys,
            &mut TrustStore::default(),
            now,
        )
        .await
        .unwrap_err();
    assert_eq!(e.code(), "manifest_invalid", "{e}");
    let game_client = FeedClient::new(art_url.clone(), Some(TOKEN.into())).unwrap();
    let e = game_client
        .fetch_manifest(
            Request::Channel("stable"),
            &keys,
            &mut TrustStore::default(),
            now,
        )
        .await
        .unwrap_err();
    assert_eq!(e.code(), "manifest_invalid", "{e}");
    let ok_game = FeedClient::new(base.clone(), Some(TOKEN.into())).unwrap();
    let (g, _) = ok_game
        .fetch_manifest(
            Request::Channel("stable"),
            &keys,
            &mut TrustStore::default(),
            now,
        )
        .await
        .unwrap();
    assert_eq!(g, game);

    // no token: refused by the feed like every private path
    let anon = FeedClient::new(art_url.clone(), None).unwrap();
    assert!(
        anon.fetch_manifest(
            Request::Channel("stable"),
            &keys,
            &mut TrustStore::default(),
            now
        )
        .await
        .is_err()
    );

    // install with the normal engine into the launcher's art folder (objects come from launcher-art/objects)
    let dir = root.join("Local/Bronzebeard/Launcher/launcher-art");
    let mut dl = DownloadOptions::new(art_url.clone());
    dl.token = Some(TOKEN.into());
    let input = PlanInput::new(&dir, &m, "pristine");
    let out = engine::run(&input, Some(dl), &ApplyOptions::default())
        .await
        .unwrap();
    assert!(out.applied);
    assert_eq!(out.plan.add.len(), 3);
    let have = tree_hashes(&dir);
    for (name, data) in &art_files {
        assert_eq!(have.get(*name), Some(&sha256_hex(data)), "{name}");
    }
    let visible: Vec<_> = have
        .keys()
        .filter(|k| !k.starts_with(".bronzebeard/"))
        .collect();
    assert_eq!(
        visible.len(),
        3,
        "only the art files beside the engine's meta folder: {visible:?}"
    );
    assert!(
        server
            .requests()
            .iter()
            .filter(|r| r.path.contains("/objects/"))
            .all(|r| r.path.starts_with("/launcher-art/objects/")),
        "art objects come from the sub-feed"
    );

    // second run: up to date, nothing downloaded
    server.clear_requests();
    let mut dl = DownloadOptions::new(art_url.clone());
    dl.token = Some(TOKEN.into());
    let out = engine::run(
        &PlanInput::new(&dir, &m, "pristine"),
        Some(dl),
        &ApplyOptions::default(),
    )
    .await
    .unwrap();
    assert!(!out.plan.needs_update && !out.applied);
    assert_eq!(server.object_requests(), 0);
    println!(
        "launcher-art e2e: art 1.0.0 ({} files) installed from {art_url}, game 0.1.0 at the root untouched",
        m.files.len()
    );
}
