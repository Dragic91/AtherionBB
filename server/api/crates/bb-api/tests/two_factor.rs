//! Two-factor authentication (docs/systems/TWO-FACTOR.md): setup → confirm → login with and without a code (launcher
//! and web), replay rejection, recovery codes single use, failures counted toward the lockout, disable. Run through
//! `server/scripts/85-api.sh test` (shared schema, `--test-threads=1`).

mod common;

use axum::http::{Method, StatusCode};
use bb_api::totp;
use common::{log_text, setup_with, ORIGIN, PW, T};
use serde_json::{json, Value};
use sqlx::Row;

fn now() -> i64 {
    bb_api::security::now()
}

async fn web_login_body(t: &T, body: Value) -> common::Res {
    t.req(Method::POST, "/v1/auth/web/login", &[("origin", ORIGIN)], Some(body)).await
}

async fn launcher(t: &T, extra: Value) -> common::Res {
    let mut b = json!({"account": "bbplayer", "password": PW, "deviceId": "dev-2fa", "deviceName": "PC 2fa"});
    for (k, v) in extra.as_object().unwrap() {
        b[k] = v.clone();
    }
    t.post("/v1/auth/login", b).await
}

/// Setup + confirm for BBPLAYER through the website; returns (secret, recovery codes, cookie, csrf, confirm time).
async fn enable(t: &T) -> (Vec<u8>, Vec<String>, String, String, i64) {
    let (cookie, csrf) = t.web_login("bbplayer", PW).await;
    let st = t.web(Method::GET, "/v1/account/2fa", &cookie, &csrf, None).await;
    assert_eq!(st.body, json!({"enabled": false, "enabledAt": null, "pending": false, "recoveryCodesLeft": 0}));
    // confirm before setup
    let r = t.web(Method::POST, "/v1/account/2fa/confirm", &cookie, &csrf, Some(json!({"code": "123456"}))).await;
    assert_eq!((r.status, r.code()), (StatusCode::CONFLICT, "2fa_not_pending"));

    let s = t.web(Method::POST, "/v1/account/2fa/setup", &cookie, &csrf, None).await;
    assert_eq!(s.status, StatusCode::OK, "{:?}", s.body);
    let b32 = s.body["secret"].as_str().unwrap().to_string();
    assert_eq!(b32.len(), 32);
    assert_eq!(
        s.body["otpauthUri"],
        format!("otpauth://totp/Atherion:BBPLAYER?secret={b32}&issuer=Atherion&algorithm=SHA1&digits=6&period=30")
    );
    assert_eq!(
        (s.body["issuer"].as_str(), s.body["digits"].as_u64(), s.body["period"].as_u64()),
        (Some("Atherion"), Some(6), Some(30))
    );
    // a pending secret is not active: logins still pass without a code
    assert_eq!(launcher(t, json!({})).await.status, StatusCode::OK);
    let st = t.web(Method::GET, "/v1/account/2fa", &cookie, &csrf, None).await;
    assert_eq!((st.body["enabled"].as_bool(), st.body["pending"].as_bool()), (Some(false), Some(true)));
    // a second setup replaces the pending secret
    let s2 = t.web(Method::POST, "/v1/account/2fa/setup", &cookie, &csrf, None).await;
    let b32_2 = s2.body["secret"].as_str().unwrap().to_string();
    assert_ne!(b32, b32_2);
    let secret = totp::base32_decode(&b32_2).unwrap();

    // CSRF still applies
    let no_csrf = t
        .req(Method::POST, "/v1/account/2fa/setup", &[("cookie", &cookie), ("origin", ORIGIN)], Some(json!({})))
        .await;
    assert_eq!(no_csrf.status, StatusCode::FORBIDDEN);

    let bad = t.web(Method::POST, "/v1/account/2fa/confirm", &cookie, &csrf, Some(json!({"code": "000000"}))).await;
    assert_eq!(
        (bad.status, bad.code(), bad.body["error"]["field"].as_str()),
        (StatusCode::BAD_REQUEST, "invalid_input", Some("code"))
    );
    let old = t
        .web(
            Method::POST,
            "/v1/account/2fa/confirm",
            &cookie,
            &csrf,
            Some(json!({"code": totp::code_at(&totp::base32_decode(&b32).unwrap(), now())})),
        )
        .await;
    assert_eq!(old.status, StatusCode::BAD_REQUEST, "the replaced secret no longer works");

    let tc = now();
    let c = t
        .web(Method::POST, "/v1/account/2fa/confirm", &cookie, &csrf, Some(json!({"code": totp::code_at(&secret, tc)})))
        .await;
    assert_eq!(c.status, StatusCode::OK, "{:?}", c.body);
    assert_eq!(c.body["enabled"], true);
    let codes: Vec<String> = c.body["recoveryCodes"].as_array().unwrap().iter().map(|v| v.as_str().unwrap().to_string()).collect();
    assert_eq!(codes.len(), 10);
    assert!(codes.iter().all(|c| c.len() == 11 && totp::normalize_recovery_code(c).is_some()));
    let again = t.web(Method::POST, "/v1/account/2fa/setup", &cookie, &csrf, None).await;
    assert_eq!((again.status, again.code()), (StatusCode::CONFLICT, "2fa_enabled"));
    let st = t.web(Method::GET, "/v1/account/2fa", &cookie, &csrf, None).await;
    assert_eq!(
        (st.body["enabled"].as_bool(), st.body["pending"].as_bool(), st.body["recoveryCodesLeft"].as_i64()),
        (Some(true), Some(false), Some(10))
    );
    (secret, codes, cookie, csrf, tc)
}

async fn events(t: &T, event: &str) -> i64 {
    tokio::time::sleep(std::time::Duration::from_millis(200)).await; // audit rows are written asynchronously
    let r = sqlx::query(&t.st.db.sql("SELECT COUNT(*) AS n FROM {web}.audit_log WHERE account_id = 2 AND event = ?"))
        .bind(event)
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap();
    r.get::<i64, _>("n")
}

#[tokio::test]
async fn enable_login_replay_recovery_and_disable() {
    let Some(t) = setup_with(|c| {
        c.limits.login_per_min = 1000;
        c.limits.password_per_hour = 1000;
    })
    .await
    else {
        return;
    };
    let (secret, codes, cookie, csrf, t0) = enable(&t).await;
    assert_eq!(events(&t, "2fa_enabled").await, 1);

    // stored sealed, never as the plain secret or plain recovery codes; the core's totp_secret stays untouched
    let row = sqlx::query(&t.st.db.sql("SELECT secret_sealed FROM {web}.account_totp WHERE account_id = 2"))
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap();
    let sealed: Vec<u8> = row.get("secret_sealed");
    assert!(!sealed.windows(secret.len()).any(|w| w == secret.as_slice()));
    assert_eq!(totp::open(&t.st.keys.totp, 2, &sealed).unwrap().as_slice(), secret.as_slice());
    let hashes = sqlx::query(&t.st.db.sql("SELECT code_hash FROM {web}.account_recovery_code WHERE account_id = 2"))
        .fetch_all(&t.st.db.pool)
        .await
        .unwrap();
    assert_eq!(hashes.len(), 10);
    for h in &hashes {
        let h: Vec<u8> = h.get("code_hash");
        assert!(codes.iter().all(|c| !h.windows(5).any(|w| w == &c.as_bytes()[..5])));
    }
    let core = sqlx::query(&t.st.db.sql("SELECT totp_secret FROM {auth}.account WHERE id = 2"))
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap();
    assert!(core.get::<Option<Vec<u8>>, _>("totp_secret").is_none());

    // launcher: no code → otp_required, no session
    let r = launcher(&t, json!({})).await;
    assert_eq!((r.status, r.code()), (StatusCode::UNAUTHORIZED, "otp_required"));
    assert!(r.body["error"]["field"].is_null());
    assert!(r.body.get("session").is_none());
    // a wrong password still says invalid_credentials (the code step only follows a correct password)
    let wp = t.launcher_login("bbplayer", "Wrong-Pass-1", "dev-2fa").await;
    assert_eq!(wp.code(), "invalid_credentials");
    // the confirm code's step is used: the same code is refused at login
    let r = launcher(&t, json!({"otp": totp::code_at(&secret, t0)})).await;
    assert_eq!(
        (r.status, r.code(), r.body["error"]["field"].as_str()),
        (StatusCode::UNAUTHORIZED, "otp_required", Some("otp"))
    );
    // next step works once
    let next = totp::code_at(&secret, t0 + 30);
    let ok = launcher(&t, json!({"otp": next})).await;
    assert_eq!(ok.status, StatusCode::OK, "{:?}", ok.body);
    assert!(ok.body["session"]["token"].as_str().unwrap().starts_with("bbs_"));
    let replay = launcher(&t, json!({"otp": next})).await;
    assert_eq!(
        (replay.status, replay.code(), replay.body["error"]["field"].as_str()),
        (StatusCode::UNAUTHORIZED, "otp_required", Some("otp"))
    );
    // an older step than the last used one is refused too (limits reset: these failures would already ask for a captcha)
    t.reset_limits();
    let older = web_login_body(&t, json!({"account": "bbplayer", "password": PW, "otp": totp::code_at(&secret, t0 - 30)})).await;
    assert_eq!((older.status, older.code()), (StatusCode::UNAUTHORIZED, "otp_required"));
    assert!(older.cookie().is_none(), "no session cookie without a valid code");
    assert!(events(&t, "login_otp_failed").await >= 3);
    t.reset_limits();

    // web: no code → otp_required; recovery code works exactly once
    let r = web_login_body(&t, json!({"account": "bbplayer", "password": PW})).await;
    assert_eq!((r.status, r.code()), (StatusCode::UNAUTHORIZED, "otp_required"));
    assert!(r.cookie().is_none());
    let rc = web_login_body(&t, json!({"account": "bbplayer", "password": PW, "recoveryCode": codes[0].to_lowercase()})).await;
    assert_eq!(rc.status, StatusCode::OK, "{:?}", rc.body);
    assert!(rc.cookie().is_some());
    assert_eq!(events(&t, "recovery_code_used").await, 1);
    let rc2 = web_login_body(&t, json!({"account": "bbplayer", "password": PW, "recoveryCode": codes[0]})).await;
    assert_eq!(
        (rc2.status, rc2.code(), rc2.body["error"]["field"].as_str()),
        (StatusCode::UNAUTHORIZED, "otp_required", Some("recoveryCode"))
    );
    let lr = launcher(&t, json!({"recoveryCode": codes[1]})).await;
    assert_eq!(lr.status, StatusCode::OK);
    let st = t.web(Method::GET, "/v1/account/2fa", &cookie, &csrf, None).await;
    assert_eq!(st.body["recoveryCodesLeft"], 8);
    t.reset_limits();

    // disable: password + a current code or a recovery code
    let d = t
        .web(
            Method::POST,
            "/v1/account/2fa/disable",
            &cookie,
            &csrf,
            Some(json!({"password": "Wrong-Pass-1", "recoveryCode": codes[2]})),
        )
        .await;
    assert_eq!(
        (d.status, d.code(), d.body["error"]["field"].as_str()),
        (StatusCode::UNAUTHORIZED, "invalid_credentials", Some("password"))
    );
    let d = t.web(Method::POST, "/v1/account/2fa/disable", &cookie, &csrf, Some(json!({"password": PW}))).await;
    assert_eq!((d.status, d.body["error"]["field"].as_str()), (StatusCode::BAD_REQUEST, Some("code")));
    let d = t
        .web(
            Method::POST,
            "/v1/account/2fa/disable",
            &cookie,
            &csrf,
            Some(json!({"password": PW, "recoveryCode": codes[0]})),
        )
        .await;
    assert_eq!((d.status, d.body["error"]["field"].as_str()), (StatusCode::BAD_REQUEST, Some("recoveryCode")), "used code");
    let d = t
        .web(Method::POST, "/v1/account/2fa/disable", &cookie, &csrf, Some(json!({"password": PW, "code": next})))
        .await;
    assert_eq!((d.status, d.body["error"]["field"].as_str()), (StatusCode::BAD_REQUEST, Some("code")), "replayed code");
    let d = t
        .web(
            Method::POST,
            "/v1/account/2fa/disable",
            &cookie,
            &csrf,
            Some(json!({"password": PW, "recoveryCode": codes[2]})),
        )
        .await;
    assert_eq!(d.status, StatusCode::NO_CONTENT, "{:?}", d.body);
    assert_eq!(events(&t, "2fa_disabled").await, 1);
    let st = t.web(Method::GET, "/v1/account/2fa", &cookie, &csrf, None).await;
    assert_eq!(st.body, json!({"enabled": false, "enabledAt": null, "pending": false, "recoveryCodesLeft": 0}));
    let left = sqlx::query(
        &t.st
            .db
            .sql("SELECT (SELECT COUNT(*) FROM {web}.account_totp WHERE account_id = 2) + (SELECT COUNT(*) FROM {web}.account_recovery_code WHERE account_id = 2) AS n"),
    )
    .fetch_one(&t.st.db.pool)
    .await
    .unwrap();
    assert_eq!(left.get::<i64, _>("n"), 0);
    let d = t
        .web(Method::POST, "/v1/account/2fa/disable", &cookie, &csrf, Some(json!({"password": PW, "code": "123456"})))
        .await;
    assert_eq!((d.status, d.code()), (StatusCode::CONFLICT, "2fa_not_enabled"));
    assert_eq!(launcher(&t, json!({})).await.status, StatusCode::OK, "no code needed after disable");

    // no secret or code ever reaches the log
    let logs = log_text();
    assert!(!logs.contains(&totp::base32_encode(&secret)));
    assert!(codes.iter().all(|c| !logs.contains(c.as_str())));
    assert!(!logs.contains(PW));
}

#[tokio::test]
async fn wrong_codes_count_toward_lockout_and_captcha_and_disable_with_totp() {
    let Some(t) = setup_with(|c| {
        c.limits.login_per_min = 1000;
        c.limits.lockout_after_failures = 4;
    })
    .await
    else {
        return;
    };
    let (secret, codes, cookie, csrf, t0) = enable(&t).await;

    // web: wrong codes are failures, so the captcha is required from the 3rd one
    for _ in 0..3 {
        let r = web_login_body(&t, json!({"account": "bbplayer", "password": PW, "otp": "000000"})).await;
        assert_eq!(r.code(), "otp_required");
    }
    let r = web_login_body(&t, json!({"account": "bbplayer", "password": PW, "otp": totp::code_at(&secret, t0 + 30)})).await;
    assert_eq!(r.code(), "captcha_required");
    // the 4th failure locks the account, a correct code included
    let r = launcher(&t, json!({"otp": "000000"})).await;
    assert_eq!(r.code(), "otp_required");
    let r = launcher(&t, json!({"otp": totp::code_at(&secret, t0 + 30)})).await;
    assert_eq!((r.status, r.code()), (StatusCode::TOO_MANY_REQUESTS, "rate_limited"));
    t.reset_limits();
    let r = launcher(&t, json!({"recoveryCode": codes[0]})).await;
    assert_eq!(r.status, StatusCode::OK, "{:?}", r.body);

    // disable with the authenticator code (the refused attempts above never reached the code check, so t0 + 30 is unused)
    let d = t
        .web(Method::POST, "/v1/account/2fa/disable", &cookie, &csrf, Some(json!({"password": PW, "code": "000000"})))
        .await;
    assert_eq!((d.status, d.body["error"]["field"].as_str()), (StatusCode::BAD_REQUEST, Some("code")));
    let d = t
        .web(
            Method::POST,
            "/v1/account/2fa/disable",
            &cookie,
            &csrf,
            Some(json!({"password": PW, "code": totp::code_at(&secret, t0 - 30)})),
        )
        .await;
    assert_eq!(d.status, StatusCode::BAD_REQUEST, "not newer than the confirm step");
    let d = t
        .web(
            Method::POST,
            "/v1/account/2fa/disable",
            &cookie,
            &csrf,
            Some(json!({"password": PW, "code": totp::code_at(&secret, t0 + 30)})),
        )
        .await;
    assert_eq!(d.status, StatusCode::NO_CONTENT, "{:?}", d.body);
    assert_eq!(t.web(Method::GET, "/v1/account/2fa", &cookie, &csrf, None).await.body["enabled"], false);
}

#[tokio::test]
async fn two_factor_needs_a_session() {
    let Some(t) = setup_with(|_| {}).await else { return };
    assert_eq!(t.get("/v1/account/2fa").await.status, StatusCode::UNAUTHORIZED);
    assert_eq!(t.post("/v1/account/2fa/setup", json!({})).await.status, StatusCode::UNAUTHORIZED);
    // launcher bearer sessions may use the account routes like the other account endpoints
    let s = t.launcher_login("bbplayer", PW, "dev-b").await;
    let tok = s.body["session"]["token"].as_str().unwrap().to_string();
    let st = t.bearer(Method::GET, "/v1/account/2fa", &tok, None).await;
    assert_eq!(st.body["enabled"], false);
}
