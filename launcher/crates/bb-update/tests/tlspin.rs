//! T-PIN: `feedCaPin` TLS pinning (LAUNCHER.md §2.8 / §5), fixture certificates from
//! `tests/fixtures/tls/gen.sh` (throwaway test keys). Verifier cases first, then real TLS handshakes
//! against an in-process rustls server through the feed and download clients.

use std::io::{Read, Write};
use std::net::TcpListener;
use std::sync::Arc;
use std::time::Duration;

use bb_update::download::{DownloadOptions, download_objects};
use bb_update::feed::FeedClient;
use bb_update::plan::ObjectReq;
use bb_update::tlspin::{CaPin, PinnedVerifier};
use rustls::CertificateError;
use rustls::client::danger::ServerCertVerifier;
use rustls::pki_types::{CertificateDer, PrivateKeyDer, PrivatePkcs8KeyDer, ServerName, UnixTime};
use sha2::{Digest, Sha256};

fn der(name: &str) -> CertificateDer<'static> {
    let p = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("tests/fixtures/tls")
        .join(format!("{name}.der"));
    CertificateDer::from(std::fs::read(&p).unwrap_or_else(|e| panic!("{}: {e}", p.display())))
}

fn pin_of(name: &str) -> CaPin {
    CaPin::of_der(der(name).as_ref())
}

fn hex_pin(name: &str) -> String {
    hex::encode(Sha256::digest(der(name).as_ref()))
}

/// 2026-11-14 (inside every fixture's validity except `leaf-expired`).
fn now() -> UnixTime {
    UnixTime::since_unix_epoch(Duration::from_secs(1_794_643_200))
}

fn verify(pin: CaPin, leaf: &str, chain: &[&str], host: &str) -> Result<(), rustls::Error> {
    let v = PinnedVerifier::new(pin);
    let inter: Vec<_> = chain.iter().map(|n| der(n)).collect();
    let name = ServerName::try_from(host.to_string()).unwrap();
    v.verify_server_cert(&der(leaf), &inter, &name, &[], now())
        .map(|_| ())
}

#[test]
fn pinned_root_sent_by_the_server_is_accepted() {
    // Caddy `issuer internal { sign_with_root }`: leaf + root
    verify(pin_of("root"), "leaf", &["root"], "localhost").unwrap();
    verify(pin_of("root"), "leaf", &["root"], "127.0.0.1").unwrap();
}

#[test]
fn pinned_intermediate_is_accepted() {
    // Caddy default `tls internal`: leaf + intermediate (root not sent)
    verify(pin_of("inter"), "leaf-inter", &["inter"], "localhost").unwrap();
}

#[test]
fn root_pin_is_refused_when_the_server_does_not_send_the_root() {
    // why the feed site needs `sign_with_root`: the default chain never shows the root
    let e = verify(pin_of("root"), "leaf-inter", &["inter"], "localhost").unwrap_err();
    assert!(e.to_string().contains("feedCaPin"), "{e}");
    let e = verify(pin_of("root"), "leaf", &[], "localhost").unwrap_err();
    assert!(e.to_string().contains("feedCaPin"), "{e}");
}

#[test]
fn wrong_pin_is_refused() {
    let e = verify(pin_of("other-root"), "leaf", &["root"], "localhost").unwrap_err();
    assert!(e.to_string().contains("feedCaPin"), "{e}");
    let e = verify(CaPin([0u8; 32]), "leaf", &["root"], "localhost").unwrap_err();
    assert!(e.to_string().contains("feedCaPin"), "{e}");
}

#[test]
fn pinned_cert_in_the_chain_does_not_vouch_for_a_leaf_it_did_not_sign() {
    // a server that appends our root to another CA's leaf: the pin matches, the signature does not
    let e = verify(pin_of("root"), "other-leaf", &["root"], "localhost").unwrap_err();
    assert!(matches!(e, rustls::Error::InvalidCertificate(_)), "{e:?}");
    let e = verify(
        pin_of("root"),
        "other-leaf",
        &["other-root", "root"],
        "localhost",
    )
    .unwrap_err();
    assert!(matches!(e, rustls::Error::InvalidCertificate(_)), "{e:?}");
}

#[test]
fn expired_leaf_is_refused() {
    let e = verify(pin_of("root"), "leaf-expired", &["root"], "localhost").unwrap_err();
    assert!(
        matches!(
            e,
            rustls::Error::InvalidCertificate(CertificateError::Expired)
                | rustls::Error::InvalidCertificate(CertificateError::ExpiredContext { .. })
        ),
        "{e:?}"
    );
}

#[test]
fn wrong_hostname_is_refused() {
    for host in ["feed.example", "192.168.1.10"] {
        let e = verify(pin_of("root"), "leaf", &["root"], host).unwrap_err();
        assert!(
            matches!(
                e,
                rustls::Error::InvalidCertificate(CertificateError::NotValidForName)
                    | rustls::Error::InvalidCertificate(
                        CertificateError::NotValidForNameContext { .. }
                    )
            ),
            "{host}: {e:?}"
        );
    }
}

#[test]
fn self_signed_leaf_can_be_pinned_directly() {
    verify(pin_of("selfsigned"), "selfsigned", &[], "localhost").unwrap();
    verify(pin_of("root"), "selfsigned", &["root"], "localhost").unwrap_err();
}

#[test]
fn pin_parsing() {
    let h = hex_pin("root");
    assert_eq!(CaPin::parse(&h).unwrap(), pin_of("root"));
    assert_eq!(CaPin::parse(&h.to_uppercase()).unwrap(), pin_of("root"));
    // OpenSSL / certutil fingerprint style
    let colons = h
        .as_bytes()
        .chunks(2)
        .map(|c| std::str::from_utf8(c).unwrap().to_uppercase())
        .collect::<Vec<_>>()
        .join(":");
    assert_eq!(CaPin::parse(&colons).unwrap(), pin_of("root"));
    for bad in ["", "zz", &h[..62], &format!("{h}00"), &h.replace('a', "g")] {
        let e = CaPin::parse(bad).unwrap_err();
        assert_eq!(e.code(), "feed_misconfigured", "{bad}");
    }
    // a malformed pin never falls back to "no pin"
    assert!(
        FeedClient::with_ca_pin(
            url::Url::parse("https://127.0.0.1/").unwrap(),
            None,
            Some("nope")
        )
        .is_err()
    );
}

// ---- real handshakes ---------------------------------------------------------------------------

/// Minimal HTTPS server (leaf key from the fixtures): answers every request with `body`.
fn tls_server(chain: &[&str], body: &'static [u8]) -> u16 {
    let certs: Vec<_> = chain.iter().map(|n| der(n)).collect();
    let key = PrivateKeyDer::Pkcs8(PrivatePkcs8KeyDer::from(
        std::fs::read(
            std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
                .join("tests/fixtures/tls/leaf.key.der"),
        )
        .unwrap(),
    ));
    let cfg = rustls::ServerConfig::builder_with_provider(Arc::new(
        rustls::crypto::ring::default_provider(),
    ))
    .with_safe_default_protocol_versions()
    .unwrap()
    .with_no_client_auth()
    .with_single_cert(certs, key)
    .unwrap();
    let cfg = Arc::new(cfg);
    let l = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = l.local_addr().unwrap().port();
    std::thread::spawn(move || {
        for s in l.incoming().flatten() {
            let cfg = cfg.clone();
            std::thread::spawn(move || {
                let _ = s.set_read_timeout(Some(Duration::from_secs(10)));
                let conn = rustls::ServerConnection::new(cfg).unwrap();
                let mut tls = rustls::StreamOwned::new(conn, s);
                let mut req = Vec::new();
                let mut buf = [0u8; 1024];
                while !req.windows(4).any(|w| w == b"\r\n\r\n") {
                    match tls.read(&mut buf) {
                        Ok(0) | Err(_) => return, // handshake refused by the client, or closed
                        Ok(n) => req.extend_from_slice(&buf[..n]),
                    }
                }
                let head = format!(
                    "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
                    body.len()
                );
                let _ = tls.write_all(head.as_bytes());
                let _ = tls.write_all(body);
                let _ = tls.flush();
                tls.conn.send_close_notify();
                let _ = tls.flush();
            });
        }
    });
    port
}

fn base(port: u16) -> url::Url {
    url::Url::parse(&format!("https://127.0.0.1:{port}/")).unwrap()
}

#[tokio::test]
async fn feed_client_with_the_pin_reaches_the_pinned_server() {
    let port = tls_server(&["leaf", "root"], b"ok");
    let c = FeedClient::with_ca_pin(base(port), None, Some(&hex_pin("root"))).unwrap();
    assert_eq!(c.get("channels/stable.json").await.unwrap(), b"ok");
}

#[tokio::test]
async fn feed_client_without_a_pin_uses_the_normal_roots_and_refuses_the_private_ca() {
    let port = tls_server(&["leaf", "root"], b"ok");
    let c = FeedClient::new(base(port), None).unwrap();
    let e = c.get("channels/stable.json").await.unwrap_err();
    assert_eq!(e.code(), "feed_unreachable", "{e}");
}

#[tokio::test]
async fn feed_client_with_a_wrong_pin_refuses() {
    let port = tls_server(&["leaf", "root"], b"ok");
    let c = FeedClient::with_ca_pin(base(port), None, Some(&hex_pin("other-root"))).unwrap();
    let e = c.get("channels/stable.json").await.unwrap_err();
    assert_eq!(e.code(), "feed_unreachable", "{e}");
    assert!(
        e.to_string().contains("feedCaPin"),
        "the reason reaches the error: {e}"
    );
    // and a root pin against the default Caddy-style chain (root not sent)
    let port = tls_server(&["leaf-inter", "inter"], b"ok");
    let c = FeedClient::with_ca_pin(base(port), None, Some(&hex_pin("root"))).unwrap();
    assert!(c.get("x").await.is_err());
}

#[tokio::test]
async fn downloader_uses_the_pin() {
    const BODY: &[u8] = b"pinned object bytes";
    let port = tls_server(&["leaf", "root"], BODY);
    let req = vec![ObjectReq {
        sha256: hex::encode(Sha256::digest(BODY)),
        size: BODY.len() as u64,
    }];
    let dir = tempfile::tempdir().unwrap();
    let opts = || {
        let mut o = DownloadOptions::new(base(port));
        o.attempts = 1;
        o.backoff_base = Duration::from_millis(5);
        o
    };
    let e = download_objects(dir.path(), &req, opts())
        .await
        .unwrap_err();
    assert_eq!(
        e.code(),
        "download_failed",
        "no pin: system roots refuse ({e})"
    );
    let mut o = opts(); // fresh cancel flag: a failed run stops its siblings through it
    o.ca_pin = Some(hex_pin("root"));
    let r = download_objects(dir.path(), &req, o).await.unwrap();
    assert_eq!((r.objects, r.bytes_received), (1, BODY.len() as u64));
}

/// Live check against a Caddy `tls internal` site (P16-L3 evidence): `BB_PIN_LIVE_URL` (feed root),
/// `BB_PIN_LIVE_PIN` (expected to work), optional `BB_PIN_LIVE_BAD_PIN` (expected to be refused),
/// `BB_PIN_LIVE_OBJECT` (sha256 of a file under `<root>/objects/`, downloaded through the pin).
#[tokio::test]
#[ignore = "needs a scratch Caddy, see docs/evidence/P16-L3-feed-ca-pin.txt"]
async fn live_caddy() {
    let url = url::Url::parse(&std::env::var("BB_PIN_LIVE_URL").unwrap()).unwrap();
    let pin = std::env::var("BB_PIN_LIVE_PIN").ok();
    let c = FeedClient::new(url.clone(), None).unwrap();
    let e = c.get("hello.txt").await.unwrap_err();
    println!("no pin -> {} ({e})", e.code());
    if let Some(p) = &pin {
        let c = FeedClient::with_ca_pin(url.clone(), None, Some(p)).unwrap();
        let body = c.get("hello.txt").await.unwrap();
        println!("pin {p} -> 200, {} bytes", body.len());
    }
    if let Ok(bad) = std::env::var("BB_PIN_LIVE_BAD_PIN") {
        let c = FeedClient::with_ca_pin(url.clone(), None, Some(&bad)).unwrap();
        let e = c.get("hello.txt").await.unwrap_err();
        println!("pin {bad} -> refused: {} ({e})", e.code());
    }
    if let (Ok(sha), Some(p)) = (std::env::var("BB_PIN_LIVE_OBJECT"), &pin) {
        let dir = tempfile::tempdir().unwrap();
        let size = std::env::var("BB_PIN_LIVE_OBJECT_SIZE")
            .unwrap()
            .parse()
            .unwrap();
        let mut o = DownloadOptions::new(url.clone());
        o.ca_pin = Some(p.clone());
        let r = download_objects(dir.path(), &[ObjectReq { sha256: sha, size }], o)
            .await
            .unwrap();
        println!(
            "download through the pin: {} object, {} bytes, hash verified",
            r.objects, r.bytes_received
        );
    }
}
