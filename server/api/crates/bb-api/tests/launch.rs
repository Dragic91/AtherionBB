//! P21 one-time launch tickets (POST /v1/launch/ticket) — LAUNCHER §2.3.2.
//!
//! The authserver side is mirrored here with the exact SQL of the core's prepared statements
//! (`LOGIN_UPD_LAUNCH_TICKET_CLAIM`, `LOGIN_SEL_LAUNCH_TICKET`, `LOGIN_DEL_LAUNCH_TICKETS`, branch bb/autologin), and
//! the logon proof runs through bb-srp6's port of the core's SRP6 (proven byte-equal in api.rs / core_vectors.rs).
//! Run with `--test-threads=1` (85-api.sh test): every test re-seeds the shared bb_api_test schema.

mod common;

use axum::http::{Method, StatusCode};
use common::{setup, setup_with, PW, T};
use serde_json::json;
use sqlx::Row;

/// `LOGIN_UPD_LAUNCH_TICKET_CLAIM` / `LOGIN_SEL_LAUNCH_TICKET` / `LOGIN_DEL_LAUNCH_TICKETS` (core, bb/autologin).
const CLAIM: &str = "UPDATE {auth}.account_launch_ticket SET claim = ? WHERE account_id = ? AND claim IS NULL AND expires_at > UNIX_TIMESTAMP() ORDER BY id DESC LIMIT 1";
const SELECT: &str = "SELECT realm_id, salt, verifier FROM {auth}.account_launch_ticket WHERE claim = ?";
const DELETE: &str = "DELETE FROM {auth}.account_launch_ticket WHERE account_id = ? OR expires_at <= UNIX_TIMESTAMP()";

/// What the authserver does at the logon challenge: claim the newest valid ticket of the account, read it, delete
/// every ticket of the account (and expired ones). Returns (realm_id, salt, verifier) of the claimed ticket.
async fn authserver_claim(t: &T, account_id: u32) -> Option<(u32, [u8; 32], [u8; 32])> {
    let claim: [u8; 16] = rand_bytes();
    let p = &t.st.db.pool;
    let n = sqlx::query(&t.st.db.sql(CLAIM)).bind(&claim[..]).bind(account_id).execute(p).await.unwrap().rows_affected();
    let row = if n == 1 {
        sqlx::query(&t.st.db.sql(SELECT)).bind(&claim[..]).fetch_optional(p).await.unwrap()
    } else {
        None
    };
    sqlx::query(&t.st.db.sql(DELETE)).bind(account_id).execute(p).await.unwrap();
    row.map(|r| {
        let salt: Vec<u8> = r.get("salt");
        let verifier: Vec<u8> = r.get("verifier");
        (r.get::<u32, _>("realm_id"), salt.try_into().unwrap(), verifier.try_into().unwrap())
    })
}

fn rand_bytes() -> [u8; 16] {
    use rand::RngCore;
    let mut b = [0u8; 16];
    rand::rngs::OsRng.fill_bytes(&mut b);
    b
}

/// Full SRP6 logon (server = the core's algorithm, client = what the 3.3.5a client computes) with `password`.
fn srp_logon(user: &str, password: &str, salt: [u8; 32], verifier: [u8; 32]) -> bool {
    let mut srv = bb_srp6::ServerChallenge::new(user, salt, verifier);
    let p = bb_srp6::client_proof(user, &bb_srp6::upper_only_latin(password), &srv.big_b, &bb_srp6::G, &bb_srp6::n_bytes(), &salt);
    srv.verify_challenge_response(&p.a, &p.m1).is_some()
}

async fn session(t: &T) -> String {
    let r = t.launcher_login("bbplayer", PW, "pc-ticket").await;
    assert_eq!(r.status, StatusCode::OK, "{:?}", r.body);
    r.body["session"]["token"].as_str().unwrap().to_string()
}

async fn ticket(t: &T, token: &str, realm: u32) -> common::Res {
    t.bearer(Method::POST, "/v1/launch/ticket", token, Some(json!({"realmId": realm}))).await
}

#[tokio::test]
async fn ticket_issue_use_once_and_replay_refused() {
    let Some(t) = setup().await else { return };
    let token = session(&t).await;
    let r = ticket(&t, &token, 1).await;
    assert_eq!(r.status, StatusCode::OK, "{:?}", r.body);
    assert_eq!(r.headers.get("cache-control").and_then(|v| v.to_str().ok()), Some("no-store"));
    let tk = r.body["ticket"].as_str().unwrap().to_string();
    assert_eq!(r.body["account"], "BBPLAYER");
    assert_eq!(r.body["realmId"], 1);
    assert_eq!(r.body["realmName"], "Bronzebeard - Warcraft Reborn");
    assert_eq!(r.body["ttlSecs"], 60);
    assert_eq!(tk.len(), 26);
    assert_eq!(tk, tk.to_ascii_uppercase(), "client upper-casing must not change the ticket");

    // stored hashed: bb_web keeps only SHA-256, auth keeps a salted verifier; the plaintext is nowhere
    let p = &t.st.db.pool;
    let h = sqlx::query(&t.st.db.sql("SELECT COUNT(*) AS n FROM {web}.launch_ticket WHERE ticket_hash = ?"))
        .bind(&bb_api::security::hash_token(&tk)[..])
        .fetch_one(p)
        .await
        .unwrap();
    assert_eq!(h.get::<i64, _>("n"), 1);
    let plain = sqlx::query(&t.st.db.sql("SELECT COUNT(*) AS n FROM {web}.launch_ticket WHERE ticket_hash = ? OR session_id = ?"))
        .bind(tk.as_bytes())
        .bind(&tk)
        .fetch_one(p)
        .await
        .unwrap();
    assert_eq!(plain.get::<i64, _>("n"), 0);
    tokio::time::sleep(std::time::Duration::from_millis(200)).await; // audit rows are written asynchronously
    let audit_sql = t.st.db.sql("SELECT COUNT(*) AS n FROM {web}.audit_log WHERE event = 'launch_ticket' AND account_id = 2");
    let audit = sqlx::query(&audit_sql).fetch_one(p).await.unwrap();
    assert_eq!(audit.get::<i64, _>("n"), 1, "ticket issue is audited");
    assert!(!common::log_text().contains(&tk), "ticket must never be logged");

    // the authserver claims it once and the client's SRP6 proof with the ticket as password succeeds
    let (realm, salt, verifier) = authserver_claim(&t, 2).await.expect("ticket claimable");
    assert_eq!(realm, 1);
    assert!(srp_logon("BBPLAYER", &tk, salt, verifier), "SRP6 logon with the ticket");
    assert!(!srp_logon("BBPLAYER", PW, salt, verifier), "the ticket verifier is not the password verifier");
    // replay: the row is gone
    assert!(authserver_claim(&t, 2).await.is_none(), "a used ticket is refused");
    let left = sqlx::query(&t.st.db.sql("SELECT COUNT(*) AS n FROM {auth}.account_launch_ticket"))
        .fetch_one(p)
        .await
        .unwrap();
    assert_eq!(left.get::<i64, _>("n"), 0);

    // normal password login keeps working (account salt/verifier untouched)
    let acc = sqlx::query(&t.st.db.sql("SELECT salt, verifier FROM {auth}.account WHERE id = 2"))
        .fetch_one(p)
        .await
        .unwrap();
    let (s, v): (Vec<u8>, Vec<u8>) = (acc.get("salt"), acc.get("verifier"));
    assert!(srp_logon("BBPLAYER", PW, s.try_into().unwrap(), v.try_into().unwrap()));
    assert_eq!(t.launcher_login("bbplayer", PW, "pc-other").await.status, StatusCode::OK);
}

#[tokio::test]
async fn newest_ticket_wins_and_one_claim_burns_all() {
    let Some(t) = setup().await else { return };
    let token = session(&t).await;
    let a = ticket(&t, &token, 1).await.body["ticket"].as_str().unwrap().to_string();
    let b = ticket(&t, &token, 1).await.body["ticket"].as_str().unwrap().to_string();
    assert_ne!(a, b);
    let (_, salt, verifier) = authserver_claim(&t, 2).await.unwrap();
    assert!(srp_logon("BBPLAYER", &b, salt, verifier), "newest ticket is used");
    assert!(!srp_logon("BBPLAYER", &a, salt, verifier));
    assert!(authserver_claim(&t, 2).await.is_none(), "older ticket burned with the claim");
}

#[tokio::test]
async fn expired_ticket_is_refused() {
    let Some(t) = setup().await else { return };
    let token = session(&t).await;
    assert_eq!(ticket(&t, &token, 1).await.status, StatusCode::OK);
    sqlx::query(&t.st.db.sql("UPDATE {auth}.account_launch_ticket SET expires_at = UNIX_TIMESTAMP() - 1"))
        .execute(&t.st.db.pool)
        .await
        .unwrap();
    assert!(authserver_claim(&t, 2).await.is_none(), "expired ticket refused");
    // ttl is the DB clock + launch.ticket_ttl_secs
    assert_eq!(ticket(&t, &token, 1).await.status, StatusCode::OK);
    let r = sqlx::query(
        &t.st
            .db
            .sql("SELECT CAST(expires_at AS SIGNED) - UNIX_TIMESTAMP() AS left_secs FROM {auth}.account_launch_ticket"),
    )
    .fetch_one(&t.st.db.pool)
    .await
    .unwrap();
    let left = r.get::<i64, _>("left_secs");
    assert!((58..=60).contains(&left), "ttl {left}");
}

#[tokio::test]
async fn wrong_realm_unknown_or_foreign_is_refused() {
    let Some(t) = setup().await else { return };
    let token = session(&t).await;
    let r = ticket(&t, &token, 2).await;
    assert_eq!(r.status, StatusCode::BAD_REQUEST);
    assert_eq!(r.code(), "invalid_realm");
    // a realm row that exists but is not the realm this API serves
    sqlx::query(
        &t.st
            .db
            .sql("INSERT INTO {auth}.realmlist (id, name, address, port, flag, gamebuild) VALUES (3, 'Other', '127.0.0.1', 8086, 0, 12340)"),
    )
    .execute(&t.st.db.pool)
    .await
    .unwrap();
    let r = ticket(&t, &token, 3).await;
    assert_eq!(r.status, StatusCode::BAD_REQUEST);
    sqlx::query(&t.st.db.sql("DELETE FROM {auth}.realmlist WHERE id = 3")).execute(&t.st.db.pool).await.unwrap();
    assert!(authserver_claim(&t, 2).await.is_none(), "no ticket was written for a wrong realm");
}

#[tokio::test]
async fn ticket_rate_limit_and_auth_required() {
    let Some(t) = setup().await else { return };
    let token = session(&t).await;
    for i in 0..6 {
        assert_eq!(ticket(&t, &token, 1).await.status, StatusCode::OK, "ticket {i}");
    }
    let r = ticket(&t, &token, 1).await;
    assert_eq!(r.status, StatusCode::TOO_MANY_REQUESTS);
    assert!(r.headers.get("retry-after").is_some());
    t.reset_limits();
    // no session / bogus session / web cookie session → 401
    assert_eq!(t.post("/v1/launch/ticket", json!({"realmId": 1})).await.status, StatusCode::UNAUTHORIZED);
    assert_eq!(ticket(&t, "bbs_bogus", 1).await.status, StatusCode::UNAUTHORIZED);
    let (cookie, csrf) = t.web_login("BBPLAYER", PW).await;
    let w = t.web(Method::POST, "/v1/launch/ticket", &cookie, &csrf, Some(json!({"realmId": 1}))).await;
    assert_eq!(w.status, StatusCode::UNAUTHORIZED, "only the launcher's bearer session may ask for tickets");
    // logout revokes the session → no more tickets
    assert_eq!(t.bearer(Method::POST, "/v1/auth/logout", &token, None).await.status, StatusCode::NO_CONTENT);
    assert_eq!(ticket(&t, &token, 1).await.status, StatusCode::UNAUTHORIZED);
}

#[tokio::test]
async fn tickets_disabled_answer_503() {
    let Some(t) = setup_with(|c| c.launch.tickets_enabled = false).await else { return };
    let token = session(&t).await;
    let r = ticket(&t, &token, 1).await;
    assert_eq!(r.status, StatusCode::SERVICE_UNAVAILABLE);
    assert_eq!(r.code(), "unavailable");
}
