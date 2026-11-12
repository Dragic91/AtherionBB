//! P20.17 vote points (docs/systems/P20-shop-spec.md §5.3): a fake top-list site posts back. Only a verified callback
//! credits VP: valid HMAC postback, forged signature, stale timestamp, replay, cooldown, disabled site, unknown account /
//! token, IP allow-list, staff-only admin and "no enabling without a credential". Skipped without BB_API_TEST_DB_PASS.

mod common;

use axum::http::{Method, StatusCode};
use bb_api::shop::vote::{postback_sig, sign_token};
use common::{Res, PW, T};
use serde_json::{json, Value};

const SECRET: &str = "fake-site-shared-secret-0123456789";

async fn setup() -> Option<T> {
    let t = common::setup_with(|c| {
        c.shop.enabled = true;
        c.server.environment = "dev".into();
    })
    .await?;
    t.reset_limits();
    Some(t)
}

struct W(String, String);
impl W {
    async fn go(&self, t: &T, m: Method, uri: &str, body: Option<Value>) -> Res {
        t.web(m, uri, &self.0, &self.1, body).await
    }
}
async fn login(t: &T, a: &str) -> W {
    let (c, x) = t.web_login(a, PW).await;
    W(c, x)
}

async fn vp(t: &T, w: &W) -> i64 {
    w.go(t, Method::GET, "/v1/shop/vote", None).await.body["vp"].as_i64().unwrap()
}

async fn ledger_votes(t: &T) -> i64 {
    use sqlx::Row;
    let r = sqlx::query(&t.st.db.sql("SELECT COUNT(*) FROM {auth}.shop_ledger WHERE reason = 'vote'"))
        .fetch_one(&t.st.db.pool)
        .await
        .unwrap();
    r.get::<i64, _>(0)
}

/// The fake site: calls our postback the way a top-list does.
async fn postback(t: &T, site: &str, token: &str, ts: i64, sig: &str) -> Res {
    let uri = format!("/v1/shop/vote/callback/{site}?token={token}&ts={ts}&sig={sig}");
    t.req(Method::GET, &uri, &[], None).await
}

fn now() -> i64 {
    bb_api::security::now()
}

async fn add_site(t: &T, gm: &W, id: &str, extra: Value) {
    let mut b =
        json!({"id": id, "name": format!("Fake {id}"), "urlTemplate": format!("https://{id}.example/vote?u={{token}}"), "cooldownHours": 12, "vpReward": 5, "secret": SECRET});
    for (k, v) in extra.as_object().unwrap() {
        b[k] = v.clone();
    }
    let r = gm.go(t, Method::POST, "/v1/shop/admin/vote/sites", Some(b)).await;
    assert_eq!(r.status, StatusCode::CREATED, "{:?}", r.body);
    assert_eq!(r.body["enabled"], false, "created disabled");
}

async fn enable(t: &T, gm: &W, id: &str, on: bool) -> Res {
    gm.go(t, Method::PATCH, &format!("/v1/shop/admin/vote/sites/{id}"), Some(json!({"enabled": on}))).await
}

async fn start(t: &T, w: &W, id: &str) -> Res {
    w.go(t, Method::POST, &format!("/v1/shop/vote/{id}/start"), Some(json!({}))).await
}

fn token_of(r: &Res) -> String {
    let url = r.body["url"].as_str().unwrap();
    url.split("u=").nth(1).unwrap().to_string()
}

#[tokio::test]
async fn vote_postback_end_to_end() {
    let Some(t) = setup().await else { return };
    let gm = login(&t, "BBADMIN").await;
    let p = login(&t, "BBPLAYER").await;

    // no sites → empty status; admin is staff only
    assert_eq!(p.go(&t, Method::GET, "/v1/shop/vote", None).await.body["sites"], json!([]));
    assert_eq!(p.go(&t, Method::GET, "/v1/shop/admin/vote/sites", None).await.status, StatusCode::FORBIDDEN);

    add_site(&t, &gm, "fake", json!({})).await;
    // disabled: invisible, start and postback refused
    assert_eq!(p.go(&t, Method::GET, "/v1/shop/vote", None).await.body["sites"], json!([]));
    assert_eq!(start(&t, &p, "fake").await.code(), "vote_site_unavailable");
    let forged_tok = sign_token(&t.st, 1, "fake", now() + 600);
    let r = postback(&t, "fake", &forged_tok, now(), &postback_sig(SECRET, "fake", &forged_tok, now())).await;
    assert_eq!(r.code(), "vote_site_unavailable", "disabled site credits nothing");

    // cannot enable without the credential its mode needs
    gm.go(&t, Method::PATCH, "/v1/shop/admin/vote/sites/fake", Some(json!({"secret": ""}))).await;
    assert_eq!(enable(&t, &gm, "fake", true).await.status, StatusCode::BAD_REQUEST);
    gm.go(&t, Method::PATCH, "/v1/shop/admin/vote/sites/fake", Some(json!({"secret": SECRET}))).await;
    let r = enable(&t, &gm, "fake", true).await;
    assert_eq!(r.status, StatusCode::OK, "{:?}", r.body);
    assert_eq!(r.body["hasSecret"], true);
    assert!(r.body.get("secret").is_none(), "secret never returned");

    let vp0 = vp(&t, &p).await;
    let s = p.go(&t, Method::GET, "/v1/shop/vote", None).await;
    assert_eq!(s.body["sites"][0]["ready"], true);
    let r = start(&t, &p, "fake").await;
    assert_eq!(r.status, StatusCode::OK, "{:?}", r.body);
    let tok = token_of(&r);
    assert!(tok.starts_with("v1."));

    // starting a vote credits nothing
    assert_eq!(vp(&t, &p).await, vp0);
    // forged signature, wrong secret, stale ts, missing sig, tampered token
    let ts = now();
    assert_eq!(postback(&t, "fake", &tok, ts, "00ff").await.code(), "invalid_signature");
    assert_eq!(
        postback(&t, "fake", &tok, ts, &postback_sig("wrong-secret-wrong-secret", "fake", &tok, ts)).await.code(),
        "invalid_signature"
    );
    assert_eq!(
        postback(&t, "fake", &tok, ts - 3600, &postback_sig(SECRET, "fake", &tok, ts - 3600)).await.code(),
        "invalid_signature"
    );
    let bad = tok.replacen(".", ".9", 1);
    assert_eq!(postback(&t, "fake", &bad, ts, &postback_sig(SECRET, "fake", &bad, ts)).await.code(), "invalid_signature");
    // unknown account: MAC-valid token for an account that never started a vote / does not exist
    let ghost = sign_token(&t.st, 999_999, "fake", now() + 600);
    assert_eq!(postback(&t, "fake", &ghost, ts, &postback_sig(SECRET, "fake", &ghost, ts)).await.code(), "unknown_vote");
    assert_eq!(vp(&t, &p).await, vp0);
    assert_eq!(ledger_votes(&t).await, 0, "no credit without a verified callback");

    // valid postback → +5 VP, ledger 'vote'
    let r = postback(&t, "fake", &tok, ts, &postback_sig(SECRET, "fake", &tok, ts)).await;
    assert_eq!(r.status, StatusCode::OK, "{:?}", r.body);
    assert_eq!(r.body["credited"], true);
    assert_eq!(vp(&t, &p).await, vp0 + 5);
    assert_eq!(ledger_votes(&t).await, 1);
    // replay (same and fresh ts, POST too) → idempotent, no second credit
    let r = postback(&t, "fake", &tok, ts, &postback_sig(SECRET, "fake", &tok, ts)).await;
    assert_eq!((r.status, r.body["duplicate"].clone()), (StatusCode::OK, json!(true)));
    let ts2 = now();
    let uri = format!("/v1/shop/vote/callback/fake?token={tok}&ts={ts2}&sig={}", postback_sig(SECRET, "fake", &tok, ts2));
    assert_eq!(t.req(Method::POST, &uri, &[], None).await.body["credited"], false);
    assert_eq!(vp(&t, &p).await, vp0 + 5);

    // cooldown: status shows the timer, start refused
    let s = p.go(&t, Method::GET, "/v1/shop/vote", None).await;
    assert_eq!(s.body["sites"][0]["ready"], false);
    assert!(s.body["sites"][0]["secondsLeft"].as_i64().unwrap() > 11 * 3600);
    assert_eq!(start(&t, &p, "fake").await.code(), "vote_cooldown");
    // a second token minted before the cooldown (inserted directly) is refused at credit time too
    let tok2 = sign_token(&t.st, s_account(&t, "BBPLAYER").await, "fake", now() + 600);
    sqlx::query(
        &t.st
            .db
            .sql("INSERT INTO {web}.shop_vote (token_hash, account_id, site_id, started_at, expires_at) VALUES (?, ?, 'fake', ?, ?)"),
    )
    .bind(&bb_api::security::hash_token(&tok2)[..])
    .bind(s_account(&t, "BBPLAYER").await)
    .bind(now())
    .bind(now() + 600)
    .execute(&t.st.db.pool)
    .await
    .unwrap();
    assert_eq!(postback(&t, "fake", &tok2, ts2, &postback_sig(SECRET, "fake", &tok2, ts2)).await.code(), "vote_cooldown");
    assert_eq!(ledger_votes(&t).await, 1);

    // disabling stops the postback even for a started token
    let gm_vp = login(&t, "OLDRULES").await;
    let r = start(&t, &gm_vp, "fake").await;
    let tok3 = token_of(&r);
    assert_eq!(enable(&t, &gm, "fake", false).await.body["enabled"], false);
    assert_eq!(
        postback(&t, "fake", &tok3, ts2, &postback_sig(SECRET, "fake", &tok3, ts2)).await.code(),
        "vote_site_unavailable"
    );

    // a token of site A does not credit at site B
    add_site(&t, &gm, "other", json!({})).await;
    assert_eq!(enable(&t, &gm, "other", true).await.status, StatusCode::OK);
    assert_eq!(
        postback(&t, "other", &tok3, ts2, &postback_sig(SECRET, "other", &tok3, ts2)).await.code(),
        "invalid_signature"
    );

    // IP allow-list mode: the test peer is 127.0.0.1
    add_site(&t, &gm, "iponly", json!({"verify": "ip", "ipAllow": ["203.0.113.7"]})).await;
    assert_eq!(enable(&t, &gm, "iponly", true).await.status, StatusCode::OK);
    let r = start(&t, &gm_vp, "iponly").await;
    let tok4 = token_of(&r);
    assert_eq!(
        t.req(Method::GET, &format!("/v1/shop/vote/callback/iponly?token={tok4}"), &[], None).await.code(),
        "ip_not_allowed"
    );
    gm.go(&t, Method::PATCH, "/v1/shop/admin/vote/sites/iponly", Some(json!({"ipAllow": ["127.0.0.1"]}))).await;
    let r = t.req(Method::GET, &format!("/v1/shop/vote/callback/iponly?token={tok4}"), &[], None).await;
    assert_eq!(r.body["credited"], true, "{:?}", r.body);
    assert_eq!(ledger_votes(&t).await, 2);

    let l = gm.go(&t, Method::GET, "/v1/shop/admin/vote/sites", None).await;
    assert_eq!(l.body["sites"].as_array().unwrap().len(), 3);
}

async fn s_account(t: &T, name: &str) -> u32 {
    bb_api::routes::account_by_name(&t.st, name).await.unwrap().unwrap().id
}
