//! T-SIG (manifest acceptance part) and T-ROLL (launcher side): signature, channel binding,
//! expiry, anti-rollback, pinning, plus the feed client over HTTP.

use bb_testkit::{FeedServer, FixtureFeed, manifest_for};
use bb_update::Error;
use bb_update::feed::FeedClient;
use bb_update::trust::{Request, TrustStore, accept};
use time::OffsetDateTime;
use time::macros::datetime;

const NOW: OffsetDateTime = datetime!(2026-11-12 00:00 UTC);

fn files() -> Vec<bb_testkit::FixFile> {
    vec![
        bb_testkit::FixFile::new("Ascension.exe", b"exe".to_vec()),
        bb_testkit::FixFile::new("Extensions.dll", b"dll".to_vec()),
    ]
}

fn signed(feed: &FixtureFeed, channel: &str, ver: &str, seq: u64) -> (Vec<u8>, Vec<u8>) {
    let b = manifest_for(channel, ver, seq, &files()).to_json_bytes();
    let s = bb_sign::sign(&b, &feed.key, &feed.key_id).to_json_bytes();
    (b, s)
}

#[test]
fn good_manifest_is_accepted_and_raises_sequence() {
    let d = tempfile::tempdir().unwrap();
    let feed = FixtureFeed::new(d.path());
    let keys = feed.trusted_keys();
    let mut t = TrustStore::default();
    let (b, s) = signed(&feed, "stable", "1.0.0", 5);
    let m = accept(&b, &s, &keys, Request::Channel("stable"), &mut t, NOW).unwrap();
    assert_eq!(m.version, "1.0.0");
    assert_eq!(t.highest_sequence["stable"], 5);
    // equal sequence (re-fetch) is fine
    accept(&b, &s, &keys, Request::Channel("stable"), &mut t, NOW).unwrap();
}

#[test]
fn flipped_byte_and_wrong_key_refused() {
    let d = tempfile::tempdir().unwrap();
    let feed = FixtureFeed::new(d.path());
    let keys = feed.trusted_keys();
    let mut t = TrustStore::default();
    let (mut b, s) = signed(&feed, "stable", "1.0.0", 1);
    let i = b.len() / 2;
    b[i] ^= 1;
    let e = accept(&b, &s, &keys, Request::Channel("stable"), &mut t, NOW).unwrap_err();
    assert_eq!(e.code(), "sig_invalid");
    // signed by a key we do not pin
    let other = FixtureFeed::new(d.path());
    let mut other = other;
    other.key_id = "bb-feed-rogue".into();
    let (b, s) = signed(&other, "stable", "1.0.0", 1);
    let e = accept(&b, &s, &keys, Request::Channel("stable"), &mut t, NOW).unwrap_err();
    assert_eq!(e.code(), "sig_unknown_key");
    assert!(t.highest_sequence.is_empty(), "nothing recorded on failure");
}

#[test]
fn wrong_channel_refused() {
    let d = tempfile::tempdir().unwrap();
    let feed = FixtureFeed::new(d.path());
    let (b, s) = signed(&feed, "test", "1.0.0", 1);
    let e = accept(
        &b,
        &s,
        &feed.trusted_keys(),
        Request::Channel("stable"),
        &mut TrustStore::default(),
        NOW,
    )
    .unwrap_err();
    assert_eq!(e.code(), "wrong_channel");
}

#[test]
fn expired_manifest_refused() {
    let d = tempfile::tempdir().unwrap();
    let feed = FixtureFeed::new(d.path());
    let mut m = manifest_for("stable", "1.0.0", 1, &files());
    m.expires_at = Some("2026-11-11T00:00:00Z".into());
    let b = m.to_json_bytes();
    let s = bb_sign::sign(&b, &feed.key, &feed.key_id).to_json_bytes();
    let e = accept(
        &b,
        &s,
        &feed.trusted_keys(),
        Request::Channel("stable"),
        &mut TrustStore::default(),
        NOW,
    )
    .unwrap_err();
    assert_eq!(e.code(), "feed_stale");
}

#[test]
fn lower_sequence_refused_unless_pinned() {
    let d = tempfile::tempdir().unwrap();
    let feed = FixtureFeed::new(d.path());
    let keys = feed.trusted_keys();
    let mut t = TrustStore::default();
    let (b1, s1) = signed(&feed, "stable", "1.0.0", 1);
    let (b2, s2) = signed(&feed, "stable", "1.1.0", 2);
    accept(&b2, &s2, &keys, Request::Channel("stable"), &mut t, NOW).unwrap();
    // replay of the old channel file (freeze / rollback attack)
    let e = accept(&b1, &s1, &keys, Request::Channel("stable"), &mut t, NOW).unwrap_err();
    assert!(
        matches!(
            e,
            Error::RollbackRefused {
                got: 1,
                highest: 2,
                ..
            }
        ),
        "{e}"
    );
    // a real rollback is a new sequence with old content → accepted
    let mut rb = manifest_for("stable", "1.0.0", 3, &files());
    rb.rollback_of = Some("1.0.0".into());
    let b3 = rb.to_json_bytes();
    let s3 = bb_sign::sign(&b3, &feed.key, &feed.key_id).to_json_bytes();
    let m = accept(&b3, &s3, &keys, Request::Channel("stable"), &mut t, NOW).unwrap();
    assert_eq!(m.rollback_of.as_deref(), Some("1.0.0"));
    assert_eq!(t.highest_sequence["stable"], 3);
    // user pin of an exact version may go lower, and does not move the high-water mark
    let m = accept(
        &b1,
        &s1,
        &keys,
        Request::Pinned {
            channel: "stable",
            version: "1.0.0",
        },
        &mut t,
        NOW,
    )
    .unwrap();
    assert_eq!(m.sequence, 1);
    assert_eq!(t.highest_sequence["stable"], 3);
    let e = accept(
        &b1,
        &s1,
        &keys,
        Request::Pinned {
            channel: "stable",
            version: "1.1.0",
        },
        &mut t,
        NOW,
    )
    .unwrap_err();
    assert_eq!(e.code(), "pin_mismatch");
}

#[test]
fn trust_store_persists() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("trust.json");
    let mut t = TrustStore::load(&p).unwrap();
    t.highest_sequence.insert("stable".into(), 9);
    t.save(&p).unwrap();
    assert_eq!(TrustStore::load(&p).unwrap().highest_sequence["stable"], 9);
}

#[tokio::test]
async fn feed_client_fetches_verifies_and_maps_errors() {
    let d = tempfile::tempdir().unwrap();
    let feed = FixtureFeed::new(d.path());
    let server = FeedServer::start(d.path(), Some("tok")).await;
    let url = url::Url::parse(&server.url()).unwrap();
    let keys = feed.trusted_keys();
    let client = FeedClient::new(url.clone(), Some("tok".into())).unwrap();
    let mut t = TrustStore::default();
    // nothing published yet
    let e = client
        .fetch_manifest(Request::Channel("test"), &keys, &mut t, NOW)
        .await
        .unwrap_err();
    assert_eq!(e.code(), "no_release");
    let m = manifest_for("test", "1.0.0", 1, &files());
    feed.publish(&m, &files());
    let (got, _) = client
        .fetch_manifest(Request::Channel("test"), &keys, &mut t, NOW)
        .await
        .unwrap();
    assert_eq!(got, m);
    let (pinned, _) = client
        .fetch_manifest(
            Request::Pinned {
                channel: "test",
                version: "1.0.0",
            },
            &keys,
            &mut t,
            NOW,
        )
        .await
        .unwrap();
    assert_eq!(pinned.version, "1.0.0");
    // no token → login
    let anon = FeedClient::new(url.clone(), None).unwrap();
    let e = anon
        .fetch_manifest(Request::Channel("test"), &keys, &mut t, NOW)
        .await
        .unwrap_err();
    assert_eq!(e.code(), "login_required");
    // busy
    server.add_fault("/channels/", bb_testkit::Fault::Status(503), 1);
    let e = client
        .fetch_manifest(Request::Channel("test"), &keys, &mut t, NOW)
        .await
        .unwrap_err();
    assert_eq!(e.code(), "feed_busy");
    // tampered on the server
    let p = d.path().join("channels/test.json");
    let mut b = std::fs::read(&p).unwrap();
    b[20] ^= 1;
    std::fs::write(&p, b).unwrap();
    let e = client
        .fetch_manifest(Request::Channel("test"), &keys, &mut t, NOW)
        .await
        .unwrap_err();
    assert_eq!(e.code(), "sig_invalid");
    // missing .sig
    std::fs::remove_file(d.path().join("channels/test.json.sig")).unwrap();
    let e = client
        .fetch_manifest(Request::Channel("test"), &keys, &mut t, NOW)
        .await
        .unwrap_err();
    assert_eq!(e.code(), "sig_malformed");
}
