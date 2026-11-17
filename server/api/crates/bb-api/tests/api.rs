//! Integration tests against the real MySQL in WSL, schema `bb_api_test` only (never bb_auth/bb_characters/bb_world).
//! Run through `server/scripts/85-api.sh test` (sets BB_API_TEST_DB_PASS, BB_SRP6_KAT, …); `--test-threads=1`
//! because all tests share the schema and re-seed it.

mod common;

use axum::http::{Method, StatusCode};
use common::{core_kat, log_text, setup, setup_with, ORIGIN, PW, T};
use serde_json::json;
use sqlx::Row;

async fn register(t: &T, account: &str, email: &str, password: &str) -> common::Res {
    let captcha = t.captcha().await;
    t.req(
        Method::POST,
        "/v1/account/register",
        &[("origin", ORIGIN)],
        Some(json!({"account": account, "email": email, "password": password, "rulesVersion": "1", "captcha": captcha})),
    )
    .await
}

async fn salt_verifier(t: &T, name: &str) -> (Vec<u8>, Vec<u8>) {
    let r = sqlx::query(&t.st.db.sql("SELECT salt, verifier FROM {auth}.account WHERE username = ?"))
        .bind(name)
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap();
    (r.get::<Vec<u8>, _>("salt"), r.get::<Vec<u8>, _>("verifier"))
}

#[tokio::test]
async fn health_headers_and_json_errors() {
    let Some(t) = setup().await else { return };
    let r = t.get("/v1/health").await;
    assert_eq!(r.status, StatusCode::OK);
    assert_eq!(r.body["ok"], true);
    assert_eq!(r.headers["cache-control"], "no-store");
    assert_eq!(r.headers["content-security-policy"], "default-src 'none'; frame-ancestors 'none'");
    assert_eq!(r.headers["x-content-type-options"], "nosniff");
    assert_eq!(r.headers["x-frame-options"], "DENY");
    // the website reaches us through Caddy with /api stripped, but an unstripped prefix also works
    assert_eq!(t.get("/api/v1/health").await.status, StatusCode::OK);
    let nf = t.get("/v1/nope").await;
    assert_eq!((nf.status, nf.code()), (StatusCode::NOT_FOUND, "not_found"));
    let m = t.req(Method::DELETE, "/v1/health", &[], None).await;
    assert_eq!(m.status, StatusCode::METHOD_NOT_ALLOWED);
    assert_eq!(m.code(), "invalid_input");
    // request size limit (16 KiB)
    let big = t.req_raw(Method::POST, "/v1/auth/login", &[], Some((vec![b' '; 20_000], "application/json"))).await;
    assert!(big.status == StatusCode::PAYLOAD_TOO_LARGE || big.status == StatusCode::BAD_REQUEST, "{}", big.status);
    assert!(big.body["error"]["code"].is_string());
}

#[tokio::test]
async fn register_verify_login_and_core_srp6_byte_equality() {
    let Some(t) = setup().await else { return };
    let pw = "Quartz-Anvil-73";
    let r = register(&t, "bbtestreg1", "Reg1@Example.test", pw).await;
    assert_eq!((r.status, r.body.clone()), (StatusCode::ACCEPTED, json!({"status": "pending"})));
    // nothing in the auth table before the email is verified
    assert!(sqlx::query(&t.st.db.sql("SELECT 1 FROM {auth}.account WHERE username = 'BBTESTREG1'"))
        .fetch_optional(&t.st.db.pool)
        .await
        .unwrap()
        .is_none());
    let mail = t.outbox("reg1@example.test");
    assert_eq!(mail.len(), 1);
    assert_eq!(mail[0].subject, "Confirm your Atherion account");
    let link = mail[0].link.clone().unwrap();
    assert!(link.starts_with("/account/verify/#t="));
    let v = t.post("/v1/account/verify-email", json!({"token": T::token_from_link(&link)})).await;
    assert_eq!(v.status, StatusCode::CREATED, "{:?}", v.body);
    assert_eq!(v.body["account"]["name"], "BBTESTREG1");
    // single use
    assert_eq!(
        t.post("/v1/account/verify-email", json!({"token": T::token_from_link(&link)})).await.code(),
        "token_invalid"
    );

    // The row mirrors AccountMgr::CreateAccount: upper-case name + email, expansion, realmcharacters init row.
    let row = sqlx::query(&t.st.db.sql("SELECT id, expansion, email, reg_mail FROM {auth}.account WHERE username = 'BBTESTREG1'"))
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap();
    assert_eq!(row.get::<u8, _>("expansion"), 2);
    assert_eq!(row.get::<String, _>("email"), "REG1@EXAMPLE.TEST");
    assert_eq!(row.get::<String, _>("reg_mail"), "REG1@EXAMPLE.TEST");
    let id: u32 = row.get("id");
    let rc = sqlx::query(&t.st.db.sql("SELECT COUNT(*) AS n FROM {auth}.realmcharacters WHERE acctid = ?"))
        .bind(id)
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap();
    assert_eq!(rc.get::<i64, _>("n"), 1);

    // SRP6 byte equality: the verifier bb-api stored = the core's verifier for the same salt.
    let (salt, verifier) = salt_verifier(&t, "BBTESTREG1").await;
    let salt_arr: [u8; 32] = salt.clone().try_into().unwrap();
    assert_eq!(bb_srp6::calculate_verifier("BBTESTREG1", &pw.to_uppercase(), &salt_arr).to_vec(), verifier);
    match core_kat(&["check", "bbtestreg1", pw, &hex::encode_upper(&salt), &hex::encode_upper(&verifier)]) {
        Some(out) => {
            assert_eq!(out, "OK", "core SRP6::CheckLogin accepts the API-made verifier");
            assert_eq!(
                core_kat(&["check", "bbtestreg1", "wrong-password", &hex::encode_upper(&salt), &hex::encode_upper(&verifier)]).unwrap(),
                "FAIL"
            );
            eprintln!("PROOF core SRP6::CheckLogin(BBTESTREG1, <pw>, salt, verifier) = OK; wrong password = FAIL");
        }
        None => eprintln!("SKIP core harness (BB_SRP6_KAT not set)"),
    }

    // case-insensitive like the game; wrong password refused
    let (cookie, csrf) = t.web_login("BbTestReg1", &pw.to_lowercase()).await;
    let s = t.web(Method::GET, "/v1/auth/session", &cookie, &csrf, None).await;
    assert_eq!(s.body["account"]["name"], "BBTESTREG1");
    assert_eq!(s.body["csrfToken"], csrf);
    let bad = t
        .req(
            Method::POST,
            "/v1/auth/web/login",
            &[("origin", ORIGIN)],
            Some(json!({"account": "BBTESTREG1", "password": "Quartz-Anvil-74"})),
        )
        .await;
    assert_eq!((bad.status, bad.code()), (StatusCode::UNAUTHORIZED, "invalid_credentials"));
    let acc = t.web(Method::GET, "/v1/account", &cookie, &csrf, None).await;
    assert_eq!(acc.body["email"], "r***@e***.test");
    assert_eq!(acc.body["emailVerified"], true);

    // the password never reaches a log line
    let logs = log_text();
    assert!(
        !logs.contains(pw) && !logs.contains(&pw.to_uppercase()) && !logs.contains(&pw.to_lowercase()),
        "password leaked into logs"
    );
}

#[tokio::test]
async fn rust_client_passes_the_cores_challenge_response() {
    // Full logon handshake offline: the core's SRP6 object (server side, in the harness) verifies the proof our
    // minimal client computes from an API-made verifier.
    let Some(t) = setup().await else { return };
    if std::env::var("BB_SRP6_KAT").is_err() {
        eprintln!("SKIP core harness");
        return;
    }
    let r = register(&t, "bbtestkat2", "kat2@example.test", "Forge-Anvil-11").await;
    assert_eq!(r.status, StatusCode::ACCEPTED);
    let link = t.outbox("kat2@example.test")[0].link.clone().unwrap();
    assert_eq!(
        t.post("/v1/account/verify-email", json!({"token": T::token_from_link(&link)})).await.status,
        StatusCode::CREATED
    );
    let (salt, verifier) = salt_verifier(&t, "BBTESTKAT2").await;
    use std::io::{BufRead, BufReader, Write};
    let mut child = std::process::Command::new(std::env::var("BB_SRP6_KAT").unwrap())
        .args(["server", "BBTESTKAT2", &hex::encode_upper(&salt), &hex::encode_upper(&verifier)])
        .stdin(std::process::Stdio::piped())
        .stdout(std::process::Stdio::piped())
        .spawn()
        .unwrap();
    let mut out = BufReader::new(child.stdout.take().unwrap());
    let mut line = String::new();
    out.read_line(&mut line).unwrap();
    let b_hex = line.trim().strip_prefix("B ").unwrap().to_string();
    let mut big_b = [0u8; 32];
    hex::decode_to_slice(&b_hex, &mut big_b).unwrap();
    let s: [u8; 32] = salt.try_into().unwrap();
    let p = bb_srp6::client_proof("BBTESTKAT2", "FORGE-ANVIL-11", &big_b, &bb_srp6::G, &bb_srp6::n_bytes(), &s);
    writeln!(child.stdin.take().unwrap(), "{} {}", hex::encode_upper(p.a), hex::encode_upper(p.m1)).unwrap();
    line.clear();
    out.read_line(&mut line).unwrap();
    let parts: Vec<&str> = line.split_whitespace().collect();
    assert_eq!(parts[0], "OK", "core VerifyChallengeResponse rejected our proof");
    assert_eq!(parts[1], hex::encode_upper(p.k), "session key K identical");
    assert_eq!(parts[2], hex::encode_upper(p.expected_m2), "M2 identical");
    child.wait().unwrap();
    eprintln!("PROOF core SRP6::VerifyChallengeResponse accepted the Rust client proof; K and M2 byte-identical");
}

#[tokio::test]
async fn register_validation_name_taken_email_reuse_and_captcha_replay() {
    let Some(t) = setup().await else { return };
    let c = t.captcha().await;
    let bad = t
        .post(
            "/v1/account/register",
            json!({"account": "a b", "email": "nope", "password": "short", "rulesVersion": "0", "captcha": c}),
        )
        .await;
    assert_eq!(bad.status, StatusCode::BAD_REQUEST);
    let fields: Vec<&str> = bad.body["error"]["fields"].as_array().unwrap().iter().map(|f| f["field"].as_str().unwrap()).collect();
    assert_eq!(fields, ["account", "email", "password", "rulesVersion"]);
    for (pw, why) in [
        ("password1", "breached"),
        ("bbtestnew", "equals name"),
        ("pässwörd-123", "non-ascii"),
        ("12345678901234567", "17 chars"),
    ] {
        let r = t
            .post(
                "/v1/account/register",
                json!({"account": "bbtestnew", "email": "n@example.test", "password": pw, "rulesVersion": "1", "captcha": t.captcha().await}),
            )
            .await;
        assert_eq!(r.body["error"]["field"], "password", "{why}");
    }
    // captcha: missing, forged, replayed
    let nc = t
        .post(
            "/v1/account/register",
            json!({"account": "bbtestnew", "email": "n@example.test", "password": "Forge-Lit-99", "rulesVersion": "1"}),
        )
        .await;
    assert_eq!(nc.code(), "captcha_failed");
    let c = t.captcha().await;
    let ok = t
        .post(
            "/v1/account/register",
            json!({"account": "bbtestnew", "email": "n@example.test", "password": "Forge-Lit-99", "rulesVersion": "1", "captcha": c}),
        )
        .await;
    assert_eq!(ok.status, StatusCode::ACCEPTED);
    let replay = t
        .post(
            "/v1/account/register",
            json!({"account": "bbtestnew2", "email": "n2@example.test", "password": "Forge-Lit-99", "rulesVersion": "1", "captcha": c}),
        )
        .await;
    assert_eq!(replay.code(), "captcha_failed");
    // name taken: existing account and pending registration
    assert_eq!(register(&t, "bbplayer", "x@example.test", "Forge-Lit-99").await.code(), "name_taken");
    assert_eq!(register(&t, "BBTESTNEW", "y@example.test", "Forge-Lit-99").await.code(), "name_taken");
    // email reuse: same 202 body as a fresh registration, and an "already exists" mail instead of a link
    t.reset_limits();
    let reuse = register(&t, "bbtestfresh", "Player@Example.test", "Forge-Lit-99").await;
    assert_eq!((reuse.status, reuse.raw.clone()), (StatusCode::ACCEPTED, ok.raw.clone()));
    assert_eq!(t.outbox("player@example.test")[0].subject, "An account already exists");
    // registration rate limit: 3/hour per IP
    t.reset_limits();
    for i in 0..3 {
        assert_eq!(
            register(&t, &format!("bbtestrl{i}"), &format!("rl{i}@example.test"), "Forge-Lit-99").await.status,
            StatusCode::ACCEPTED
        );
    }
    let lim = register(&t, "bbtestrl9", "rl9@example.test", "Forge-Lit-99").await;
    assert_eq!(lim.status, StatusCode::TOO_MANY_REQUESTS);
    assert!(lim.headers.contains_key("retry-after"));
}

#[tokio::test]
async fn enumeration_safe_answers_are_byte_identical() {
    let Some(t) = setup().await else { return };
    let a = t
        .post("/v1/account/password/forgot", json!({"email": "player@example.test", "captcha": t.captcha().await}))
        .await;
    let b = t
        .post("/v1/account/password/forgot", json!({"email": "nobody@example.test", "captcha": t.captcha().await}))
        .await;
    let c = t.post("/v1/account/password/forgot", json!({"email": "player@example.test", "captcha": "x"})).await;
    assert_eq!(a.status, StatusCode::ACCEPTED);
    assert_eq!((a.status, &a.raw), (b.status, &b.raw));
    assert_eq!((a.status, &a.raw), (c.status, &c.raw));
    assert_eq!(t.outbox("player@example.test").len(), 1, "mail only for the known address with a valid captcha");
    assert!(t.outbox("nobody@example.test").is_empty());
    let r1 = t
        .post("/v1/account/verify-email/resend", json!({"email": "player@example.test", "captcha": t.captcha().await}))
        .await;
    let r2 = t
        .post("/v1/account/verify-email/resend", json!({"email": "nobody@example.test", "captcha": t.captcha().await}))
        .await;
    assert_eq!((r1.status, &r1.raw), (r2.status, &r2.raw));
}

#[tokio::test]
async fn reset_and_change_password_revoke_sessions_and_feed_tokens() {
    let Some(t) = setup().await else { return };
    let (c1, x1) = t.web_login("BBPLAYER", PW).await;
    let (c2, x2) = t.web_login("BBPLAYER", PW).await;
    let l = t.launcher_login("BBPLAYER", PW, "dev-a").await;
    let feed = l.body["feedToken"]["token"].as_str().unwrap().to_string();
    let sess = t.web(Method::GET, "/v1/account/sessions", &c1, &x1, None).await;
    assert_eq!(sess.body.as_array().unwrap().len(), 4, "2 web + fixture device + dev-a");

    // change: wrong current password → field error; then success revokes the others, rotates our cookie
    let w = t
        .web(
            Method::POST,
            "/v1/account/password/change",
            &c1,
            &x1,
            Some(json!({"currentPassword": "nope", "newPassword": "Anvil-Song-77"})),
        )
        .await;
    assert_eq!((w.status, w.body["error"]["field"].as_str()), (StatusCode::UNAUTHORIZED, Some("currentPassword")));
    let ch = t
        .web(
            Method::POST,
            "/v1/account/password/change",
            &c1,
            &x1,
            Some(json!({"currentPassword": PW, "newPassword": "Anvil-Song-77"})),
        )
        .await;
    assert_eq!(ch.status, StatusCode::NO_CONTENT, "{:?}", ch.body);
    let rotated = ch.cookie().expect("rotated cookie").split(';').next().unwrap().to_string();
    assert_ne!(rotated, c1);
    assert_eq!(
        t.web(Method::GET, "/v1/auth/session", &c1, &x1, None).await.status,
        StatusCode::UNAUTHORIZED,
        "old cookie token dead"
    );
    assert_eq!(
        t.web(Method::GET, "/v1/auth/session", &rotated, &x1, None).await.status,
        StatusCode::OK,
        "rotated cookie, same CSRF token"
    );
    assert_eq!(
        t.web(Method::GET, "/v1/auth/session", &c2, &x2, None).await.status,
        StatusCode::UNAUTHORIZED,
        "other web session revoked"
    );
    let fa = t
        .req(
            Method::GET,
            "/v1/feed/authorize",
            &[("authorization", &format!("Bearer {feed}")), ("x-forwarded-uri", "/objects/ab")],
            None,
        )
        .await;
    assert_eq!(fa.status, StatusCode::UNAUTHORIZED, "feed token revoked");
    assert_eq!(t.outbox("player@example.test").last().unwrap().subject, "Your password was changed");
    let sv = salt_verifier(&t, "BBPLAYER").await;
    assert!(bb_srp6::verify_password(
        "BBPLAYER",
        "anvil-song-77",
        &sv.0.clone().try_into().unwrap(),
        &sv.1.clone().try_into().unwrap()
    ));

    // forgot → reset (single use) → login with the new one
    t.post("/v1/account/password/forgot", json!({"email": "player@example.test", "captcha": t.captcha().await}))
        .await;
    let link = t
        .outbox("player@example.test")
        .iter()
        .rev()
        .find(|m| m.subject.starts_with("Reset"))
        .unwrap()
        .link
        .clone()
        .unwrap();
    let tok = T::token_from_link(&link);
    let weak = t.post("/v1/account/password/reset", json!({"token": tok, "newPassword": "password"})).await;
    assert_eq!(weak.body["error"]["field"], "newPassword");
    assert_eq!(
        t.post("/v1/account/password/reset", json!({"token": tok, "newPassword": "Hearth-Glow-55"})).await.status,
        StatusCode::NO_CONTENT
    );
    assert_eq!(
        t.post("/v1/account/password/reset", json!({"token": tok, "newPassword": "Hearth-Glow-56"})).await.code(),
        "token_invalid"
    );
    assert_eq!(
        t.web(Method::GET, "/v1/auth/session", &rotated, &x1, None).await.status,
        StatusCode::UNAUTHORIZED,
        "reset revokes every session"
    );
    t.web_login("bbplayer", "hearth-glow-55").await;
}

#[tokio::test]
async fn launcher_login_session_feed_tokens_and_logout() {
    let Some(t) = setup().await else { return };
    let r = t.launcher_login("bbplayer", PW, "pc-1").await;
    assert_eq!(r.status, StatusCode::OK, "{:?}", r.body);
    let token = r.body["session"]["token"].as_str().unwrap().to_string();
    let feed = r.body["feedToken"]["token"].as_str().unwrap().to_string();
    assert!(token.starts_with("bbs_") && feed.starts_with("bbf_"));
    assert_eq!(r.body["feedToken"]["channels"], json!(["stable"]));
    assert_eq!(r.body["account"], json!({"id": 2, "name": "BBPLAYER"}));
    // only hashes are stored
    let n = sqlx::query(&t.st.db.sql("SELECT COUNT(*) AS n FROM {web}.session WHERE token_hash = ?"))
        .bind(token.as_bytes())
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap();
    assert_eq!(n.get::<i64, _>("n"), 0);

    let s = t.bearer(Method::GET, "/v1/auth/session", &token, None).await;
    assert_eq!(s.body["account"]["name"], "BBPLAYER");
    assert!(s.body.get("csrfToken").is_none(), "bearer sessions get no CSRF token");
    // a bearer request ignores cookies; a bad bearer is 401 even with a valid cookie
    let (cookie, _) = t.web_login("BBPLAYER", PW).await;
    let mixed = t
        .req(Method::GET, "/v1/auth/session", &[("authorization", "Bearer bbs_bogus"), ("cookie", &cookie)], None)
        .await;
    assert_eq!(mixed.status, StatusCode::UNAUTHORIZED);

    // forward_auth: stable ok, test channel not granted to a player, garbage → 401
    let tr = &t;
    let fa = |uri: &'static str, tok: String| async move {
        tr.req(
            Method::GET,
            "/v1/feed/authorize",
            &[("authorization", &format!("Bearer {tok}")), ("x-forwarded-uri", uri)],
            None,
        )
        .await
        .status
    };
    assert_eq!(fa("/channels/stable.json", feed.clone()).await, StatusCode::NO_CONTENT);
    assert_eq!(fa("/objects/0123", feed.clone()).await, StatusCode::NO_CONTENT);
    assert_eq!(fa("/channels/test.json", feed.clone()).await, StatusCode::FORBIDDEN);
    assert_eq!(fa("/channels/stable.json", "bbf_nope".into()).await, StatusCode::UNAUTHORIZED);
    // staff get PTR
    let gm = t.launcher_login("BBADMIN", PW, "gm-pc").await;
    assert_eq!(gm.body["feedToken"]["channels"], json!(["stable", "test"]));
    let ch = t.bearer(Method::GET, "/v1/feed/channels", &token, None).await;
    assert_eq!(ch.body["channels"][1], json!({"id": "test", "name": "PTR", "allowed": false}));

    // rotation: new feed token, old one dead
    let rot = t.bearer(Method::POST, "/v1/feed/token", &token, None).await;
    let feed2 = rot.body["token"].as_str().unwrap().to_string();
    assert_eq!(fa("/channels/stable.json", feed.clone()).await, StatusCode::UNAUTHORIZED);
    assert_eq!(fa("/channels/stable.json", feed2.clone()).await, StatusCode::NO_CONTENT);
    // session refresh keeps the feed token
    let rf = t.bearer(Method::POST, "/v1/auth/refresh", &token, None).await;
    let token2 = rf.body["session"]["token"].as_str().unwrap().to_string();
    assert_eq!(t.bearer(Method::GET, "/v1/auth/session", &token, None).await.status, StatusCode::UNAUTHORIZED);
    assert_eq!(fa("/channels/stable.json", feed2.clone()).await, StatusCode::NO_CONTENT);
    // a second login on the same device replaces the first
    let again = t.launcher_login("bbplayer", PW, "pc-1").await;
    assert_eq!(t.bearer(Method::GET, "/v1/auth/session", &token2, None).await.status, StatusCode::UNAUTHORIZED);
    let token3 = again.body["session"]["token"].as_str().unwrap().to_string();
    // logout revokes session + its feed token
    assert_eq!(t.bearer(Method::POST, "/v1/auth/logout", &token3, None).await.status, StatusCode::NO_CONTENT);
    assert_eq!(t.bearer(Method::GET, "/v1/auth/session", &token3, None).await.status, StatusCode::UNAUTHORIZED);
    let f3 = again.body["feedToken"]["token"].as_str().unwrap().to_string();
    assert_eq!(fa("/channels/stable.json", f3).await, StatusCode::UNAUTHORIZED);
    // suspended accounts cannot create launcher sessions; wrong password is 401
    t.reset_limits();
    let sus = t.launcher_login("SUSPENDED", PW, "x").await;
    assert_eq!((sus.status, sus.code()), (StatusCode::FORBIDDEN, "locked"));
    assert_eq!(t.launcher_login("BBPLAYER", "Wrong-Pass-1", "x").await.status, StatusCode::UNAUTHORIZED);
}

#[tokio::test]
async fn login_rate_limit_and_captcha_after_three_failures() {
    let Some(t) = setup().await else { return };
    // T-RATE: 6 fast wrong logins → 429 with Retry-After (launcher endpoint: no captcha step)
    let mut last = None;
    for _ in 0..6 {
        last = Some(t.post("/v1/auth/login", json!({"account": "OLDRULES", "password": "wrong-pass"})).await);
    }
    let last = last.unwrap();
    assert_eq!(last.status, StatusCode::TOO_MANY_REQUESTS);
    assert_eq!(last.headers["retry-after"], "60");
    assert_eq!(last.body["error"]["retryAfter"], 60);
    // web: from the 3rd failure a captcha is required, then a solved captcha lets the attempt through
    t.reset_limits();
    for _ in 0..3 {
        assert_eq!(
            t.post("/v1/auth/web/login", json!({"account": "BBPLAYER", "password": "wrong"})).await.code(),
            "invalid_credentials"
        );
    }
    let need = t.post("/v1/auth/web/login", json!({"account": "BBPLAYER", "password": PW})).await;
    assert_eq!((need.status, need.code()), (StatusCode::UNAUTHORIZED, "captcha_required"));
    let ok = t
        .post("/v1/auth/web/login", json!({"account": "BBPLAYER", "password": PW, "captcha": t.captcha().await}))
        .await;
    assert_eq!(ok.status, StatusCode::OK);
    // a foreign Origin is refused before anything else
    let fo = t
        .req(
            Method::POST,
            "/v1/auth/web/login",
            &[("origin", "https://evil.example")],
            Some(json!({"account": "BBPLAYER", "password": PW})),
        )
        .await;
    assert_eq!(fo.status, StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn csrf_and_cookie_flags() {
    let Some(t) = setup().await else { return };
    let r = t
        .req(
            Method::POST,
            "/v1/auth/web/login",
            &[("origin", ORIGIN)],
            Some(json!({"account": "BBPLAYER", "password": PW})),
        )
        .await;
    let set = r.cookie().unwrap();
    assert!(set.starts_with("__Host-bb_session=bbw_"), "{set}");
    for flag in ["HttpOnly", "Secure", "SameSite=Lax", "Path=/"] {
        assert!(set.contains(flag), "{flag} missing in {set}");
    }
    assert!(!set.contains("Domain="));
    let cookie = set.split(';').next().unwrap().to_string();
    let csrf = r.body["csrfToken"].as_str().unwrap().to_string();
    let call = |h: Vec<(&'static str, String)>, ct: &'static str| {
        let t = &t;
        async move {
            let hv: Vec<(&str, &str)> = h.iter().map(|(k, v)| (*k, v.as_str())).collect();
            t.req_raw(Method::POST, "/v1/account/sessions/revoke-others", &hv, Some((b"{}".to_vec(), ct))).await.status
        }
    };
    let c = || ("cookie", cookie.clone());
    let o = || ("origin", ORIGIN.to_string());
    let x = || ("x-csrf-token", csrf.clone());
    assert_eq!(call(vec![c(), o()], "application/json").await, StatusCode::FORBIDDEN, "no token");
    assert_eq!(
        call(vec![c(), o(), ("x-csrf-token", "nope".into())], "application/json").await,
        StatusCode::FORBIDDEN,
        "wrong token"
    );
    assert_eq!(
        call(vec![c(), ("origin", "https://evil.example".into()), x()], "application/json").await,
        StatusCode::FORBIDDEN,
        "foreign origin"
    );
    assert_eq!(call(vec![c(), x()], "application/json").await, StatusCode::FORBIDDEN, "no origin");
    assert_eq!(call(vec![c(), o(), x()], "application/x-www-form-urlencoded").await, StatusCode::FORBIDDEN, "form post");
    assert_eq!(
        call(vec![c(), ("referer", format!("{ORIGIN}/account/")), x()], "application/json").await,
        StatusCode::NO_CONTENT,
        "referer origin ok"
    );
    assert_eq!(call(vec![c(), o(), x()], "application/json").await, StatusCode::NO_CONTENT);
    // GET needs no CSRF token; logout clears the cookie
    assert_eq!(t.req(Method::GET, "/v1/account", &[("cookie", &cookie)], None).await.status, StatusCode::OK);
    let lo = t.web(Method::POST, "/v1/auth/web/logout", &cookie, &csrf, None).await;
    assert_eq!(lo.status, StatusCode::NO_CONTENT);
    assert!(lo.cookie().unwrap().contains("Max-Age=0"));
    assert_eq!(t.req(Method::GET, "/v1/account", &[("cookie", &cookie)], None).await.status, StatusCode::UNAUTHORIZED);
}

#[tokio::test]
async fn account_endpoints_rules_privacy_export_delete() {
    let Some(t) = setup().await else { return };
    let (c, x) = t.web_login("OLDRULES", PW).await;
    let a = t.web(Method::GET, "/v1/account", &c, &x, None).await;
    assert_eq!((a.body["rulesAcceptedVersion"].as_str(), a.body["currentRulesVersion"].as_str()), (Some("0"), Some("1")));
    assert_eq!(
        t.web(Method::POST, "/v1/account/rules/accept", &c, &x, Some(json!({"version": "1"}))).await.status,
        StatusCode::NO_CONTENT
    );
    assert_eq!(t.web(Method::GET, "/v1/account", &c, &x, None).await.body["rulesAcceptedVersion"], "1");

    let (sc, sx) = t.web_login("SUSPENDED", PW).await;
    let s = t.web(Method::GET, "/v1/account", &sc, &sx, None).await;
    assert_eq!(s.body["banUntil"], "2026-12-31T00:00:00Z");
    assert_eq!(
        t.web(
            Method::POST,
            "/v1/account/email/change",
            &sc,
            &sx,
            Some(json!({"password": PW, "newEmail": "new@example.test"}))
        )
        .await
        .code(),
        "locked"
    );

    let (pc, px) = t.web_login("BBPLAYER", PW).await;
    let p = t.web(Method::GET, "/v1/account/privacy", &pc, &px, None).await;
    assert_eq!(p.body, json!({"armoryVisibility": "public", "hiddenCharacters": [103]}));
    assert_eq!(
        t.web(Method::PATCH, "/v1/account/privacy", &pc, &px, Some(json!({"hiddenCharacters": [201]}))).await.status,
        StatusCode::BAD_REQUEST,
        "not own guid"
    );
    assert_eq!(
        t.web(Method::PATCH, "/v1/account/privacy", &pc, &px, Some(json!({"armoryVisibility": "nope"})))
            .await
            .status,
        StatusCode::BAD_REQUEST
    );
    let ok = t.web(Method::PATCH, "/v1/account/privacy", &pc, &px, Some(json!({"hiddenCharacters": [102, 103]}))).await;
    assert_eq!(ok.body["hiddenCharacters"], json!([102, 103]));
    assert_eq!(t.get("/v1/armory/characters/Elyndra").await.status, StatusCode::NOT_FOUND);
    let g = t.get("/v1/armory/guilds/Ironhold%20Vanguard").await;
    assert_eq!(
        g.body["roster"].as_array().unwrap().iter().map(|m| m["name"].as_str().unwrap()).collect::<Vec<_>>(),
        ["Thorgrim"]
    );

    let ex = t.web(Method::GET, "/v1/account/export", &pc, &px, None).await;
    assert_eq!(ex.headers["content-disposition"], "attachment; filename=\"bronzebeard-bbplayer-export.json\"");
    let txt = String::from_utf8_lossy(&ex.raw).to_lowercase();
    assert!(!txt.contains("verifier\":") && !txt.contains("salt\":"));
    assert_eq!(ex.body["account"]["name"], "BBPLAYER");

    // email change: confirm link to the new address, notice to the old; confirm updates both stores
    assert_eq!(
        t.web(
            Method::POST,
            "/v1/account/email/change",
            &pc,
            &px,
            Some(json!({"password": "bad", "newEmail": "n@example.test"}))
        )
        .await
        .body["error"]["field"],
        "password"
    );
    assert_eq!(
        t.web(
            Method::POST,
            "/v1/account/email/change",
            &pc,
            &px,
            Some(json!({"password": PW, "newEmail": "Moved@Example.test"}))
        )
        .await
        .status,
        StatusCode::ACCEPTED
    );
    let conf = t.outbox("moved@example.test")[0].link.clone().unwrap();
    assert!(conf.starts_with("/account/security/#e="));
    assert_eq!(t.outbox("player@example.test").last().unwrap().subject, "Your email is being changed");
    assert_eq!(
        t.post("/v1/account/email/confirm", json!({"token": T::token_from_link(&conf)})).await.status,
        StatusCode::NO_CONTENT
    );
    let em = sqlx::query(&t.st.db.sql("SELECT email FROM {auth}.account WHERE id = 2"))
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap();
    assert_eq!(em.get::<String, _>("email"), "MOVED@EXAMPLE.TEST");

    let wrong = t
        .web(Method::POST, "/v1/account/delete", &pc, &px, Some(json!({"password": PW, "confirmName": "someone"})))
        .await;
    assert_eq!(wrong.body["error"]["field"], "confirmName");
    let del = t
        .web(Method::POST, "/v1/account/delete", &pc, &px, Some(json!({"password": PW, "confirmName": "bbplayer"})))
        .await;
    assert_eq!(del.status, StatusCode::ACCEPTED);
    assert!(del.body["deleteAfter"].as_str().unwrap().ends_with('Z'));
    assert_eq!(
        t.get("/v1/armory/characters/Thorgrim").await.status,
        StatusCode::NOT_FOUND,
        "accounts pending deletion leave the armory"
    );
    assert_eq!(t.web(Method::POST, "/v1/account/delete/cancel", &pc, &px, None).await.status, StatusCode::NO_CONTENT);
    assert_eq!(t.get("/v1/armory/characters/Thorgrim").await.status, StatusCode::OK);

    // sessions list: revoke the fixture launcher device
    let list = t.web(Method::GET, "/v1/account/sessions", &pc, &px, None).await;
    let dev = list.body.as_array().unwrap().iter().find(|s| s["kind"] == "launcher").unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();
    assert_eq!(
        t.web(Method::DELETE, &format!("/v1/account/sessions/{dev}"), &pc, &px, None).await.status,
        StatusCode::NO_CONTENT
    );
    assert_eq!(
        t.web(Method::DELETE, &format!("/v1/account/sessions/{dev}"), &pc, &px, None).await.status,
        StatusCode::NOT_FOUND
    );
}

#[tokio::test]
async fn armory_hides_gms_hidden_and_bots_and_is_injection_safe() {
    let Some(t) = setup().await else { return };
    let s = t.get("/v1/armory/search?q=thor").await;
    assert_eq!(
        s.body,
        json!([{"name": "Thorgrim", "level": 60, "race": "Dwarf", "class": "Warrior", "guild": "Ironhold Vanguard"}])
    );
    for hidden in ["Secretalt", "Gamemaster", "Shadowmoss", "NoSuchChar"] {
        let r = t.get(&format!("/v1/armory/characters/{hidden}")).await;
        assert_eq!((r.status, r.code()), (StatusCode::NOT_FOUND, "not_found"), "{hidden}");
    }
    let all = t.get("/v1/armory/search?q=%25%25%25").await; // q = "%%%" must be literal, not a wildcard
    assert_eq!(all.body, json!([]));
    let inj = t.get("/v1/armory/search?q=x%27%20OR%201%3D1%20--%20").await;
    assert_eq!((inj.status, inj.body.clone()), (StatusCode::OK, json!([])));
    assert_eq!(t.get("/v1/armory/search?q=th").await.status, StatusCode::BAD_REQUEST);
    let c = t.get("/v1/armory/characters/thorgrim").await;
    assert_eq!(c.body["name"], "Thorgrim");
    assert_eq!(c.body["lastSeen"], "today");
    assert_eq!(
        c.body["equipment"][0],
        json!({"slot": "Head", "itemId": 900001, "name": "Helm of the Deep Forge", "quality": 4, "itemLevel": 66,
               "displayId": 41250, "enchantId": 3819})
    );
    assert_eq!(c.body["equipment"][1]["slot"], "Main hand");
    assert_eq!(
        (c.body["equipment"][1]["displayId"].clone(), c.body["equipment"][1]["enchantId"].clone()),
        (json!(41262), json!(0))
    );
    assert_eq!(c.body["appearance"], json!({"skin": 3, "face": 5, "hairStyle": 7, "hairColor": 2, "facialStyle": 4}));
    assert_eq!(c.body["professions"][0]["name"], "Mining");
    assert_eq!(c.body["honorKills"], 412);
    let g = t.get("/v1/armory/search?q=Ironhold&type=guild").await;
    assert_eq!(g.body, json!([{"name": "Ironhold Vanguard", "memberCount": 2}]), "Thorgrim + Elyndra visible");
    let roster = t.get("/v1/armory/guilds/ironhold%20vanguard").await;
    assert_eq!(roster.body["roster"].as_array().unwrap().len(), 2);
    assert_eq!(roster.body["createdAt"], "2026-11-11T00:00:00Z");
    // bot/test pattern: a BBTEST account's character never shows
    sqlx::query(
        &t.st
            .db
            .sql("INSERT INTO {auth}.account (id, username, salt, verifier) VALUES (77, 'BBTESTBOT', REPEAT('a',32), REPEAT('b',32))"),
    )
    .execute(&t.st.db.pool)
    .await
    .unwrap();
    sqlx::query(
        &t.st
            .db
            .sql("INSERT INTO {chars}.characters (guid, account, name, race, class, level, taximask, innTriggerId) VALUES (777, 77, 'Thorbot', 1, 1, 10, '', 0)"),
    )
    .execute(&t.st.db.pool)
    .await
    .unwrap();
    assert_eq!(t.get("/v1/armory/characters/Thorbot").await.status, StatusCode::NOT_FOUND);
    assert_eq!(t.get("/v1/armory/search?q=thor").await.body.as_array().unwrap().len(), 1);
}

#[tokio::test]
async fn armory_display_ids_follow_coa_transmog() {
    let Some(t) = setup().await else { return };
    let run = |q: &'static str| {
        let st = t.st.clone();
        async move { sqlx::query(&st.db.sql(q)).execute(&st.db.pool).await.unwrap() }
    };
    run("DELETE FROM {chars}.character_appearance WHERE guid = 101").await;
    run("DELETE FROM {chars}.account_appearance_collection WHERE account_id = 2").await;
    run(
        "INSERT INTO {world}.item_template (entry, name, Quality, ItemLevel, displayid) VALUES (900005, 'Faceguard of Ages', 3, 40, 50123) \
         ON DUPLICATE KEY UPDATE displayid = 50123",
    )
    .await;
    // head (category 1) → appearance 7001 collected from 900005; main hand (category 13) → appearance 7002 NOT in
    // the account's collection (no source item → keeps its own display); neck/ring categories never exist.
    run("INSERT INTO {chars}.account_appearance_collection (account_id, appearance_id, source_item) VALUES (2, 7001, 900005)").await;
    run("INSERT INTO {chars}.character_appearance (guid, category_id, appearance_id) VALUES (101, 1, 7001), (101, 13, 7002)").await;
    let c = t.get("/v1/armory/characters/Thorgrim").await;
    assert_eq!(c.body["equipment"][0]["itemId"], 900001, "the real item stays the item");
    assert_eq!(c.body["equipment"][0]["displayId"], 50123, "head shows the transmog's display");
    assert_eq!(c.body["equipment"][1]["displayId"], 41262, "uncollected appearance → own display");
    // another character's transmog never leaks onto Thorgrim
    run("DELETE FROM {chars}.character_appearance WHERE guid = 101").await;
    run("INSERT INTO {chars}.character_appearance (guid, category_id, appearance_id) VALUES (102, 1, 7001)").await;
    let c = t.get("/v1/armory/characters/Thorgrim").await;
    assert_eq!(c.body["equipment"][0]["displayId"], 41250);
    run("DELETE FROM {chars}.character_appearance WHERE guid IN (101, 102)").await;
    run("DELETE FROM {chars}.account_appearance_collection WHERE account_id = 2").await;
}

#[tokio::test]
async fn characters_services_soft_delete_restore_stats_friends() {
    let Some(t) = setup().await else { return };
    let l = t.launcher_login("BBPLAYER", PW, "pc").await;
    let tok = l.body["session"]["token"].as_str().unwrap().to_string();
    let list = t.bearer(Method::GET, "/v1/account/characters", &tok, None).await;
    let names: Vec<&str> = list.body.as_array().unwrap().iter().map(|c| c["name"].as_str().unwrap()).collect();
    assert_eq!(names, ["Thorgrim", "Elyndra", "Secretalt"]);
    let el = &list.body[1];
    assert_eq!(
        (el["race"].as_str(), el["class"].as_str(), el["guild"].as_str(), el["faction"].as_str()),
        (Some("Night Elf"), Some("Priest"), Some("Ironhold Vanguard"), Some("Alliance"))
    );
    assert_eq!(list.body[2]["hidden"], true);

    // services via at_login; online character refused; duplicates refused; other account's character = 404
    let r = t
        .bearer(Method::POST, "/v1/account/characters/102/services", &tok, Some(json!({"service": "rename"})))
        .await;
    assert_eq!(r.status, StatusCode::ACCEPTED, "{:?}", r.body);
    let at = sqlx::query(&t.st.db.sql("SELECT at_login FROM {chars}.characters WHERE guid = 102"))
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap();
    assert_eq!(at.get::<u16, _>("at_login") & 0x01, 0x01);
    assert_eq!(
        t.bearer(Method::POST, "/v1/account/characters/102/services", &tok, Some(json!({"service": "rename"})))
            .await
            .code(),
        "already_pending"
    );
    assert_eq!(
        t.bearer(Method::POST, "/v1/account/characters/102/services", &tok, Some(json!({"service": "faction"})))
            .await
            .status,
        StatusCode::ACCEPTED
    );
    assert_eq!(
        t.bearer(Method::POST, "/v1/account/characters/102/services", &tok, Some(json!({"service": "race"})))
            .await
            .code(),
        "already_pending"
    );
    assert_eq!(
        t.bearer(Method::POST, "/v1/account/characters/101/services", &tok, Some(json!({"service": "customize"})))
            .await
            .code(),
        "character_online"
    );
    assert_eq!(
        t.bearer(Method::POST, "/v1/account/characters/201/services", &tok, Some(json!({"service": "customize"})))
            .await
            .status,
        StatusCode::NOT_FOUND
    );
    assert_eq!(
        t.bearer(Method::POST, "/v1/account/characters/102/services", &tok, Some(json!({"service": "gold"})))
            .await
            .status,
        StatusCode::BAD_REQUEST
    );

    // soft delete: guild members are refused; a guild-less offline character is unlinked, then restored
    assert_eq!(
        t.bearer(Method::POST, "/v1/account/characters/102/delete", &tok, Some(json!({"confirmName": "Elyndra"})))
            .await
            .code(),
        "character_busy"
    );
    sqlx::query(
        &t.st
            .db
            .sql("INSERT INTO {chars}.characters (guid, account, name, race, class, level, taximask, innTriggerId) VALUES (104, 2, 'Lonewolf', 3, 3, 20, '', 0)"),
    )
    .execute(&t.st.db.pool)
    .await
    .unwrap();
    assert_eq!(
        t.bearer(Method::POST, "/v1/account/characters/104/delete", &tok, Some(json!({"confirmName": "Lonewol"})))
            .await
            .status,
        StatusCode::BAD_REQUEST
    );
    let d = t
        .bearer(Method::POST, "/v1/account/characters/104/delete", &tok, Some(json!({"confirmName": "lonewolf"})))
        .await;
    assert_eq!(d.status, StatusCode::ACCEPTED, "{:?}", d.body);
    let row = sqlx::query(
        &t.st
            .db
            .sql("SELECT CAST(name AS CHAR) AS name, account, CAST(deleteInfos_Name AS CHAR) AS deleteInfos_Name, deleteInfos_Account FROM {chars}.characters WHERE guid = 104"),
    )
    .fetch_one(&t.st.db.pool)
    .await
    .unwrap();
    assert_eq!((row.get::<String, _>("name"), row.get::<u32, _>("account")), (String::new(), 0));
    assert_eq!(row.get::<Option<String>, _>("deleteInfos_Name").as_deref(), Some("Lonewolf"));
    let dl = t.bearer(Method::GET, "/v1/account/characters/deleted", &tok, None).await;
    assert_eq!(dl.body[0]["name"], "Lonewolf");
    assert!(dl.body[0]["restorableUntil"].is_string());
    let rs = t.bearer(Method::POST, "/v1/account/characters/104/restore", &tok, None).await;
    assert_eq!(rs.status, StatusCode::OK, "{:?}", rs.body);
    let row = sqlx::query(
        &t.st
            .db
            .sql("SELECT CAST(name AS CHAR) AS name, account, deleteDate FROM {chars}.characters WHERE guid = 104"),
    )
    .fetch_one(&t.st.db.pool)
    .await
    .unwrap();
    assert_eq!(
        (row.get::<String, _>("name"), row.get::<u32, _>("account"), row.get::<Option<u32>, _>("deleteDate")),
        ("Lonewolf".into(), 2, None)
    );
    let nc = sqlx::query(&t.st.db.sql("SELECT numchars FROM {auth}.realmcharacters WHERE acctid = 2"))
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap();
    assert_eq!(nc.get::<u8, _>("numchars"), 4);
    // the account in world blocks delete/restore (services are rate-limited to 10/h; this test used them all)
    t.reset_limits();
    sqlx::query(&t.st.db.sql("UPDATE {auth}.account SET online = 1 WHERE id = 2"))
        .execute(&t.st.db.pool)
        .await
        .unwrap();
    assert_eq!(
        t.bearer(Method::POST, "/v1/account/characters/104/delete", &tok, Some(json!({"confirmName": "Lonewolf"})))
            .await
            .code(),
        "character_online"
    );

    let stats = t.bearer(Method::GET, "/v1/account/stats", &tok, None).await;
    assert_eq!(stats.body["characters"], 4);
    assert_eq!(stats.body["maxLevelCount"], 1);
    assert_eq!(stats.body["honorKills"], 412);
    assert!(stats.body["byClass"].as_array().unwrap().iter().any(|c| c["name"] == "Warrior"));

    sqlx::query(
        &t.st
            .db
            .sql("INSERT INTO {chars}.character_social (guid, friend, flags, note) VALUES (101, 201, 1, 'tank'), (101, 401, 1, '')"),
    )
    .execute(&t.st.db.pool)
    .await
    .unwrap();
    let fr = t.bearer(Method::GET, "/v1/account/friends", &tok, None).await;
    assert_eq!(fr.body[0]["character"], "Thorgrim");
    let friends = fr.body[0]["friends"].as_array().unwrap();
    assert_eq!(friends.len(), 2);
    assert!(friends.iter().all(|f| f["online"] == false), "GM shows offline, Kaltrok is offline");
}

async fn exec(t: &T, sql: &str) {
    sqlx::query(&t.st.db.sql(sql)).execute(&t.st.db.pool).await.unwrap();
}

async fn at_login(t: &T, guid: u32) -> u16 {
    sqlx::query(&t.st.db.sql("SELECT at_login FROM {chars}.characters WHERE guid = ?"))
        .bind(guid)
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap()
        .get::<u16, _>("at_login")
}

#[tokio::test]
async fn character_services_auth_disabled_cookie_and_rate_limit() {
    // only rename + customize offered by this realm's config
    let Some(t) = setup_with(|c| c.accounts.character_services = vec!["rename".into(), "customize".into()]).await else {
        return;
    };
    // no session → 401, nothing written
    let anon = t.post("/v1/account/characters/103/services", json!({"service": "rename"})).await;
    assert_eq!(anon.status, StatusCode::UNAUTHORIZED, "{:?}", anon.body);
    assert_eq!(at_login(&t, 103).await, 0);

    let l = t.launcher_login("BBPLAYER", PW, "pc").await;
    let tok = l.body["session"]["token"].as_str().unwrap().to_string();
    // customize sets exactly AT_LOGIN_CUSTOMIZE (0x08) and the list reports it
    let r = t
        .bearer(Method::POST, "/v1/account/characters/103/services", &tok, Some(json!({"service": "customize"})))
        .await;
    assert_eq!(r.status, StatusCode::ACCEPTED, "{:?}", r.body);
    assert_eq!(r.body["pendingServices"], json!(["customize"]));
    assert_eq!(at_login(&t, 103).await, 0x08);
    let list = t.bearer(Method::GET, "/v1/account/characters", &tok, None).await;
    let sa = list.body.as_array().unwrap().iter().find(|c| c["guid"] == 103).unwrap().clone();
    assert_eq!(sa["pendingServices"], json!(["customize"]));
    // a service the config does not offer → 400 on the service field, no flag
    let f = t
        .bearer(Method::POST, "/v1/account/characters/102/services", &tok, Some(json!({"service": "faction"})))
        .await;
    assert_eq!((f.status, f.body["error"]["field"].as_str()), (StatusCode::BAD_REQUEST, Some("service")));
    assert_eq!(at_login(&t, 102).await, 0);
    // missing body field → 400 too
    assert_eq!(
        t.bearer(Method::POST, "/v1/account/characters/102/services", &tok, Some(json!({}))).await.status,
        StatusCode::BAD_REQUEST
    );

    // website cookie session (Origin + CSRF) works the same; without CSRF it is refused
    let (pc, px) = t.web_login("bbplayer", PW).await;
    assert_eq!(
        t.web(Method::POST, "/v1/account/characters/103/services", &pc, "bad-csrf", Some(json!({"service": "rename"})))
            .await
            .status,
        StatusCode::FORBIDDEN
    );
    assert_eq!(at_login(&t, 103).await, 0x08);
    let w = t
        .web(Method::POST, "/v1/account/characters/103/services", &pc, &px, Some(json!({"service": "rename"})))
        .await;
    assert_eq!(w.status, StatusCode::ACCEPTED, "{:?}", w.body);
    assert_eq!(at_login(&t, 103).await, 0x09);

    // another account's character is 404 and untouched; 10 service calls per hour per account, then 429 + Retry-After
    t.reset_limits();
    for _ in 0..10 {
        let r = t
            .bearer(Method::POST, "/v1/account/characters/201/services", &tok, Some(json!({"service": "rename"})))
            .await;
        assert_eq!(r.status, StatusCode::NOT_FOUND, "{:?}", r.body);
    }
    assert_eq!(at_login(&t, 201).await, 0);
    let rl = t
        .bearer(Method::POST, "/v1/account/characters/102/services", &tok, Some(json!({"service": "rename"})))
        .await;
    assert_eq!((rl.status, rl.code()), (StatusCode::TOO_MANY_REQUESTS, "rate_limited"));
    assert!(rl.headers.get("retry-after").is_some());
    assert_eq!(at_login(&t, 102).await, 0);
}

#[tokio::test]
async fn character_delete_restore_refusals() {
    let Some(t) = setup_with(|c| c.accounts.char_delete_min_level = 10).await else { return };
    let l = t.launcher_login("BBPLAYER", PW, "pc").await;
    let tok = l.body["session"]["token"].as_str().unwrap().to_string();
    let del = |guid: u32, name: &'static str| {
        let (t, tok) = (&t, tok.clone());
        async move {
            t.bearer(Method::POST, &format!("/v1/account/characters/{guid}/delete"), &tok, Some(json!({"confirmName": name})))
                .await
        }
    };
    let restore = |guid: u32| {
        let (t, tok) = (&t, tok.clone());
        async move { t.bearer(Method::POST, &format!("/v1/account/characters/{guid}/restore"), &tok, None).await }
    };
    exec(
        &t,
        "INSERT INTO {chars}.characters (guid, account, name, race, class, level, taximask, innTriggerId) VALUES \
         (105, 2, 'Lowbie', 1, 1, 5, '', 0), (106, 2, 'Grouped', 1, 1, 20, '', 0), (107, 2, 'Arenaone', 1, 1, 20, '', 0), (108, 2, 'Phoenix', 1, 1, 20, '', 0)",
    )
    .await;
    exec(&t, "INSERT INTO {chars}.group_member (guid, memberGuid) VALUES (1, 106)").await;
    exec(&t, "INSERT INTO {chars}.arena_team_member (arenaTeamId, guid) VALUES (1, 107)").await;

    // not the owner → 404; online → character_online; below CharDelete.MinLevel → delete in game; group / arena → busy
    assert_eq!(del(201, "Kaltrok").await.status, StatusCode::NOT_FOUND);
    assert_eq!(del(101, "Thorgrim").await.code(), "character_online");
    assert_eq!(del(105, "Lowbie").await.code(), "delete_in_game");
    assert_eq!(del(106, "Grouped").await.code(), "character_busy");
    assert_eq!(del(107, "Arenaone").await.code(), "character_busy");
    let still = sqlx::query(&t.st.db.sql("SELECT COUNT(*) AS n FROM {chars}.characters WHERE account = 2 AND deleteDate IS NULL"))
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap()
        .get::<i64, _>("n");
    assert_eq!(still, 7, "no refused delete changed a row");

    let d = del(108, "Phoenix").await;
    assert_eq!(d.status, StatusCode::ACCEPTED, "{:?}", d.body);
    t.reset_limits();

    // the name was taken meanwhile → name_taken, row stays deleted
    exec(
        &t,
        "INSERT INTO {chars}.characters (guid, account, name, race, class, level, taximask, innTriggerId) VALUES (120, 3, 'Phoenix', 1, 1, 1, '', 0)",
    )
    .await;
    assert_eq!(restore(108).await.code(), "name_taken");
    exec(&t, "DELETE FROM {chars}.characters WHERE guid = 120").await;
    // account already at max_characters (10) → account_full
    exec(
        &t,
        "INSERT INTO {chars}.characters (guid, account, name, race, class, level, taximask, innTriggerId) VALUES \
         (110, 2, 'Filla', 1, 1, 1, '', 0), (111, 2, 'Fillb', 1, 1, 1, '', 0), (112, 2, 'Fillc', 1, 1, 1, '', 0), (113, 2, 'Filld', 1, 1, 1, '', 0)",
    )
    .await;
    assert_eq!(restore(108).await.code(), "account_full");
    exec(&t, "DELETE FROM {chars}.characters WHERE guid IN (110, 111, 112, 113)").await;
    // someone else's deleted character → 404
    let l5 = t.launcher_login("SHYPLAYER", PW, "pc5").await;
    let tok5 = l5.body["session"]["token"].as_str().unwrap().to_string();
    assert_eq!(
        t.bearer(Method::POST, "/v1/account/characters/108/restore", &tok5, None).await.status,
        StatusCode::NOT_FOUND
    );
    // the account is in the world → character_online
    exec(&t, "UPDATE {auth}.account SET online = 1 WHERE id = 2").await;
    assert_eq!(restore(108).await.code(), "character_online");
    exec(&t, "UPDATE {auth}.account SET online = 0 WHERE id = 2").await;
    // older than CharDelete.KeepDays → restore_expired and no longer listed
    exec(&t, "UPDATE {chars}.characters SET deleteDate = UNIX_TIMESTAMP() - 31 * 86400 WHERE guid = 108").await;
    assert_eq!(restore(108).await.code(), "restore_expired");
    let dl = t.bearer(Method::GET, "/v1/account/characters/deleted", &tok, None).await;
    assert!(dl.body.as_array().unwrap().iter().all(|c| c["guid"] != 108), "{:?}", dl.body);
    let row = sqlx::query(&t.st.db.sql("SELECT account, deleteDate FROM {chars}.characters WHERE guid = 108"))
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap();
    assert_eq!(row.get::<u32, _>("account"), 0);
    assert!(row.get::<Option<u32>, _>("deleteDate").is_some());
}

#[tokio::test]
async fn character_delete_disabled_by_config() {
    let Some(t) = setup_with(|c| c.accounts.character_delete_enabled = false).await else {
        return;
    };
    let l = t.launcher_login("BBPLAYER", PW, "pc").await;
    let tok = l.body["session"]["token"].as_str().unwrap().to_string();
    let r = t
        .bearer(Method::POST, "/v1/account/characters/103/delete", &tok, Some(json!({"confirmName": "Secretalt"})))
        .await;
    assert_eq!(r.status, StatusCode::FORBIDDEN, "{:?}", r.body);
    let n = sqlx::query(&t.st.db.sql("SELECT account FROM {chars}.characters WHERE guid = 103"))
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap()
        .get::<u32, _>("account");
    assert_eq!(n, 2);
}

#[tokio::test]
async fn realm_status_history_world_db_and_content() {
    let Some(t) = setup().await else { return };
    // no uptime row → offline
    sqlx::query(&t.st.db.sql("DELETE FROM {auth}.uptime")).execute(&t.st.db.pool).await.unwrap();
    let s = bb_api::routes::realm::compute(&t.st).await.unwrap();
    assert!(!s.online);
    // fresh uptime row + realm flag clear → online; GM characters are not counted
    let now = bb_api::security::now();
    sqlx::query(
        &t.st
            .db
            .sql("INSERT INTO {auth}.uptime (realmid, starttime, uptime, maxplayers, revision) VALUES (1, ?, 100, 0, 'test')"),
    )
    .bind(now - 110)
    .execute(&t.st.db.pool)
    .await
    .unwrap();
    let s = bb_api::routes::realm::compute(&t.st).await.unwrap();
    assert!(s.online);
    assert_eq!(s.players_online, 1, "Thorgrim online, Gamemaster (GM) not counted");
    assert!(s.uptime_sec >= 110);
    assert_eq!(s.name, "Bronzebeard - Warcraft Reborn");
    // stale uptime (worldserver crashed) → offline; flag offline → offline
    sqlx::query(&t.st.db.sql("UPDATE {auth}.uptime SET starttime = ?, uptime = 10"))
        .bind(now - 1000)
        .execute(&t.st.db.pool)
        .await
        .unwrap();
    assert!(!bb_api::routes::realm::compute(&t.st).await.unwrap().online);
    let r = t.get("/v1/realm/status").await;
    assert_eq!(r.headers["cache-control"], "public, max-age=15");
    for k in ["name", "online", "authOnline", "flags", "population", "uptimeSec", "playersOnline", "build", "dbcSet"] {
        assert!(r.body.get(k).is_some(), "status field {k}");
    }
    bb_api::routes::realm::sample(&t.st).await.unwrap();
    let h = t.get("/v1/realm/status/history?range=24h").await;
    assert_eq!((h.body["range"].as_str(), h.body["step"].as_i64()), (Some("24h"), Some(600)));
    assert_eq!(h.body["points"].as_array().unwrap().len(), 144);
    assert_eq!(h.body["points"].as_array().unwrap().iter().filter(|p| p["samples"].as_i64() > Some(0)).count(), 1);
    assert_eq!(t.get("/v1/realm/status/history?range=7d").await.body["points"].as_array().unwrap().len(), 168);

    let items = t.get("/v1/db/search?type=item&q=anvil").await;
    assert_eq!(items.body["results"][0]["name"], "Anvilbreaker");
    assert_eq!(t.get("/v1/db/items/900003").await.body["quality"], 5);
    assert_eq!(t.get("/v1/db/items/1").await.status, StatusCode::NOT_FOUND);
    assert_eq!(t.get("/v1/db/search?type=item&q=a&page=1").await.status, StatusCode::BAD_REQUEST);
    assert_eq!(t.get("/v1/db/search?type=item&q=anvil&page=99").await.status, StatusCode::BAD_REQUEST);
    assert_eq!(t.get("/v1/db/search?type=hack&q=anvil").await.status, StatusCode::BAD_REQUEST);
    if !t.st.dbc().zones.is_empty() {
        let z = t.get("/v1/db/search?type=zone&q=Dun%20Morogh").await;
        assert_eq!(z.body["results"][0]["name"], "Dun Morogh");
        assert_eq!(t.get("/v1/db/zones/1").await.body["name"], "Dun Morogh");
        eprintln!("DBC names loaded from the server DataDir: {} areas", t.st.dbc().zones.len());
    }
    let news = t.get("/v1/content/news").await;
    if news.status == StatusCode::OK {
        assert_eq!(news.body["schema"], 1);
        assert!(news.body["items"].is_array());
    }
    assert_eq!(t.get("/v1/content/..%2F..%2Fetc%2Fpasswd").await.status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn dev_endpoints_absent_unless_enabled() {
    let Some(t) = setup_with(|c| {
        c.dev.endpoints = false;
        c.dev.allow_fixture_reset = false;
    })
    .await
    else {
        return;
    };
    assert_eq!(t.get("/__dev/outbox").await.status, StatusCode::NOT_FOUND);
    assert_eq!(t.post("/__mock/reset", json!({})).await.status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn character_unstuck_moves_offline_character_to_homebind() {
    let Some(t) = setup().await else { return };
    // bb_api_test schemas made before character_homebind joined sql/test-core-schema.sql lack the table
    exec(
        &t,
        "CREATE TABLE IF NOT EXISTS {chars}.character_homebind (guid int unsigned NOT NULL DEFAULT '0', mapId smallint unsigned NOT NULL DEFAULT '0', \
         zoneId smallint unsigned NOT NULL DEFAULT '0', posX float NOT NULL DEFAULT '0', posY float NOT NULL DEFAULT '0', posZ float NOT NULL DEFAULT '0', PRIMARY KEY (guid))",
    )
    .await;
    exec(&t, "DELETE FROM {chars}.character_homebind").await;
    // Elyndra (102) stuck in a dungeon on a transport/taxi; bound in Ironforge. Thorgrim (101) is online.
    exec(
        &t,
        "UPDATE {chars}.characters SET map = 389, zone = 2437, position_x = 3.5, position_y = -14.25, position_z = -17.5, orientation = 2.5, \
         trans_x = 1, transguid = 7, taxi_path = '1 2 3', cinematic = 0 WHERE guid = 102",
    )
    .await;
    exec(
        &t,
        "INSERT INTO {chars}.character_homebind (guid, mapId, zoneId, posX, posY, posZ) VALUES (102, 0, 1537, -4918.88, -940.406, 501.564), (101, 0, 1537, -4918.88, -940.406, 501.564)",
    )
    .await;
    let pos = |guid: u32| {
        let t = &t;
        async move {
            let r = sqlx::query(&t.st.db.sql(
                "SELECT map, zone, position_x, position_y, position_z, orientation, trans_x, transguid, CAST(taxi_path AS CHAR) AS taxi, cinematic FROM {chars}.characters WHERE guid = ?",
            ))
            .bind(guid)
            .fetch_one(&t.st.db.pool)
            .await
            .unwrap();
            (
                r.get::<u16, _>("map"),
                r.get::<u16, _>("zone"),
                r.get::<f32, _>("position_x"),
                r.get::<f32, _>("position_y"),
                r.get::<f32, _>("position_z"),
                r.get::<f32, _>("orientation"),
                r.get::<f32, _>("trans_x"),
                r.get::<i32, _>("transguid"),
                r.get::<Option<String>, _>("taxi"),
                r.get::<u8, _>("cinematic"),
            )
        }
    };
    let url = |g: u32| format!("/v1/account/characters/{g}/unstuck");

    // no session → 401
    assert_eq!(t.post(&url(102), json!({})).await.status, StatusCode::UNAUTHORIZED);
    let l = t.launcher_login("BBPLAYER", PW, "pc").await;
    let tok = l.body["session"]["token"].as_str().unwrap().to_string();
    // online character refused, nothing moves
    assert_eq!(t.bearer(Method::POST, &url(101), &tok, None).await.code(), "character_online");
    // another account's character → 404
    assert_eq!(t.bearer(Method::POST, &url(201), &tok, None).await.status, StatusCode::NOT_FOUND);
    // no bind point yet → no_homebind
    assert_eq!(t.bearer(Method::POST, &url(103), &tok, None).await.code(), "no_homebind");
    // the account in the world (another character logged in) → refused
    exec(&t, "UPDATE {auth}.account SET online = 1 WHERE id = 2").await;
    assert_eq!(t.bearer(Method::POST, &url(102), &tok, None).await.code(), "character_online");
    exec(&t, "UPDATE {auth}.account SET online = 0 WHERE id = 2").await;
    assert_eq!(pos(102).await.0, 389, "refusals did not move the character");

    // success: CHAR_UPD_CHARACTER_POSITION with the homebind row, orientation 0, transport/taxi cleared
    let r = t.bearer(Method::POST, &url(102), &tok, None).await;
    assert_eq!(r.status, StatusCode::OK, "{:?}", r.body);
    assert_eq!((r.body["mapId"].as_i64(), r.body["zoneId"].as_i64()), (Some(0), Some(1537)));
    assert!(r.body["nextAvailableAt"].is_string());
    let p = pos(102).await;
    assert_eq!((p.0, p.1), (0, 1537));
    assert!((p.2 - -4918.88).abs() < 0.01 && (p.3 - -940.406).abs() < 0.01 && (p.4 - 501.564).abs() < 0.01, "{p:?}");
    assert_eq!((p.5, p.6, p.7, p.8.as_deref(), p.9), (0.0, 0.0, 0, Some(""), 1));
    // second use within the cooldown → 429 cooldown + Retry-After (≈ 30 min)
    let c = t.bearer(Method::POST, &url(102), &tok, None).await;
    assert_eq!((c.status, c.code()), (StatusCode::TOO_MANY_REQUESTS, "cooldown"));
    let ra: u64 = c.headers.get("retry-after").unwrap().to_str().unwrap().parse().unwrap();
    assert!((1700..=1800).contains(&ra), "{ra}");
    // the cooldown expires
    exec(&t, "UPDATE {web}.character_unstuck SET used_at = used_at - 1801 WHERE guid = 102").await;
    assert_eq!(t.bearer(Method::POST, &url(102), &tok, None).await.status, StatusCode::OK);

    // website cookie session (Origin + CSRF) uses the same route
    exec(&t, "DELETE FROM {web}.character_unstuck").await;
    t.reset_limits();
    let (pc, px) = t.web_login("bbplayer", PW).await;
    let w = t.web(Method::POST, &url(102), &pc, &px, Some(json!({}))).await;
    assert_eq!(w.status, StatusCode::OK, "{:?}", w.body);
}

#[tokio::test]
async fn character_unstuck_disabled_by_config() {
    let Some(t) = setup_with(|c| c.accounts.unstuck_enabled = false).await else { return };
    let l = t.launcher_login("BBPLAYER", PW, "pc").await;
    let tok = l.body["session"]["token"].as_str().unwrap().to_string();
    let r = t.bearer(Method::POST, "/v1/account/characters/102/unstuck", &tok, None).await;
    assert_eq!(r.status, StatusCode::FORBIDDEN, "{:?}", r.body);
}
