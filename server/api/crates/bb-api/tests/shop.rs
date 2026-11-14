//! P20 shop integration tests (docs/systems/P20-shop-spec.md §15 "bb-api"): catalog, the §8.1 order transaction
//! (idempotency, double submit, concurrency, insufficient funds, owned, bundles, gifts, cancel, refund requests), CSRF,
//! rate limits, wishlist + sale alerts, mock payments for all six outcomes with signed webhooks (replay, forgery,
//! stale timestamps), chargeback lock, admin, integrity, wipe-test, and the "mock never in production" guards.
//! Runs against the disposable *_test schema (85-api.sh test-db); skipped without BB_API_TEST_DB_PASS.

mod common;

use axum::http::{Method, StatusCode};
use bb_api::config::Config;
use common::{Res, ORIGIN, PW, T};
use serde_json::{json, Value};

async fn shop() -> Option<T> {
    let t = common::setup_with(|c| {
        c.shop.enabled = true;
        c.server.environment = "dev".into();
        c.shop.payments.provider = "mock".into();
        c.shop.payments.mock_ack = "NO-REAL-MONEY".into();
        c.shop.web_url = "http://127.0.0.1:4321".into();
        c.web.origins.push("http://127.0.0.1:4321".into());
        c.shop.catalog_cache_secs = 1;
    })
    .await?;
    t.reset_limits();
    Some(t)
}

struct W {
    cookie: String,
    csrf: String,
}

async fn login(t: &T, acc: &str) -> W {
    let (cookie, csrf) = t.web_login(acc, PW).await;
    W { cookie, csrf }
}

impl W {
    async fn get(&self, t: &T, uri: &str) -> Res {
        t.web(Method::GET, uri, &self.cookie, &self.csrf, None).await
    }
    async fn post(&self, t: &T, uri: &str, body: Value) -> Res {
        t.web(Method::POST, uri, &self.cookie, &self.csrf, Some(body)).await
    }
    async fn send(&self, t: &T, m: Method, uri: &str, body: Value) -> Res {
        t.web(m, uri, &self.cookie, &self.csrf, Some(body)).await
    }
}

fn key() -> String {
    uuid::Uuid::new_v4().to_string()
}

async fn wallet_dp(t: &T, w: &W) -> i64 {
    let r = w.get(t, "/v1/shop/wallet").await;
    assert_eq!(r.status, StatusCode::OK, "{:?}", r.body);
    r.body["dp"].as_i64().unwrap()
}

async fn sql(t: &T, q: &str) {
    sqlx::query(&t.st.db.sql(q)).execute(&t.st.db.pool).await.unwrap();
}

async fn scalar(t: &T, q: &str) -> i64 {
    use sqlx::Row;
    let r = sqlx::query(&t.st.db.sql(q)).fetch_one(&t.st.db.pool).await.unwrap();
    r.try_get::<i64, _>(0).unwrap_or_else(|_| r.try_get::<i32, _>(0).map(i64::from).unwrap_or(0))
}

fn offer<'a>(list: &'a Value, sku: &str) -> &'a Value {
    list["offers"]
        .as_array()
        .unwrap()
        .iter()
        .find(|o| o["sku"] == sku)
        .unwrap_or_else(|| panic!("{sku} not in catalog"))
}

#[tokio::test]
async fn catalog_is_public_cached_and_priced_from_the_db() {
    let Some(t) = shop().await else { return };
    let cfg = t.get("/v1/shop/config").await;
    assert_eq!(cfg.status, StatusCode::OK);
    assert_eq!(cfg.body["enabled"], json!(true));
    assert_eq!(cfg.body["test"], json!(true));
    assert_eq!(cfg.body["provider"], json!("mock"));
    let r = t.get("/v1/shop/catalog?pageSize=60").await;
    assert_eq!(r.status, StatusCode::OK, "{:?}", r.body);
    assert_eq!(r.headers["cache-control"], "public, max-age=60");
    let etag = r.headers["etag"].to_str().unwrap().to_string();
    assert!(
        r.body["offers"].as_array().unwrap().iter().all(|o| o["sku"] != "v-397318"),
        "hidden offers are never listed"
    );
    assert!(r.body["offers"].as_array().unwrap().iter().all(|o| o["owned"].is_null()), "anonymous: no owned flags");
    // §6.6 sales: category rule 30 % off appearances (parent category applies to children), offer rule absolute
    assert_eq!(offer(&r.body, "v-106562")["salePriceDp"], json!(630));
    assert_eq!(offer(&r.body, "v-106562")["discountPct"], json!(30));
    assert!(offer(&r.body, "v-106562")["saleEndsAt"].as_str().unwrap().ends_with('Z'));
    assert_eq!(offer(&r.body, "v-199667")["salePriceDp"], json!(1100));
    assert_eq!(offer(&r.body, "v-99484")["salePriceDp"], Value::Null);
    // 304 on the same version
    let nm = t.req(Method::GET, "/v1/shop/catalog?pageSize=60", &[("if-none-match", etag.as_str())], None).await;
    assert_eq!(nm.status, StatusCode::NOT_MODIFIED);
    // filters: category subtree, search, sale, sort, origin, kind
    let c = t.get("/v1/shop/catalog?cat=appearances&pageSize=60").await.body;
    assert_eq!(c["total"], json!(9));
    let q = t.get("/v1/shop/catalog?q=bazaar%20tokens").await.body;
    assert_eq!(q["total"], json!(4));
    let s = t.get("/v1/shop/catalog?sale=1&pageSize=60").await.body;
    assert_eq!(s["total"], json!(10));
    let p = t.get("/v1/shop/catalog?cat=mounts&sort=price_asc").await.body;
    let prices: Vec<i64> = p["offers"].as_array().unwrap().iter().map(|o| o["finalPriceDp"].as_i64().unwrap()).collect();
    assert!(prices.windows(2).all(|w| w[0] <= w[1]), "{prices:?}");
    assert!(t.get("/v1/shop/catalog?origin=bronzebeard").await.body["offers"]
        .as_array()
        .unwrap()
        .iter()
        .all(|o| o["origin"] == "bronzebeard"));
    assert_eq!(t.get("/v1/shop/catalog?kind=service").await.body["total"], json!(4));
    // detail with bundle lines, item data and related offers
    let d = t.get("/v1/shop/offers/b-original-9").await;
    assert_eq!(d.status, StatusCode::OK);
    assert_eq!(d.body["lines"].as_array().unwrap().len(), 4);
    assert_eq!(d.body["item"]["id"], json!(397318));
    assert_eq!(t.get("/v1/shop/offers/v-397318").await.status, StatusCode::NOT_FOUND);
    assert_eq!(t.get("/v1/shop/offers/nope").await.status, StatusCode::NOT_FOUND);
    // suggestions
    let sg = t.get("/v1/shop/search/suggest?q=bound").await.body;
    assert_eq!(sg["suggestions"][0]["sku"], json!("v-199667"));
    let sg = t.get("/v1/shop/search/suggest?q=mou").await.body;
    assert_eq!(sg["suggestions"][0]["type"], json!("category"));
}

#[tokio::test]
async fn signed_in_catalog_marks_owned_lines_and_reduces_bundles() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    let r = w.get(&t, "/v1/shop/catalog?pageSize=60").await;
    assert_eq!(r.headers["cache-control"], "private, no-store");
    assert_eq!(offer(&r.body, "v-176142")["owned"], json!(true));
    assert_eq!(offer(&r.body, "v-176142")["purchasable"], json!(false));
    let b = offer(&r.body, "b-original-9");
    assert_eq!(b["listPriceDp"], json!(2400));
    assert_eq!(b["priceDp"], json!(1900), "priceDp = what this buyer pays");
    assert_eq!(b["lockedReason"], Value::Null);
    assert_eq!(b["bundlePriceDp"], json!(1900), "list 2400 − owned line 500 (§6.5)");
    assert_eq!(b["ownedLines"], json!(["v-176142"]));
    let owned = w.get(&t, "/v1/shop/catalog?owned=owned").await.body;
    assert_eq!(owned["total"], json!(1));
}

#[tokio::test]
async fn order_is_idempotent_debits_once_and_writes_ledger_lines_and_audit() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    let k = key();
    let body = json!({"lines": [{"sku": "v-99484"}], "idemKey": k});
    let a = w.post(&t, "/v1/shop/orders", body.clone()).await;
    assert_eq!(a.status, StatusCode::CREATED, "{:?}", a.body);
    assert_eq!(a.body["state"], json!("paid"));
    assert_eq!(a.body["totalDp"], json!(1200));
    assert_eq!(a.body["surface"], json!("web"));
    assert_eq!(a.body["lines"][0]["state"], json!("pending"));
    assert_eq!(a.body["canCancel"], json!(true));
    let b = w.post(&t, "/v1/shop/orders", body).await;
    assert_eq!(b.status, StatusCode::OK, "double submit answers with the same order");
    assert_eq!(a.body["id"], b.body["id"]);
    assert_eq!(wallet_dp(&t, &w).await, 3800);
    let id = a.body["id"].as_str().unwrap().to_string();
    assert_eq!(
        scalar(
            &t,
            &format!("SELECT COUNT(*) FROM {{auth}}.shop_ledger WHERE order_id = '{id}' AND reason = 'purchase' AND delta = -1200 AND balance_after = 3800")
        )
        .await,
        1
    );
    assert_eq!(
        scalar(&t, &format!("SELECT COUNT(*) FROM {{auth}}.shop_audit WHERE order_id = '{id}' AND action = 'order.create'")).await,
        1
    );
    assert_eq!(scalar(&t, "SELECT COUNT(*) FROM {auth}.shop_order WHERE account_id = 2").await, 1);
    // once the worldserver delivered the unlock (row in account_vanity_collection) it can never be bought again (P20-D5)
    sql(&t, "INSERT INTO {chars}.account_vanity_collection (account_id, item_id) VALUES (2, 99484)").await;
    let again = w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "v-99484"}], "idemKey": key()})).await;
    assert_eq!(again.status, StatusCode::CONFLICT);
    assert_eq!(again.code(), "owned");
    // the history shows it; the launcher (bearer) sees the same wallet
    let h = w.get(&t, "/v1/shop/orders").await;
    assert_eq!(h.body["items"].as_array().unwrap().len(), 1);
    let l = t.launcher_login("BBPLAYER", PW, "shop-dev").await;
    let tok = l.body["session"]["token"].as_str().or(l.body["token"].as_str()).unwrap().to_string();
    let bw = t.bearer(Method::GET, "/v1/shop/wallet", &tok, None).await;
    assert_eq!(bw.body["dp"], json!(3800));
    let lo = t
        .bearer(Method::POST, "/v1/shop/orders", &tok, Some(json!({"lines": [{"sku": "bt-25"}], "idemKey": key()})))
        .await;
    assert_eq!(lo.status, StatusCode::CREATED, "{:?}", lo.body);
    assert_eq!(lo.body["surface"], json!("launcher"));
}

#[tokio::test]
async fn csrf_origin_and_auth_are_enforced_on_writes() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    let body = json!({"lines": [{"sku": "bt-25"}], "idemKey": key()});
    let no_csrf = t
        .req(Method::POST, "/v1/shop/orders", &[("cookie", w.cookie.as_str()), ("origin", ORIGIN)], Some(body.clone()))
        .await;
    assert_eq!(no_csrf.status, StatusCode::FORBIDDEN);
    let bad_origin = t
        .req(
            Method::POST,
            "/v1/shop/orders",
            &[("cookie", w.cookie.as_str()), ("origin", "https://evil.example"), ("x-csrf-token", w.csrf.as_str())],
            Some(body.clone()),
        )
        .await;
    assert_eq!(bad_origin.status, StatusCode::FORBIDDEN);
    let form = t
        .req_raw(
            Method::POST,
            "/v1/shop/orders",
            &[("cookie", w.cookie.as_str()), ("origin", ORIGIN), ("x-csrf-token", w.csrf.as_str())],
            Some((b"lines=x".to_vec(), "application/x-www-form-urlencoded")),
        )
        .await;
    assert_eq!(form.status, StatusCode::FORBIDDEN, "non-JSON bodies are refused for cookie sessions");
    assert_eq!(t.post("/v1/shop/orders", body.clone()).await.status, StatusCode::UNAUTHORIZED);
    assert_eq!(t.get("/v1/shop/wallet").await.status, StatusCode::UNAUTHORIZED);
    assert_eq!(scalar(&t, "SELECT COUNT(*) FROM {auth}.shop_order").await, 0);
    let ok = w.post(&t, "/v1/shop/orders", body).await;
    assert_eq!(ok.status, StatusCode::CREATED);
}

#[tokio::test]
async fn insufficient_funds_owned_hidden_and_validation_are_refused_without_side_effects() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    let big = w
        .post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "bt-321"}, {"sku": "v-499391"}], "idemKey": key()}))
        .await;
    assert_eq!(big.status, StatusCode::CONFLICT);
    assert_eq!(big.code(), "insufficient_funds");
    assert_eq!(wallet_dp(&t, &w).await, 5000);
    assert_eq!(scalar(&t, "SELECT COUNT(*) FROM {auth}.shop_order").await, 0, "rolled back");
    assert_eq!(scalar(&t, "SELECT COUNT(*) FROM {auth}.shop_ledger WHERE reason = 'purchase'").await, 0);
    let owned = w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "v-176142"}], "idemKey": key()})).await;
    assert_eq!(owned.code(), "owned");
    let twice = w
        .post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "v-23713"}, {"sku": "v-23713"}], "idemKey": key()}))
        .await;
    assert_eq!(twice.code(), "owned");
    assert_eq!(
        w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "v-397318"}], "idemKey": key()})).await.code(),
        "not_sold"
    );
    assert_eq!(
        w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "nope"}], "idemKey": key()})).await.code(),
        "not_sold"
    );
    assert_eq!(
        w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "bt-25"}], "idemKey": "short"})).await.code(),
        "invalid_input"
    );
    assert_eq!(w.post(&t, "/v1/shop/orders", json!({"lines": [], "idemKey": key()})).await.code(), "invalid_input");
    let many: Vec<Value> = (0..21).map(|_| json!({"sku": "bt-25"})).collect();
    assert_eq!(w.post(&t, "/v1/shop/orders", json!({"lines": many, "idemKey": key()})).await.code(), "invalid_input");
    // a service needs the character; someone else's character is refused
    assert_eq!(
        w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "svc-rename"}], "idemKey": key()})).await.code(),
        "invalid_input"
    );
    assert_eq!(
        w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "svc-rename"}], "target": {"guid": 201}, "idemKey": key()}))
            .await
            .code(),
        "invalid_input"
    );
    let svc = w
        .post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "svc-rename"}], "target": {"guid": 102}, "idemKey": key()}))
        .await;
    assert_eq!(svc.status, StatusCode::CREATED, "{:?}", svc.body);
    assert_eq!(svc.body["target"]["name"], json!("Elyndra"));
    // VP purchase (loyalty points)
    let vp = w
        .post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "v-901840", "currency": "VP"}], "idemKey": key()}))
        .await;
    assert_eq!(vp.status, StatusCode::CREATED, "{:?}", vp.body);
    assert_eq!(vp.body["totalVp"], json!(120));
    assert_eq!(w.get(&t, "/v1/shop/wallet").await.body["vp"], json!(80));
    // suspended accounts: read-only shop
    let s = login(&t, "SUSPENDED").await;
    assert_eq!(s.get(&t, "/v1/shop/wallet").await.status, StatusCode::OK);
    let sb = s.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "bt-25"}], "idemKey": key()})).await;
    assert_eq!(sb.code(), "not_eligible");
}

#[tokio::test]
async fn bundles_skip_owned_lines_and_split_the_price() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    let r = w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "b-original-9"}], "idemKey": key()})).await;
    assert_eq!(r.status, StatusCode::CREATED, "{:?}", r.body);
    assert_eq!(r.body["totalDp"], json!(1900));
    let lines = r.body["lines"].as_array().unwrap();
    assert_eq!(lines.len(), 4);
    let skipped: Vec<&Value> = lines.iter().filter(|l| l["state"] == "skipped_owned").collect();
    assert_eq!(skipped.len(), 1);
    assert_eq!(skipped[0]["sku"], json!("v-176142"));
    assert_eq!(lines.iter().map(|l| l["priceDp"].as_i64().unwrap()).sum::<i64>(), 1900);
    // everything owned → not purchasable
    sql(
        &t,
        "INSERT INTO {chars}.account_vanity_collection (account_id, item_id) VALUES (2, 196728), (2, 210732), (2, 397318)",
    )
    .await;
    let all = w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "b-original-9"}], "idemKey": key()})).await;
    assert_eq!(all.code(), "owned");
}

#[tokio::test]
async fn gifts_go_by_character_name_with_a_message() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    let g = w
        .post(
            &t,
            "/v1/shop/orders",
            json!({"lines": [{"sku": "v-23713"}], "target": {"guid": 101}, "gift": {"toCharacter": "Kaltrok", "message": "For the road |cffff0000friend|r"}, "idemKey": key()}),
        )
        .await;
    assert_eq!(g.status, StatusCode::CREATED, "{:?}", g.body);
    assert_eq!(g.body["gift"]["toCharacter"], json!("Kaltrok"));
    assert_eq!(g.body["gift"]["message"], json!("For the road cffff0000friendr"));
    let id = g.body["id"].as_str().unwrap().to_string();
    assert_eq!(
        scalar(&t, &format!("SELECT COUNT(*) FROM {{auth}}.shop_ledger WHERE order_id = '{id}' AND reason = 'gift_sent'")).await,
        1
    );
    assert_eq!(
        scalar(&t, &format!("SELECT CAST(gift_to_account AS SIGNED) FROM {{auth}}.shop_order WHERE id = '{id}'")).await,
        3
    );
    // recipient sees it with the sender's character, never an account name
    let r = login(&t, "OLDRULES").await;
    let rec = r.get(&t, "/v1/shop/gifts").await;
    assert_eq!(rec.body["items"][0]["id"], json!(id));
    assert_eq!(rec.body["items"][0]["gift"]["from"], json!("Thorgrim"));
    assert_eq!(rec.body["items"][0]["gift"]["toCharacter"], Value::Null);
    assert!(!rec.raw.windows(8).any(|w| w == b"BBPLAYER"));
    // refusals: own account, unknown name, not giftable, services, owned by the recipient
    assert_eq!(
        w.post(
            &t,
            "/v1/shop/orders",
            json!({"lines": [{"sku": "v-97331"}], "gift": {"toCharacter": "Elyndra"}, "idemKey": key()})
        )
        .await
        .code(),
        "gift_not_allowed"
    );
    assert_eq!(
        w.post(
            &t,
            "/v1/shop/orders",
            json!({"lines": [{"sku": "v-97331"}], "gift": {"toCharacter": "Nobody"}, "idemKey": key()})
        )
        .await
        .code(),
        "invalid_input"
    );
    assert_eq!(
        w.post(
            &t,
            "/v1/shop/orders",
            json!({"lines": [{"sku": "i-98485"}], "gift": {"toCharacter": "Kaltrok"}, "idemKey": key()})
        )
        .await
        .code(),
        "gift_not_allowed"
    );
    assert_eq!(
        w.post(
            &t,
            "/v1/shop/orders",
            json!({"lines": [{"sku": "svc-rename"}], "target": {"guid": 101}, "gift": {"toCharacter": "Kaltrok"}, "idemKey": key()})
        )
        .await
        .code(),
        "gift_not_allowed"
    );
    sql(&t, "INSERT INTO {chars}.account_vanity_collection (account_id, item_id) VALUES (3, 97331)").await;
    assert_eq!(
        w.post(
            &t,
            "/v1/shop/orders",
            json!({"lines": [{"sku": "v-97331"}], "gift": {"toCharacter": "Kaltrok"}, "idemKey": key()})
        )
        .await
        .code(),
        "owned"
    );
    let long = "x".repeat(141);
    assert_eq!(
        w.post(
            &t,
            "/v1/shop/orders",
            json!({"lines": [{"sku": "v-97331"}], "gift": {"toCharacter": "Shadowmoss", "message": long}, "idemKey": key()})
        )
        .await
        .code(),
        "invalid_input"
    );
}

#[tokio::test]
async fn cancel_within_the_undo_window_refunds_and_a_claimed_order_cannot_be_cancelled() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    let a = w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "v-99484"}], "idemKey": key()})).await;
    let id = a.body["id"].as_str().unwrap().to_string();
    let c = w.post(&t, &format!("/v1/shop/orders/{id}/cancel"), json!({})).await;
    assert_eq!(c.status, StatusCode::OK, "{:?}", c.body);
    assert_eq!(c.body["state"], json!("cancelled"));
    assert_eq!(c.body["lines"][0]["state"], json!("refunded"));
    assert_eq!(wallet_dp(&t, &w).await, 5000);
    assert_eq!(w.post(&t, &format!("/v1/shop/orders/{id}/cancel"), json!({})).await.code(), "not_cancellable");
    // the worldserver claimed it (state delivering): too late
    let b = w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "v-23713"}], "idemKey": key()})).await;
    let id2 = b.body["id"].as_str().unwrap().to_string();
    sql(&t, &format!("UPDATE {{auth}}.shop_order SET state = 'delivering' WHERE id = '{id2}'")).await;
    assert_eq!(w.post(&t, &format!("/v1/shop/orders/{id2}/cancel"), json!({})).await.code(), "not_cancellable");
    // another account cannot see or cancel it
    let o = login(&t, "OLDRULES").await;
    assert_eq!(o.get(&t, &format!("/v1/shop/orders/{id2}")).await.status, StatusCode::NOT_FOUND);
    assert_eq!(o.post(&t, &format!("/v1/shop/orders/{id2}/cancel"), json!({})).await.status, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn refund_request_then_gm_refund_and_resend_of_failed_lines() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    let a = w
        .post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "v-99484"}, {"sku": "bt-25"}], "idemKey": key()}))
        .await;
    let id = a.body["id"].as_str().unwrap().to_string();
    assert_eq!(
        w.post(&t, &format!("/v1/shop/orders/{id}/refund-request"), json!({"reason": "changed my mind"}))
            .await
            .code(),
        "not_eligible",
        "not delivered yet"
    );
    // the worldserver delivered it
    sql(
        &t,
        &format!("UPDATE {{auth}}.shop_order SET state = 'delivered', delivered_at = UTC_TIMESTAMP() WHERE id = '{id}'"),
    )
    .await;
    sql(
        &t,
        &format!("UPDATE {{auth}}.shop_order_line SET state = 'delivered', delivered_at = UTC_TIMESTAMP() WHERE order_id = '{id}'"),
    )
    .await;
    let o = w.get(&t, &format!("/v1/shop/orders/{id}")).await;
    assert_eq!(o.body["canRequestRefund"], json!(true));
    assert_eq!(
        w.post(&t, &format!("/v1/shop/orders/{id}/refund-request"), json!({"reason": "x"})).await.code(),
        "invalid_input"
    );
    let rr = w
        .post(&t, &format!("/v1/shop/orders/{id}/refund-request"), json!({"reason": "Bought the wrong mount"}))
        .await;
    assert_eq!(rr.status, StatusCode::ACCEPTED, "{:?}", rr.body);
    assert_eq!(rr.body["state"], json!("refund_requested"));
    // GM: non-staff refused, revoke refused (worldserver job), keep refunds the refundable line (bazaar tokens are not refund_ok)
    assert_eq!(
        w.post(&t, &format!("/v1/shop/admin/orders/{id}/refund"), json!({"reason": "test"})).await.status,
        StatusCode::FORBIDDEN
    );
    let gm = login(&t, "BBADMIN").await;
    assert_eq!(
        gm.post(&t, &format!("/v1/shop/admin/orders/{id}/refund"), json!({"mode": "revoke", "reason": "test refund"}))
            .await
            .code(),
        "not_eligible"
    );
    let rf = gm
        .post(
            &t,
            &format!("/v1/shop/admin/orders/{id}/refund"),
            json!({"lines": [1], "mode": "keep", "reason": "wrong mount"}),
        )
        .await;
    assert_eq!(rf.status, StatusCode::OK, "{:?}", rf.body);
    assert_eq!(rf.body["refundedDp"], json!(1200));
    assert_eq!(rf.body["state"], json!("delivered"));
    assert_eq!(wallet_dp(&t, &w).await, 5000 - 250);
    let n = w.get(&t, "/v1/shop/notices").await;
    assert!(n.body["items"].as_array().unwrap().iter().any(|i| i["kind"] == "refund" && i["orderId"] == json!(id)));
    // resend: a failed line goes back to pending
    sql(&t, &format!("UPDATE {{auth}}.shop_order SET state = 'partially_delivered' WHERE id = '{id}'")).await;
    sql(&t, &format!("UPDATE {{auth}}.shop_order_line SET state = 'failed' WHERE order_id = '{id}' AND line_no = 2")).await;
    let rs = w.post(&t, &format!("/v1/shop/orders/{id}/resend"), json!({})).await;
    assert_eq!(rs.status, StatusCode::ACCEPTED, "{:?}", rs.body);
    assert_eq!(rs.body["state"], json!("paid"));
    assert_eq!(rs.body["lines"][1]["state"], json!("pending"));
    // gift orders are not refundable by request
    let g = w
        .post(
            &t,
            "/v1/shop/orders",
            json!({"lines": [{"sku": "v-23713"}], "gift": {"toCharacter": "Kaltrok"}, "idemKey": key()}),
        )
        .await;
    let gid = g.body["id"].as_str().unwrap().to_string();
    sql(&t, &format!("UPDATE {{auth}}.shop_order SET state = 'delivered' WHERE id = '{gid}'")).await;
    sql(&t, &format!("UPDATE {{auth}}.shop_order_line SET state = 'delivered' WHERE order_id = '{gid}'")).await;
    assert_eq!(
        w.post(&t, &format!("/v1/shop/orders/{gid}/refund-request"), json!({"reason": "please refund"}))
            .await
            .code(),
        "not_eligible"
    );
}

#[tokio::test]
async fn concurrent_orders_never_overdraw_and_one_key_makes_one_order() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    // two different orders of 3000 DP against 5000 DP: exactly one wins
    let (a, b) = tokio::join!(
        w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "bt-321"}], "idemKey": key()})),
        w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "bt-321"}], "idemKey": key()}))
    );
    let codes = [a.status, b.status];
    assert_eq!(codes.iter().filter(|s| **s == StatusCode::CREATED).count(), 1, "{:?} {:?}", a.body, b.body);
    assert!(a.code() == "insufficient_funds" || b.code() == "insufficient_funds");
    assert_eq!(wallet_dp(&t, &w).await, 2000);
    // the same key twice at once: one order, one debit
    let k = key();
    let (c, d) = tokio::join!(
        w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "bt-25"}], "idemKey": k})),
        w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "bt-25"}], "idemKey": k}))
    );
    assert!(c.status.is_success() && d.status.is_success(), "{:?} {:?}", c.body, d.body);
    assert_eq!(c.body["id"], d.body["id"]);
    assert_eq!(wallet_dp(&t, &w).await, 1750);
    assert_eq!(scalar(&t, "SELECT COUNT(*) FROM {auth}.shop_ledger WHERE account_id = 2 AND reason = 'purchase'").await, 2);
}

#[tokio::test]
async fn shop_rate_limits_answer_429_with_retry_after() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    for i in 0..20 {
        let r = w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "bt-25"}], "idemKey": key()})).await;
        assert_eq!(r.status, StatusCode::CREATED, "order {i}: {:?}", r.body);
    }
    let r = w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "bt-25"}], "idemKey": key()})).await;
    assert_eq!(r.status, StatusCode::TOO_MANY_REQUESTS);
    assert_eq!(r.headers["retry-after"], "3600");
    for _ in 0..29 {
        t.get("/v1/shop/search/suggest?q=bo").await;
    }
    assert_eq!(t.get("/v1/shop/search/suggest?q=bo").await.status, StatusCode::OK);
    assert_eq!(t.get("/v1/shop/search/suggest?q=bo").await.status, StatusCode::TOO_MANY_REQUESTS);
}

#[tokio::test]
async fn wishlist_sale_alerts_notices_and_monthly_limit() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    assert_eq!(
        w.send(&t, Method::PUT, "/v1/shop/wishlist/v-106562", json!({"notifySale": true})).await.status,
        StatusCode::OK
    );
    assert_eq!(w.send(&t, Method::PUT, "/v1/shop/wishlist/v-99484", json!({})).await.status, StatusCode::OK);
    assert_eq!(w.send(&t, Method::PUT, "/v1/shop/wishlist/nope", json!({})).await.status, StatusCode::NOT_FOUND);
    let wl = w.get(&t, "/v1/shop/wishlist").await;
    assert_eq!(wl.body["items"].as_array().unwrap().len(), 2);
    let cat = w.get(&t, "/v1/shop/catalog?wishlist=1").await;
    assert_eq!(cat.body["total"], json!(2));
    // the wishlisted appearance is on sale → exactly one sale notice, even when asked twice
    let n = w.get(&t, "/v1/shop/notices").await;
    let sales: Vec<&Value> = n.body["items"].as_array().unwrap().iter().filter(|i| i["kind"] == "sale").collect();
    assert_eq!(sales.len(), 1);
    assert_eq!(sales[0]["sku"], json!("v-106562"));
    assert_eq!(n.body["unseen"], json!(1));
    assert_eq!(w.get(&t, "/v1/shop/notices").await.body["unseen"], json!(1));
    let seen = w.post(&t, "/v1/shop/notices/seen", json!({"all": true})).await;
    assert_eq!(seen.status, StatusCode::OK);
    assert_eq!(seen.body["unseen"], json!(0));
    assert_eq!(w.get(&t, "/v1/shop/notices").await.body["unseen"], json!(0));
    assert_eq!(
        t.req(
            Method::DELETE,
            "/v1/shop/wishlist/v-99484",
            &[
                ("cookie", w.cookie.as_str()),
                ("origin", ORIGIN),
                ("x-csrf-token", w.csrf.as_str()),
                ("content-type", "application/json")
            ],
            None
        )
        .await
        .status,
        StatusCode::NO_CONTENT
    );
    assert_eq!(w.get(&t, "/v1/shop/wishlist").await.body["items"].as_array().unwrap().len(), 1);
    // self-set monthly limit
    let p = w.send(&t, Method::PATCH, "/v1/shop/wallet", json!({"monthlyLimit": 1000})).await;
    assert_eq!(p.body["monthlyLimit"], json!(1000));
    assert_eq!(
        w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "v-99484"}], "idemKey": key()})).await.code(),
        "limit_reached"
    );
    assert_eq!(
        w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "bt-25"}], "idemKey": key()})).await.status,
        StatusCode::CREATED
    );
    assert_eq!(w.get(&t, "/v1/shop/wallet").await.body["spentThisMonth"], json!(250));
    // preview in game queues a notice
    assert_eq!(w.post(&t, "/v1/shop/offers/v-99484/preview", json!({})).await.status, StatusCode::ACCEPTED);
}

/// Follow a mock checkout: GET the TEST page, press a button, return (status of the POST, Location).
async fn mock_press(t: &T, url: &str, action: &str) -> (StatusCode, String) {
    let path = url.split_once("/api").unwrap().1.to_string();
    let page = t.get(&path).await;
    assert_eq!(page.status, StatusCode::OK);
    let html = String::from_utf8_lossy(&page.raw).to_string();
    assert!(html.contains("Test payment — no real money is charged"), "TEST banner");
    assert!(page.headers["content-security-policy"].to_str().unwrap().contains("form-action"));
    let r = t
        .req_raw(
            Method::POST,
            &format!("{path}/{action}"),
            &[("origin", "http://127.0.0.1:4321")],
            Some((b"".to_vec(), "application/x-www-form-urlencoded")),
        )
        .await;
    let loc = r.headers.get("location").map(|v| v.to_str().unwrap().to_string()).unwrap_or_default();
    (r.status, loc)
}

async fn checkout(t: &T, w: &W, body: Value) -> Res {
    let r = w.post(t, "/v1/shop/checkout", body).await;
    assert_eq!(r.status, StatusCode::CREATED, "{:?}", r.body);
    r
}

#[tokio::test]
async fn mock_payment_success_is_credited_once_and_replays_are_ignored() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    let packs = t.get("/v1/shop/packs").await;
    assert_eq!(packs.body["test"], json!(true));
    assert_eq!(packs.body["packs"].as_array().unwrap().len(), 7);
    assert_eq!(packs.body["promos"].as_array().unwrap().len(), 0, "promos are seeded disabled");
    let k = key();
    let c = checkout(&t, &w, json!({"packSku": "pack-50", "idemKey": k})).await;
    assert_eq!(c.body["test"], json!(true));
    let pid = c.body["paymentId"].as_str().unwrap().to_string();
    let url = c.body["checkoutUrl"].as_str().unwrap().to_string();
    assert!(url.starts_with("http://127.0.0.1:4321/api/v1/shop/mock/checkout/bbm_"));
    // idempotent checkout: same payment, fresh URL, the old link stops working
    let again = w.post(&t, "/v1/shop/checkout", json!({"packSku": "pack-50", "idemKey": k})).await;
    assert_eq!(again.status, StatusCode::OK);
    assert_eq!(again.body["paymentId"], json!(pid));
    assert_eq!(again.body["replay"], json!(true));
    let url2 = again.body["checkoutUrl"].as_str().unwrap().to_string();
    assert_ne!(url, url2);
    assert_eq!(t.get(url.split_once("/api").unwrap().1).await.status, StatusCode::NOT_FOUND);
    // the return page only shows status; nothing is credited before the webhook
    assert_eq!(w.get(&t, &format!("/v1/shop/payments/{pid}")).await.body["state"], json!("created"));
    let (st, loc) = mock_press(&t, &url2, "pay").await;
    assert_eq!(st, StatusCode::SEE_OTHER);
    let prefix = format!("http://127.0.0.1:4321/shop/checkout/return/?payment={pid}&r=");
    assert!(loc.starts_with(&prefix), "{loc}");
    let receipt = loc[prefix.len()..].to_string();
    assert_eq!(receipt.len(), 22, "128-bit URL-safe token");
    // the receipt link opens in a browser without this account's login (launcher purchase): status only, no wallet
    let anon = t.get(&format!("/v1/shop/payments/{pid}?r={receipt}")).await;
    assert_eq!(anon.status, StatusCode::OK);
    assert_eq!(anon.body["state"], json!("succeeded"));
    assert_eq!(anon.body["walletDp"], json!(null));
    assert_eq!(anon.body["otherAccount"], json!(true));
    assert_eq!(anon.body["signedIn"], json!(false));
    // a wrong or missing token shows nothing
    let mut bad = receipt.clone().into_bytes();
    bad[0] = if bad[0] == b'A' { b'B' } else { b'A' };
    let bad = String::from_utf8(bad).unwrap();
    assert_eq!(t.get(&format!("/v1/shop/payments/{pid}?r={bad}")).await.status, StatusCode::NOT_FOUND);
    assert_eq!(t.get(&format!("/v1/shop/payments/{pid}")).await.status, StatusCode::UNAUTHORIZED);
    let p = w.get(&t, &format!("/v1/shop/payments/{pid}")).await;
    assert_eq!(p.body["state"], json!("succeeded"));
    assert_eq!(p.body["credited"]["payment"], json!(50));
    assert_eq!(p.body["credited"]["bonus"], json!(10));
    assert_eq!(p.body["walletDp"], json!(5060));
    // pressing again: single use
    let path = url2.split_once("/api").unwrap().1.to_string();
    let r = t
        .req_raw(Method::POST, &format!("{path}/pay"), &[], Some((vec![], "application/x-www-form-urlencoded")))
        .await;
    assert_eq!(r.status, StatusCode::FORBIDDEN);
    // a replayed (identical) webhook and a new event for the same payment credit nothing more
    let ppid = scalar_str(&t, &format!("SELECT provider_payment_id FROM {{auth}}.shop_payment WHERE id = '{pid}'")).await;
    let body = json!({"id": "evt_replay_1", "type": "payment.succeeded", "providerPaymentId": ppid, "amountMinor": 5000}).to_string();
    for _ in 0..2 {
        let r = post_hook(&t, &body, &sign(&t, bb_api::security::now(), &body)).await;
        assert_eq!(r.status, StatusCode::OK, "{:?}", r.body);
    }
    assert_eq!(wallet_dp(&t, &w).await, 5060);
    assert_eq!(scalar(&t, &format!("SELECT COUNT(*) FROM {{auth}}.shop_ledger WHERE payment_id = '{pid}'")).await, 2);
    assert_eq!(scalar(&t, "SELECT COUNT(*) FROM {auth}.shop_payment WHERE test = 1").await, 1);
    assert_eq!(
        scalar(&t, &format!("SELECT COUNT(*) FROM {{auth}}.shop_ledger WHERE payment_id = '{pid}' AND note LIKE 'test%'")).await,
        2,
        "test DP is tagged"
    );
    let list = w.get(&t, "/v1/shop/payments").await;
    assert_eq!(list.body["items"][0]["id"], json!(pid));
    assert_eq!(list.body["test"], json!(true));
}

async fn scalar_str(t: &T, q: &str) -> String {
    use sqlx::Row;
    sqlx::query(&t.st.db.sql(q)).fetch_one(&t.st.db.pool).await.unwrap().try_get::<String, _>(0).unwrap()
}

fn sign(t: &T, ts: i64, body: &str) -> String {
    bb_api::shop::provider::MockProvider::sign(&t.st.shop.mock_key.unwrap(), ts, body.as_bytes())
}

async fn post_hook(t: &T, body: &str, sig: &str) -> Res {
    t.req_raw(
        Method::POST,
        "/v1/shop/payments/webhook/mock",
        &[("bb-mock-signature", sig)],
        Some((body.as_bytes().to_vec(), "application/json")),
    )
    .await
}

#[tokio::test]
async fn mock_payment_fail_cancel_and_pending_outcomes() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    for (action, want) in [("fail", "failed"), ("cancel", "cancelled")] {
        let c = checkout(&t, &w, json!({"packSku": "pack-15", "idemKey": key()})).await;
        let (s, _) = mock_press(&t, c.body["checkoutUrl"].as_str().unwrap(), action).await;
        assert_eq!(s, StatusCode::SEE_OTHER);
        assert_eq!(
            w.get(&t, &format!("/v1/shop/payments/{}", c.body["paymentId"].as_str().unwrap())).await.body["state"],
            json!(want)
        );
    }
    assert_eq!(wallet_dp(&t, &w).await, 5000, "failed/cancelled payments credit nothing");
    // pending, then success
    let c = checkout(&t, &w, json!({"customAmount": 30, "idemKey": key()})).await;
    assert_eq!(c.body["dp"], json!(30));
    assert_eq!(c.body["bonusDp"], json!(5), "live tier for $25+");
    let url = c.body["checkoutUrl"].as_str().unwrap().to_string();
    let pid = c.body["paymentId"].as_str().unwrap().to_string();
    let (s, loc) = mock_press(&t, &url, "pending").await;
    assert_eq!(s, StatusCode::SEE_OTHER);
    assert!(loc.ends_with(url.split_once("/api").unwrap().1), "pending returns to the test page");
    assert_eq!(w.get(&t, &format!("/v1/shop/payments/{pid}")).await.body["state"], json!("pending"));
    assert_eq!(wallet_dp(&t, &w).await, 5000);
    mock_press(&t, &url, "pay").await;
    assert_eq!(w.get(&t, &format!("/v1/shop/payments/{pid}")).await.body["state"], json!("succeeded"));
    assert_eq!(wallet_dp(&t, &w).await, 5035);
    // out-of-range free amounts and unknown packs
    assert_eq!(w.post(&t, "/v1/shop/checkout", json!({"customAmount": 2, "idemKey": key()})).await.code(), "invalid_input");
    assert_eq!(w.post(&t, "/v1/shop/checkout", json!({"packSku": "nope", "idemKey": key()})).await.code(), "not_sold");
}

#[tokio::test]
async fn mock_refund_and_chargeback_reverse_the_credit_and_lock_the_wallet() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    let gm = login(&t, "BBADMIN").await;
    let c = checkout(&t, &w, json!({"packSku": "pack-100", "idemKey": key()})).await;
    let pid = c.body["paymentId"].as_str().unwrap().to_string();
    mock_press(&t, c.body["checkoutUrl"].as_str().unwrap(), "pay").await;
    assert_eq!(wallet_dp(&t, &w).await, 5125);
    // staff money refund through the provider → refunded webhook → −125 DP
    assert_eq!(
        w.post(&t, &format!("/v1/shop/admin/payments/{pid}/refund"), json!({"reason": "test"})).await.status,
        StatusCode::FORBIDDEN
    );
    let r = gm.post(&t, &format!("/v1/shop/admin/payments/{pid}/refund"), json!({"reason": "player asked"})).await;
    assert_eq!(r.status, StatusCode::OK, "{:?}", r.body);
    assert_eq!(r.body["to"], json!("refunded"));
    assert_eq!(wallet_dp(&t, &w).await, 5000);
    // chargeback on a second payment after the DP were spent: balance goes negative, wallet locked, purchases refused
    assert_eq!(
        gm.post(&t, "/v1/shop/admin/grant", json!({"account": "BBPLAYER", "dp": -4900, "reason": "test setup"}))
            .await
            .status,
        StatusCode::OK
    );
    let c2 = checkout(&t, &w, json!({"packSku": "pack-100", "idemKey": key()})).await;
    let pid2 = c2.body["paymentId"].as_str().unwrap().to_string();
    mock_press(&t, c2.body["checkoutUrl"].as_str().unwrap(), "pay").await;
    assert_eq!(wallet_dp(&t, &w).await, 225);
    let spend = w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "v-168915"}], "idemKey": key()})).await;
    assert_eq!(spend.status, StatusCode::CREATED, "{:?}", spend.body);
    assert_eq!(wallet_dp(&t, &w).await, 15, "tabard 300 − 30 % sale = 210");
    let cb = gm.post(&t, &format!("/v1/shop/admin/payments/{pid2}/chargeback"), json!({"reason": "bank dispute"})).await;
    assert_eq!(cb.status, StatusCode::OK, "{:?}", cb.body);
    assert_eq!(cb.body["to"], json!("charged_back"));
    let wl = w.get(&t, "/v1/shop/wallet").await;
    assert_eq!(wl.body["dp"], json!(15 - 125), "only a chargeback may go below zero");
    assert_eq!(wl.body["locked"], json!(true));
    assert_eq!(
        w.post(&t, "/v1/shop/orders", json!({"lines": [{"sku": "bt-25"}], "idemKey": key()})).await.code(),
        "wallet_locked"
    );
    // the integrity check agrees with the ledger
    let ig = gm.get(&t, "/v1/shop/admin/integrity").await;
    assert_eq!(ig.body["ok"], json!(true), "{:?}", ig.body);
    // receipt actions on the mock page (dev): refund button after success
    let c3 = checkout(&t, &login(&t, "OLDRULES").await, json!({"packSku": "pack-15", "idemKey": key()})).await;
    let u3 = c3.body["checkoutUrl"].as_str().unwrap().to_string();
    mock_press(&t, &u3, "pay").await;
    let page = String::from_utf8_lossy(&t.get(u3.split_once("/api").unwrap().1).await.raw).to_string();
    assert!(page.contains("data-action=\"refund\"") && page.contains("data-action=\"chargeback\""));
    let (s, _) = mock_press(&t, &u3, "refund").await;
    assert_eq!(s, StatusCode::SEE_OTHER);
    assert_eq!(
        scalar_str(
            &t,
            &format!("SELECT state FROM {{auth}}.shop_payment WHERE id = '{}'", c3.body["paymentId"].as_str().unwrap())
        )
        .await,
        "refunded"
    );
}

#[tokio::test]
async fn forged_stale_and_oversized_webhooks_are_refused() {
    let Some(t) = shop().await else { return };
    let body = json!({"id": "evt_x", "type": "payment.succeeded", "providerPaymentId": "mock_x", "amountMinor": 1}).to_string();
    let now = bb_api::security::now();
    assert_eq!(post_hook(&t, &body, "t=1,v1=00").await.status, StatusCode::BAD_REQUEST);
    let forged = bb_api::shop::provider::MockProvider::sign(&[1u8; 32], now, body.as_bytes());
    assert_eq!(post_hook(&t, &body, &forged).await.code(), "invalid_signature");
    assert_eq!(
        post_hook(&t, &body, &sign(&t, now - 3600, &body)).await.code(),
        "invalid_signature",
        "outside the 5 min window"
    );
    let tampered = body.replace("evt_x", "evt_y");
    assert_eq!(post_hook(&t, &tampered, &sign(&t, now, &body)).await.code(), "invalid_signature");
    assert_eq!(
        t.req_raw(Method::POST, "/v1/shop/payments/webhook/mock", &[], Some((body.as_bytes().to_vec(), "application/json")))
            .await
            .status,
        StatusCode::BAD_REQUEST
    );
    assert_eq!(
        t.req_raw(Method::POST, "/v1/shop/payments/webhook/stripe", &[], Some((body.as_bytes().to_vec(), "application/json")))
            .await
            .status,
        StatusCode::NOT_FOUND
    );
    // a valid signature for an unknown payment is recorded and ignored
    let ok = post_hook(&t, &body, &sign(&t, now, &body)).await;
    assert_eq!(ok.body["ignored"], json!("unknown payment"));
    // 64 KiB limit (the rest of the API keeps 16 KiB)
    let big = format!("{{\"pad\":\"{}\"}}", "a".repeat(70 * 1024));
    assert_eq!(post_hook(&t, &big, &sign(&t, now, &big)).await.status, StatusCode::PAYLOAD_TOO_LARGE);
    let mid = format!(
        "{{\"id\":\"evt_m\",\"type\":\"payment.succeeded\",\"providerPaymentId\":\"mock_m\",\"pad\":\"{}\"}}",
        "a".repeat(30 * 1024)
    );
    assert_eq!(post_hook(&t, &mid, &sign(&t, now, &mid)).await.status, StatusCode::OK);
}

#[tokio::test]
async fn promotions_admin_grants_wipe_test_and_integrity_mismatch() {
    let Some(t) = shop().await else { return };
    let w = login(&t, "BBPLAYER").await;
    let gm = login(&t, "BBADMIN").await;
    // honest-shop: enabling needs an end time
    assert_eq!(
        gm.send(&t, Method::PATCH, "/v1/shop/admin/promos/1", json!({"enabled": true, "reason": "x4 week"}))
            .await
            .code(),
        "invalid_input"
    );
    let end = bb_api::security::now() + 3 * 86400;
    let e = gm
        .send(&t, Method::PATCH, "/v1/shop/admin/promos/1", json!({"enabled": true, "endsAt": end, "reason": "x4 week"}))
        .await;
    assert_eq!(e.status, StatusCode::OK, "{:?}", e.body);
    let packs = t.get("/v1/shop/packs").await.body;
    assert_eq!(packs["promos"][0]["kind"], json!("multiplier"));
    assert_eq!(packs["packs"][0]["totalDp"], json!(15 + 3 + 45));
    let c = checkout(&t, &w, json!({"packSku": "pack-15", "idemKey": key()})).await;
    mock_press(&t, c.body["checkoutUrl"].as_str().unwrap(), "pay").await;
    let wl = w.get(&t, "/v1/shop/wallet").await.body;
    assert_eq!(wl["dp"], json!(5063));
    assert_eq!(wl["promoDp"], json!(45));
    // grants: capped, audited, never to oneself; negative = correction
    assert_eq!(
        gm.post(&t, "/v1/shop/admin/grant", json!({"account": "BBADMIN", "dp": 10, "reason": "self"})).await.status,
        StatusCode::FORBIDDEN
    );
    assert_eq!(
        gm.post(&t, "/v1/shop/admin/grant", json!({"account": "BBPLAYER", "dp": 10001, "reason": "too much"}))
            .await
            .code(),
        "invalid_input"
    );
    assert_eq!(gm.post(&t, "/v1/shop/admin/grant", json!({"account": "BBPLAYER", "dp": 10})).await.code(), "invalid_input");
    let g = gm
        .post(&t, "/v1/shop/admin/grant", json!({"character": "Thorgrim", "dp": 100, "reason": "event winner"}))
        .await;
    assert_eq!(g.status, StatusCode::OK, "{:?}", g.body);
    let take = gm.post(&t, "/v1/shop/admin/grant", json!({"account": "2", "dp": -50, "reason": "correction test"})).await;
    assert_eq!(take.body["dp"], json!(5113));
    assert_eq!(scalar(&t, "SELECT COUNT(*) FROM {auth}.shop_audit WHERE action = 'wallet.grant'").await, 2);
    // give: free GM order, surface gm
    let give = gm
        .post(&t, "/v1/shop/admin/give", json!({"character": "Elyndra", "sku": "v-97331", "reason": "bug compensation"}))
        .await;
    assert_eq!(give.status, StatusCode::CREATED, "{:?}", give.body);
    assert_eq!(give.body["totalDp"], json!(0));
    assert_eq!(give.body["surface"], json!("gm"));
    // wipe-test removes exactly the test-payment DP (63), once
    assert_eq!(gm.post(&t, "/v1/shop/admin/wipe-test", json!({})).await.code(), "invalid_input");
    let wt = gm.post(&t, "/v1/shop/admin/wipe-test", json!({"confirm": "wipe-test"})).await;
    assert_eq!(wt.body["accounts"][0]["removed"], json!(63), "{:?}", wt.body);
    assert_eq!(wallet_dp(&t, &w).await, 5050);
    let again = gm.post(&t, "/v1/shop/admin/wipe-test", json!({"confirm": "wipe-test"})).await;
    assert_eq!(again.body["accounts"], json!([]));
    // integrity: ok, then a hand-edited wallet is reported (never fixed)
    assert_eq!(gm.get(&t, "/v1/shop/admin/integrity").await.body["ok"], json!(true));
    sql(&t, "UPDATE {auth}.shop_wallet SET dp = dp + 1 WHERE account_id = 2").await;
    let bad = gm.get(&t, "/v1/shop/admin/integrity").await.body;
    assert_eq!(bad["ok"], json!(false));
    assert_eq!(bad["walletMismatches"][0]["accountId"], json!(2));
    // admin lists, sale rule, offer edit bumps the catalog version
    assert!(!gm.get(&t, "/v1/shop/admin/orders").await.body["items"].as_array().unwrap().is_empty());
    assert!(!gm.get(&t, "/v1/shop/admin/payments").await.body["items"].as_array().unwrap().is_empty());
    assert_eq!(gm.get(&t, "/v1/shop/admin/wallets?account=BBPLAYER").await.body["accountId"], json!(2));
    assert_eq!(
        gm.post(&t, "/v1/shop/admin/rules", json!({"scope": "offer", "ref": "v-99484", "pct": 20})).await.code(),
        "invalid_input",
        "a sale needs an end"
    );
    let v1 = t.get("/v1/shop/config").await.body["catalogVersion"].clone();
    let rule = gm
        .post(
            &t,
            "/v1/shop/admin/rules",
            json!({"scope": "offer", "ref": "v-99484", "pct": 20, "endsAt": end, "label": "Flash sale"}),
        )
        .await;
    assert_eq!(rule.status, StatusCode::CREATED, "{:?}", rule.body);
    let po = gm
        .send(&t, Method::PATCH, "/v1/shop/admin/offers/v-99484", json!({"priceDp": 1000, "reason": "owner price"}))
        .await;
    assert_eq!(po.status, StatusCode::OK);
    assert_ne!(t.get("/v1/shop/config").await.body["catalogVersion"], v1);
    let o = t.get("/v1/shop/offers/v-99484").await.body;
    assert_eq!(o["listPriceDp"], json!(1000));
    assert_eq!(o["priceDp"], json!(800));
    assert_eq!(o["sale"]["pct"], json!(20));
    assert!(o["flags"].as_array().unwrap().iter().any(|f| f == "gift_ok"));
    assert_eq!(o["salePriceDp"], json!(800));
    assert_eq!(
        gm.send(&t, Method::PATCH, "/v1/shop/admin/offers/v-99484", json!({"hidden": true, "reason": "pulled"}))
            .await
            .status,
        StatusCode::OK
    );
    assert_eq!(t.get("/v1/shop/offers/v-99484").await.status, StatusCode::NOT_FOUND);
    assert_eq!(
        gm.send(&t, Method::PATCH, "/v1/shop/admin/offers/v-99484", json!({"hidden": false, "reason": "back"}))
            .await
            .status,
        StatusCode::OK
    );
    assert_eq!(t.get("/v1/shop/offers/v-99484").await.status, StatusCode::OK);
}

#[tokio::test]
async fn disabled_shop_and_no_provider() {
    let Some(t) = common::setup().await else { return };
    let cfg = t.get("/v1/shop/config").await;
    assert_eq!(cfg.body["enabled"], json!(false));
    assert_eq!(t.get("/v1/shop/catalog").await.code(), "shop_disabled");
    let Some(t2) = common::setup_with(|c| c.shop.enabled = true).await else { return };
    let w = login(&t2, "BBPLAYER").await;
    assert_eq!(
        w.post(&t2, "/v1/shop/checkout", json!({"packSku": "pack-15", "idemKey": key()})).await.code(),
        "payments_unavailable"
    );
    assert_eq!(t2.get("/v1/shop/packs").await.body["paymentsAvailable"], json!(false));
    assert_eq!(t2.get("/v1/shop/mock/checkout/bbm_x").await.status, StatusCode::NOT_FOUND);
}

#[test]
fn mock_provider_is_refused_in_production_or_without_ack_or_on_public_origins() {
    let mut c = Config::default();
    c.shop.payments.provider = "mock".into();
    c.shop.payments.mock_ack = "NO-REAL-MONEY".into();
    let e = c.validate().unwrap_err();
    assert!(e.contains("production"), "{e}");
    c.server.environment = "dev".into();
    c.validate().expect("dev + ack + LAN origins");
    c.shop.payments.mock_ack = "yes".into();
    assert!(c.validate().unwrap_err().contains("NO-REAL-MONEY"));
    c.shop.payments.mock_ack = "NO-REAL-MONEY".into();
    c.web.origins.push("https://bronzebeard.example.com".into());
    assert!(c.validate().unwrap_err().contains("public"));
    c.web.origins.pop();
    c.server.public_base_url = "https://shop.example.org".into();
    assert!(c.validate().is_err());
    c.server.public_base_url = "http://192.168.1.20:4321".into();
    c.validate().expect("LAN host");
    c.shop.payments.provider = "stripe".into();
    assert!(c.validate().is_err(), "unknown providers are refused");
    let mut d = Config::default();
    d.server.environment = "prod".into();
    assert!(d.validate().is_err());
    assert!(bb_api::config::is_lan_host("10.0.0.5") && bb_api::config::is_lan_host("bb.lan") && !bb_api::config::is_lan_host("8.8.8.8"));
    assert_eq!(bb_api::config::url_host("https://a.b:8443/x?y"), "a.b");
}
