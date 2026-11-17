//! Offline unit tests: URL rule, error mapping (pure and over a fake HTTP server), connection refused, secrets
//! never in Debug output, DPAPI session store round trip + tamper, device id.

use super::store::{SessionStore, StoreError, StoredSession, device_id, read_file, write_file};
use super::*;
use tokio::io::{AsyncReadExt, AsyncWriteExt};

const PW: &str = "Sup3r-Secret-PW";

#[test]
fn url_rule() {
    for ok in [
        "https://bb.tailnet.ts.net/",
        "https://example.org/api",
        "https://192.168.1.10:8443/api/",
        "http://127.0.0.1:8095",
        "http://localhost:8095/",
        "http://192.168.0.32:8095/",
        "http://10.1.2.3/",
        "http://172.16.0.1/",
        "http://100.101.102.103:8095/",
        "http://[::1]:8095/",
    ] {
        assert!(base_url_ok(ok), "{ok} should be allowed");
    }
    for bad in [
        "http://8.8.8.8/",
        "http://bb.lan/",
        "http://100.128.0.1/",
        "https://user:pw@bb/",
        "https://bb/?token=x",
        "https://bb/#x",
        "ftp://x/",
        "not a url",
        "",
    ] {
        assert!(!base_url_ok(bad), "{bad} should be refused");
    }
    assert!(ApiClient::new("http://8.8.8.8/").is_err());
    let c = ApiClient::new("https://example.org/api").unwrap();
    assert_eq!(c.base().as_str(), "https://example.org/api/");
    assert_eq!(
        c.url(&["v1", "armory", "characters", "Thrall Ä/x"], &[])
            .as_str(),
        "https://example.org/api/v1/armory/characters/Thrall%20%C3%84%2Fx"
    );
    assert_eq!(
        c.url(&["v1", "db", "search"], &[("q", "a&b".into())])
            .as_str(),
        "https://example.org/api/v1/db/search?q=a%26b"
    );
}

#[test]
fn error_mapping_pure() {
    let e = error_from_response(
        401,
        None,
        br#"{"error":{"code":"invalid_credentials","message":"Invalid credentials"}}"#,
    );
    assert_eq!(
        (e.code.as_str(), e.status, e.retry_after),
        ("invalid_credentials", Some(401), None)
    );
    assert!(e.is_unauthorized());
    let e = error_from_response(401, None, b"");
    assert_eq!(e.code, "unauthorized");
    assert!(e.is_unauthorized());
    let e = error_from_response(
        429,
        Some("37"),
        br#"{"error":{"code":"rate_limited","message":"Too many attempts","retryAfter":12}}"#,
    );
    assert_eq!(
        (e.code.as_str(), e.retry_after),
        ("rate_limited", Some(37)),
        "Retry-After header wins"
    );
    assert!(e.message.contains("37 s"));
    let e = error_from_response(
        429,
        None,
        br#"{"error":{"code":"rate_limited","message":"x","retryAfter":12}}"#,
    );
    assert_eq!(e.retry_after, Some(12));
    let e = error_from_response(429, Some("junk"), b"");
    assert_eq!(e.retry_after, Some(60));
    // unstuck cooldown: own code + the server's message, Retry-After kept
    let e = error_from_response(
        429,
        Some("1500"),
        br#"{"error":{"code":"cooldown","message":"Unstuck was used for this character recently; try again in 25 min","retryAfter":1500}}"#,
    );
    assert_eq!((e.code.as_str(), e.retry_after), ("cooldown", Some(1500)));
    assert!(e.message.contains("25 min"), "{}", e.message);
    // any other code on a 429 is still a rate limit
    let e = error_from_response(
        429,
        Some("5"),
        br#"{"error":{"code":"weird","message":"x"}}"#,
    );
    assert_eq!(e.code, "rate_limited");
    let e = error_from_response(400, None, br#"{"error":{"code":"invalid_input","message":"q must be at least 3 characters","field":"q"}}"#);
    assert_eq!(
        (e.code.as_str(), e.field.as_deref()),
        ("invalid_input", Some("q"))
    );
    let e = error_from_response(
        409,
        None,
        br#"{"error":{"code":"character_online","message":"Log the character out first"}}"#,
    );
    assert_eq!(e.code, "character_online");
    assert_eq!(error_from_response(404, None, b"<html>").code, "not_found");
    assert_eq!(
        error_from_response(502, None, b"Bad Gateway").code,
        "unavailable"
    );
    assert!(!error_from_response(403, None, b"").is_unauthorized());
    let j = serde_json::to_value(error_from_response(429, Some("5"), b"")).unwrap();
    assert_eq!(j["retryAfter"], 5);
    assert_eq!(j["status"], 429);
}

/// One-shot HTTP server: answers the first request with `response`, returns the raw request.
async fn fake(
    status: &str,
    headers: &str,
    body: &str,
) -> (String, tokio::task::JoinHandle<Vec<u8>>) {
    let response = format!(
        "HTTP/1.1 {status}\r\ncontent-type: application/json\r\n{headers}content-length: {}\r\nconnection: close\r\n\r\n{body}",
        body.len()
    );
    let l = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let base = format!("http://{}/", l.local_addr().unwrap());
    let h = tokio::spawn(async move {
        let (mut s, _) = l.accept().await.unwrap();
        let mut req = Vec::new();
        let mut buf = [0u8; 4096];
        loop {
            let n = s.read(&mut buf).await.unwrap();
            req.extend_from_slice(&buf[..n]);
            if let Some(end) = req.windows(4).position(|w| w == b"\r\n\r\n") {
                let head = String::from_utf8_lossy(&req[..end]).to_ascii_lowercase();
                let len = head
                    .lines()
                    .find_map(|l| l.strip_prefix("content-length:"))
                    .and_then(|v| v.trim().parse::<usize>().ok())
                    .unwrap_or(0);
                if req.len() >= end + 4 + len {
                    break;
                }
            }
            if n == 0 {
                break;
            }
        }
        s.write_all(response.as_bytes()).await.unwrap();
        let _ = s.shutdown().await;
        req
    });
    (base, h)
}

#[tokio::test]
async fn http_401_and_429_over_the_wire() {
    let (base, h) = fake(
        "401 Unauthorized",
        "",
        r#"{"error":{"code":"unauthorized","message":"Not logged in"}}"#,
    )
    .await;
    let c = ApiClient::new(&base)
        .unwrap()
        .with_bearer("bbs_test-session-token");
    let e = c.session().await.unwrap_err();
    assert_eq!((e.code.as_str(), e.status), ("unauthorized", Some(401)));
    let req = String::from_utf8(h.await.unwrap()).unwrap();
    assert!(req.starts_with("GET /v1/auth/session HTTP/1.1"));
    assert!(req.contains("authorization: Bearer bbs_test-session-token"));

    let (base, h) = fake(
        "429 Too Many Requests",
        "retry-after: 42\r\n",
        r#"{"error":{"code":"rate_limited","message":"Too many attempts","retryAfter":42}}"#,
    )
    .await;
    let c = ApiClient::new(&base).unwrap();
    let e = c
        .login("THORGRIM", Password::new(PW.into()), "dev-1", "Test PC")
        .await
        .unwrap_err();
    assert_eq!(
        (e.code.as_str(), e.retry_after, e.status),
        ("rate_limited", Some(42), Some(429))
    );
    let req = String::from_utf8(h.await.unwrap()).unwrap();
    assert!(req.starts_with("POST /v1/auth/login HTTP/1.1"));
    assert!(req.contains(r#""deviceId":"dev-1""#) && req.contains(r#""account":"THORGRIM""#));
    assert!(
        req.contains(PW),
        "the password is sent in the body (TLS in production) …"
    );
    assert!(
        !format!("{e:?} {e}").contains(PW),
        "… but never appears in an error"
    );
}

#[test]
fn second_factor_format() {
    assert!(matches!(
        SecondFactor::otp(" 123 456 ".into()),
        Some(SecondFactor::Otp(_))
    ));
    for bad in ["", "12345", "1234567", "12a456", "١٢٣٤٥٦"] {
        assert!(SecondFactor::otp(bad.into()).is_none(), "{bad}");
    }
    assert!(matches!(
        SecondFactor::recovery_code(" abcde-fgh23 ".into()),
        Some(SecondFactor::RecoveryCode(_))
    ));
    for bad in ["", "ABC-12", "ABCDE_FGH23", &"A".repeat(33)] {
        assert!(SecondFactor::recovery_code(bad.into()).is_none(), "{bad}");
    }
}

#[tokio::test]
async fn login_second_factor() {
    let (base, h) = fake(
        "401 Unauthorized",
        "",
        r#"{"error":{"code":"otp_required","message":"Two-factor code required"}}"#,
    )
    .await;
    let c = ApiClient::new(&base).unwrap();
    let e = c
        .login("TOTP", Password::new(PW.into()), "d", "n")
        .await
        .unwrap_err();
    assert_eq!(
        (e.code.as_str(), e.status, e.field.as_deref()),
        ("otp_required", Some(401), None)
    );
    let req = String::from_utf8(h.await.unwrap()).unwrap();
    assert!(!req.contains(r#""otp""#) && !req.contains("recoveryCode"));

    let (base, h) = fake(
        "401 Unauthorized",
        "",
        r#"{"error":{"code":"otp_required","message":"Invalid two-factor code","field":"otp"}}"#,
    )
    .await;
    let c = ApiClient::new(&base).unwrap();
    let e = c
        .login_2fa(
            "TOTP",
            Password::new(PW.into()),
            Some(SecondFactor::Otp(Password::new("123456".into()))),
            "d",
            "n",
        )
        .await
        .unwrap_err();
    assert_eq!(
        (e.code.as_str(), e.field.as_deref()),
        ("otp_required", Some("otp"))
    );
    let req = String::from_utf8(h.await.unwrap()).unwrap();
    assert!(req.contains(r#""otp":"123456""#) && !req.contains("recoveryCode"));

    let (base, h) = fake(
        "401 Unauthorized",
        "",
        r#"{"error":{"code":"otp_required","message":"Invalid two-factor code","field":"recoveryCode"}}"#,
    )
    .await;
    let c = ApiClient::new(&base).unwrap();
    let f = SecondFactor::RecoveryCode(Password::new("ABCDE-FGH23".into()));
    assert!(!format!("{f:?}").contains("ABCDE"));
    let e = c
        .login_2fa("TOTP", Password::new(PW.into()), Some(f), "d", "n")
        .await
        .unwrap_err();
    assert_eq!(e.field.as_deref(), Some("recoveryCode"));
    assert!(!format!("{e:?} {e}").contains("ABCDE"));
    let req = String::from_utf8(h.await.unwrap()).unwrap();
    assert!(req.contains(r#""recoveryCode":"ABCDE-FGH23""#) && !req.contains(r#""otp""#));
}

#[tokio::test]
async fn success_decodes_typed_login() {
    let body = r#"{"session":{"token":"bbs_SESSION","expiresAt":"2026-12-11T00:00:00Z"},"feedToken":{"token":"bbf_FEED","expiresAt":"2026-12-11T00:00:00Z","channels":["stable","test"]},"account":{"id":7,"name":"THORGRIM"}}"#;
    let (base, h) = fake("200 OK", "", body).await;
    let c = ApiClient::new(&base).unwrap();
    let r = c
        .login("thorgrim", Password::new(PW.into()), "dev-1", "PC")
        .await
        .unwrap();
    h.await.unwrap();
    assert_eq!(
        r.account,
        Account {
            id: 7,
            name: "THORGRIM".into()
        }
    );
    assert_eq!(r.feed_token.channels, vec!["stable", "test"]);
    let dbg = format!("{r:?}");
    assert!(
        !dbg.contains("bbs_SESSION") && !dbg.contains("bbf_FEED"),
        "tokens redacted: {dbg}"
    );
    let c2 = c.clone().with_bearer(r.session.token.clone());
    assert!(!format!("{c2:?}").contains("bbs_SESSION"));
}

#[tokio::test]
async fn connection_refused_is_api_unreachable() {
    let l = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    let port = l.local_addr().unwrap().port();
    drop(l);
    let c = ApiClient::new(&format!("http://127.0.0.1:{port}/")).unwrap();
    let e = c.health().await.unwrap_err();
    assert_eq!(e.code, "api_unreachable");
    assert!(e.is_unreachable() && e.status.is_none());
    let e = c
        .login("A", Password::new(PW.into()), "d", "n")
        .await
        .unwrap_err();
    assert_eq!(e.code, "api_unreachable");
}

#[tokio::test]
async fn bearer_required_locally() {
    let c = ApiClient::new("http://127.0.0.1:9/").unwrap();
    let e = c.characters().await.unwrap_err();
    assert!(e.is_unauthorized(), "no request is sent without a session");
}

#[test]
fn password_never_in_debug() {
    let p = Password::new(PW.into());
    assert_eq!(format!("{p:?}"), "Password(<redacted>)");
    let s = sample();
    let dbg = format!("{s:?}");
    assert!(!dbg.contains("bbs_") && !dbg.contains("bbf_"), "{dbg}");
    let st = SessionStore::new("x");
    assert!(!format!("{st:?}").contains(PW));
    let body = secret_body(
        &LoginBody {
            account: "A",
            password: p.expose(),
            device_id: "d",
            device_name: "n",
            otp: None,
            recovery_code: None,
        },
        64,
    );
    assert!(String::from_utf8(body).unwrap().contains(PW));
}

fn sample() -> StoredSession {
    StoredSession {
        schema: store::SCHEMA,
        session_token: "bbs_abcdefghijklmnopqrstuvwxyz0123456789".into(),
        expires_at: "2026-12-11T00:00:00Z".into(),
        account: Account {
            id: 42,
            name: "THORGRIM".into(),
        },
        feed_token: Some(FeedToken {
            token: "bbf_feedtokenfeedtokenfeedtoken".into(),
            expires_at: "2026-12-11T00:00:00Z".into(),
            channels: vec!["stable".into()],
        }),
        device_id: "0123456789abcdef0123456789abcdef".into(),
        device_name: "PC".into(),
        last_used: 1,
    }
}

#[test]
fn store_round_trip_and_tamper() {
    let d = tempfile::tempdir().unwrap();
    // non-Windows: the userseal key file goes to a temp folder, never the real config folder
    bb_sign::userseal::set_key_dir(&std::env::temp_dir().join("bb-userseal-test"));
    let p = d.path().join("session.bin");
    let mut st = SessionStore::new(&p);
    assert_eq!(st.load().unwrap(), None);
    assert!(
        st.save(&sample(), true).unwrap(),
        "persisted (DPAPI / userseal)"
    );
    assert!(st.warning().is_none());
    assert_eq!(read_file(&p).unwrap(), Some(sample()));
    assert_eq!(SessionStore::new(&p).load().unwrap(), Some(sample()));
    let raw = std::fs::read(&p).unwrap();
    assert!(
        !raw.windows(8).any(|w| w == b"bbs_abcd"),
        "no plaintext token on disk"
    );
    assert!(
        !raw.windows(8).any(|w| w == b"THORGRIM"),
        "no plaintext account on disk"
    );
    // tamper: flip a byte in the middle of the DPAPI blob
    let mut t = raw.clone();
    let mid = t.len() / 2;
    t[mid] ^= 0x55;
    std::fs::write(&p, &t).unwrap();
    assert!(matches!(read_file(&p), Err(StoreError::Unprotect(_))));
    // a blob made with another entropy (another app) is refused too
    let other = bb_sign::userseal::seal(br#"{"schema":1}"#, b"bronzebeard-feed-token-v1").unwrap();
    std::fs::write(&p, other).unwrap();
    assert!(matches!(read_file(&p), Err(StoreError::Unprotect(_))));
    // valid DPAPI, wrong content
    let junk = bb_sign::userseal::seal(b"not json", store::SESSION_ENTROPY).unwrap();
    std::fs::write(&p, junk).unwrap();
    assert_eq!(read_file(&p), Err(StoreError::Corrupt));
    write_file(&p, &sample()).unwrap();
    st.clear();
    assert!(!p.exists());
    assert_eq!(st.load().unwrap(), None);
}

#[test]
fn memory_only_session() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("session.bin");
    std::fs::write(&p, b"old").unwrap();
    let mut st = SessionStore::new(&p);
    assert!(!st.save(&sample(), false).unwrap());
    assert!(!p.exists(), "remember = off removes the old file");
    assert_eq!(st.load().unwrap(), Some(sample()));
    st.clear();
    assert_eq!(st.load().unwrap(), None);
}

#[test]
fn device_id_is_stable() {
    let d = tempfile::tempdir().unwrap();
    let a = device_id(d.path());
    assert_eq!(a.len(), 32);
    assert_eq!(device_id(d.path()), a);
    std::fs::write(d.path().join("device-id"), "garbage").unwrap();
    let b = device_id(d.path());
    assert_ne!(b, a);
    assert_eq!(device_id(d.path()), b);
}

#[test]
fn expiry_helpers() {
    assert_eq!(unix_of("1970-01-01T00:00:10Z"), Some(10));
    assert!(expires_within("2000-01-01T00:00:00Z", 0));
    assert!(expires_within("garbage", 0));
    assert!(!expires_within("2999-01-01T00:00:00Z", 3 * 86400));
    assert_eq!(
        ContentKind::parse("patch-notes").map(ContentKind::as_str),
        Some("patch-notes")
    );
    assert!(ContentKind::parse("../x").is_none());
}

#[tokio::test]
async fn launch_ticket_is_requested_with_bearer_and_redacted() {
    let body = r#"{"account":"DRAGIC","ticket":"ABCDEFGHIJKLMNOPQRSTUVWX23","realmId":1,"realmName":"Bronzebeard - Warcraft Reborn","expiresAt":"2026-11-13T10:00:00Z","ttlSecs":60}"#;
    let (base, h) = fake("200 OK", "", body).await;
    let c = ApiClient::new(&base).unwrap().with_bearer("bbs_SESSION");
    let t = c.launch_ticket(Some(1)).await.unwrap();
    let req = String::from_utf8(h.await.unwrap()).unwrap();
    assert!(req.starts_with("POST /v1/launch/ticket "), "{req}");
    assert!(
        req.contains("authorization: Bearer bbs_SESSION")
            || req.contains("Authorization: Bearer bbs_SESSION")
    );
    assert!(req.ends_with(r#"{"realmId":1}"#), "{req}");
    assert_eq!(t.account, "DRAGIC");
    assert_eq!(t.realm_id, 1);
    assert_eq!(t.secret(), "ABCDEFGHIJKLMNOPQRSTUVWX23");
    let dbg = format!("{t:?}");
    assert!(
        !dbg.contains("ABCDEFGH") && dbg.contains("<redacted>"),
        "{dbg}"
    );
}

#[tokio::test]
async fn launch_ticket_errors_and_invalid_tickets() {
    let (base, h) = fake(
        "503 Service Unavailable",
        "",
        r#"{"error":{"code":"unavailable","message":"Automatic login is not available"}}"#,
    )
    .await;
    let c = ApiClient::new(&base).unwrap().with_bearer("bbs_x");
    let e = c.launch_ticket(None).await.unwrap_err();
    h.await.unwrap();
    assert_eq!(e.code, "unavailable");
    // lower case / wrong length is refused (the client upper-cases passwords; a ticket must survive that)
    let (base, h) = fake(
        "200 OK",
        "",
        r#"{"account":"A","ticket":"abcdefghijklmnopqrstuvwx23","realmId":1}"#,
    )
    .await;
    let c = ApiClient::new(&base).unwrap().with_bearer("bbs_x");
    let e = c.launch_ticket(None).await.unwrap_err();
    h.await.unwrap();
    assert_eq!(e.code, "bad_response");
    assert!(!e.message.contains("abcdef"));
    // no session: refused locally, nothing sent
    let e = ApiClient::new("http://127.0.0.1:9/")
        .unwrap()
        .launch_ticket(None)
        .await
        .unwrap_err();
    assert!(e.is_unauthorized() || e.code == "unauthorized");
}
