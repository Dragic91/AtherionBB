//! The shop calls against an in-process mock of bb-api's `/v1/shop/*` (spec §11 + the launcher's shape note): a small
//! HTTP/1.1 server that keeps a wallet, orders (idempotent by `idemKey`), a wishlist and notices, and records every
//! request so the tests can check method, path, query, bearer and body. Same style as the one-shot `fake` server in
//! `tests.rs`, but it answers any number of requests.

use std::collections::HashMap;
use std::sync::{Arc, Mutex};

use serde_json::{Value, json};
use tokio::io::{AsyncReadExt, AsyncWriteExt};

use super::shop::*;
use super::*;

#[derive(Debug, Clone)]
struct Req {
    method: String,
    target: String,
    auth: Option<String>,
    body: Value,
}

#[derive(Default)]
struct World {
    dp: i64,
    orders: HashMap<String, Value>,
    wishlist: Vec<String>,
    notices: Vec<Value>,
    log: Vec<Req>,
}

const PRICES: [(&str, i64); 3] = [
    ("mount-swift-spectral-tiger", 40),
    ("svc-rename", 10),
    ("bt-100", 8),
];

fn route(w: &mut World, r: &Req) -> (u16, Value) {
    let path = r.target.split('?').next().unwrap_or("");
    let authed = r.auth.as_deref() == Some("Bearer bbs_shop");
    let need = |w: &World| -> Option<(u16, Value)> {
        let _ = w;
        (!authed).then(|| {
            (
                401,
                json!({"error": {"code": "unauthorized", "message": "Not logged in"}}),
            )
        })
    };
    match (r.method.as_str(), path) {
        ("GET", "/v1/shop/config") => (200, json!({"enabled": true, "testMode": true, "provider": "mock", "currencies": ["DP", "VP"], "catalogVersion": "7"})),
        ("GET", "/v1/shop/catalog") => (200, json!({"catalogVersion": "7", "page": 1, "pageSize": 24, "total": 1, "hasMore": false,
            "categories": [{"id": 3, "slug": "mounts", "name": "Mounts", "sort": 1}],
            "offers": [{"sku": "mount-swift-spectral-tiger", "kind": "vanity", "name": "Swift Spectral Tiger", "categoryId": 3, "itemCount": 1,
                "priceDp": 40, "flags": ["gift_ok"], "origin": "blizzard-model", "powerClass": "cosmetic", "purchasable": true,
                "owned": if authed { json!(false) } else { Value::Null }}]})),
        ("GET", "/v1/shop/wallet") => need(w).unwrap_or((200, json!({"dp": w.dp, "vp": 10, "promoDp": 0, "locked": false, "pending": 0}))),
        ("POST", "/v1/shop/orders") => {
            if let Some(e) = need(w) {
                return e;
            }
            let key = r.body["idemKey"].as_str().unwrap_or("").to_string();
            if let Some(o) = w.orders.get(&key) {
                return (200, o.clone());
            }
            let total: i64 = r.body["lines"].as_array().unwrap().iter()
                .map(|l| PRICES.iter().find(|p| p.0 == l["sku"]).map_or(0, |p| p.1)).sum();
            if total > w.dp {
                return (409, json!({"error": {"code": "insufficient_funds", "message": "Not enough Donation Points."}}));
            }
            w.dp -= total;
            let id = format!("01JORDER{:02}", w.orders.len() + 1);
            let o = json!({"id": id, "state": "paid", "surface": "launcher", "createdAt": "2026-11-12T10:00:00Z", "totalDp": total, "totalVp": 0,
                "gift": r.body.get("gift"), "lines": [{"lineNo": 1, "sku": r.body["lines"][0]["sku"], "name": "x", "kind": "vanity", "count": 1, "priceDp": total, "state": "pending"}]});
            w.orders.insert(key, o.clone());
            w.notices.insert(0, json!({"id": 100 + w.notices.len(), "kind": "delivered", "orderId": id, "createdAt": "2026-11-12T10:00:05Z"}));
            (201, o)
        }
        ("GET", "/v1/shop/notices") => need(w).unwrap_or((200, json!({"unseen": w.notices.iter().filter(|n| n.get("seenAt").is_none()).count(), "items": w.notices}))),
        ("POST", "/v1/shop/notices/seen") => {
            for n in &mut w.notices {
                n["seenAt"] = json!("2026-11-12T10:01:00Z");
            }
            (200, json!({"unseen": 0}))
        }
        ("PUT", p) if p.starts_with("/v1/shop/wishlist/") => {
            let sku = p.rsplit('/').next().unwrap().to_string();
            w.wishlist.push(sku.clone());
            (200, json!({"sku": sku, "addedAt": "2026-11-12T10:00:00Z", "notifySale": r.body["notifySale"]}))
        }
        ("DELETE", p) if p.starts_with("/v1/shop/wishlist/") => {
            let sku = p.rsplit('/').next().unwrap();
            w.wishlist.retain(|s| s != sku);
            (204, Value::Null)
        }
        ("POST", "/v1/shop/checkout") => (201, json!({"paymentId": "01JPAY01", "checkoutUrl": "http://127.0.0.1/v1/shop/mock/checkout/s1", "test": true})),
        _ => (404, json!({"error": {"code": "not_found", "message": "no route"}})),
    }
}

async fn mock_api(dp: i64) -> (String, Arc<Mutex<World>>) {
    let world = Arc::new(Mutex::new(World {
        dp,
        ..Default::default()
    }));
    let l = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let base = format!("http://{}/", l.local_addr().unwrap());
    let w2 = world.clone();
    tokio::spawn(async move {
        loop {
            let Ok((mut s, _)) = l.accept().await else {
                return;
            };
            let w = w2.clone();
            tokio::spawn(async move {
                let mut req = Vec::new();
                let mut buf = [0u8; 4096];
                let (head, body) = loop {
                    let n = s.read(&mut buf).await.unwrap_or(0);
                    req.extend_from_slice(&buf[..n]);
                    if let Some(end) = req.windows(4).position(|x| x == b"\r\n\r\n") {
                        let head = String::from_utf8_lossy(&req[..end]).to_string();
                        let len = head
                            .lines()
                            .find_map(|l| {
                                l.to_ascii_lowercase()
                                    .strip_prefix("content-length:")
                                    .map(|v| v.trim().to_string())
                            })
                            .and_then(|v| v.parse::<usize>().ok())
                            .unwrap_or(0);
                        if req.len() >= end + 4 + len || n == 0 {
                            break (head, req[end + 4..].to_vec());
                        }
                    } else if n == 0 {
                        return;
                    }
                };
                let mut lines = head.lines();
                let mut first = lines.next().unwrap_or("").split(' ');
                let method = first.next().unwrap_or("").to_string();
                let target = first.next().unwrap_or("").to_string();
                let auth = head.lines().find_map(|l| {
                    l.split_once(':')
                        .filter(|(k, _)| k.eq_ignore_ascii_case("authorization"))
                        .map(|(_, v)| v.trim().to_string())
                });
                let body: Value = serde_json::from_slice(&body).unwrap_or(Value::Null);
                let r = Req {
                    method,
                    target,
                    auth,
                    body,
                };
                let (status, out) = {
                    let mut g = w.lock().unwrap();
                    let res = route(&mut g, &r);
                    g.log.push(r);
                    res
                };
                let text = if out.is_null() {
                    String::new()
                } else {
                    out.to_string()
                };
                let resp = format!(
                    "HTTP/1.1 {status} X\r\ncontent-type: application/json\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{text}",
                    text.len()
                );
                let _ = s.write_all(resp.as_bytes()).await;
                let _ = s.shutdown().await;
            });
        }
    });
    (base, world)
}

#[tokio::test]
async fn public_reads_without_and_with_a_session() {
    let (base, w) = mock_api(100).await;
    let anon = ApiClient::new(&base).unwrap();
    let cfg = anon.shop_config().await.unwrap();
    assert_eq!(
        (cfg["provider"].as_str(), cfg["testMode"].as_bool()),
        (Some("mock"), Some(true))
    );
    let q = CatalogQuery {
        cat: Some("mounts".into()),
        sort: Some("price_asc".into()),
        sale: true,
        min: Some(5),
        ..Default::default()
    };
    let c = anon.shop_catalog(&q).await.unwrap();
    assert!(
        c["offers"][0]["owned"].is_null(),
        "anonymous: no owned flag"
    );
    let signed = anon.clone().with_bearer("bbs_shop");
    let c = signed.shop_catalog(&CatalogQuery::default()).await.unwrap();
    assert_eq!(c["offers"][0]["owned"], json!(false));
    let log = w.lock().unwrap().log.clone();
    assert_eq!(
        log[1].target,
        "/v1/shop/catalog?cat=mounts&sort=price_asc&sale=1&minDp=5"
    );
    assert!(
        log[0].auth.is_none() && log[1].auth.is_none(),
        "anonymous reads send no bearer"
    );
    assert_eq!(
        log[2].auth.as_deref(),
        Some("Bearer bbs_shop"),
        "signed-in catalog sends the bearer (owned flags)"
    );
    // invalid input never reaches the server
    let n = log.len();
    assert!(
        signed
            .shop_catalog(&CatalogQuery {
                sort: Some("x".into()),
                ..Default::default()
            })
            .await
            .is_err()
    );
    assert!(signed.shop_offer("../wallet").await.is_err());
    assert_eq!(w.lock().unwrap().log.len(), n);
}

#[tokio::test]
async fn buy_is_idempotent_and_funds_are_checked() {
    let (base, w) = mock_api(45).await;
    let c = ApiClient::new(&base).unwrap().with_bearer("bbs_shop");
    let key = new_idem_key();
    let o = NewOrder {
        lines: vec![OrderLine {
            sku: "mount-swift-spectral-tiger".into(),
        }],
        target: Some(OrderTarget { guid: 7 }),
        gift: None,
        idem_key: key.clone(),
    };
    let first = c.shop_order_create(o.clone()).await.unwrap();
    let again = c.shop_order_create(o).await.unwrap();
    assert_eq!(first["id"], again["id"], "same idemKey = same order");
    assert_eq!(c.shop_wallet().await.unwrap()["dp"], 5, "charged once");
    let log = w.lock().unwrap().log.clone();
    let post = log.iter().find(|r| r.method == "POST").unwrap();
    assert_eq!(post.body["idemKey"], json!(key));
    assert_eq!(post.body["target"], json!({"guid": 7}));
    assert!(post.body.get("gift").is_none());
    // not enough DP: the API's code reaches the UI
    let e = c
        .shop_order_create(NewOrder {
            lines: vec![OrderLine {
                sku: "svc-rename".into(),
            }],
            target: Some(OrderTarget { guid: 7 }),
            gift: None,
            idem_key: new_idem_key(),
        })
        .await
        .unwrap_err();
    assert_eq!(
        (e.code.as_str(), e.status),
        ("insufficient_funds", Some(409))
    );
}

#[tokio::test]
async fn gift_wishlist_notices_checkout() {
    let (base, w) = mock_api(100).await;
    let c = ApiClient::new(&base).unwrap().with_bearer("bbs_shop");
    let g = c
        .shop_order_create(NewOrder {
            lines: vec![OrderLine {
                sku: "bt-100".into(),
            }],
            target: None,
            gift: Some(OrderGift {
                to_character: "Hildegard".into(),
                message: Some("For the forge!".into()),
            }),
            idem_key: new_idem_key(),
        })
        .await
        .unwrap();
    assert_eq!(g["gift"]["toCharacter"], "Hildegard");
    let item = c.shop_wishlist_put("svc-rename", true).await.unwrap();
    assert_eq!(item["notifySale"], true);
    c.shop_wishlist_delete("svc-rename").await.unwrap();
    assert!(w.lock().unwrap().wishlist.is_empty());
    let n = c.shop_notices().await.unwrap();
    assert_eq!(
        (n.unseen, n.items[0].kind.as_str(), n.items[0].id.as_str()),
        (1, "delivered", "100")
    );
    let s = c
        .shop_notices_seen(Some(vec![n.items[0].id.clone()]))
        .await
        .unwrap();
    assert_eq!(s["unseen"], 0);
    let seen = w
        .lock()
        .unwrap()
        .log
        .iter()
        .rfind(|r| r.target == "/v1/shop/notices/seen")
        .unwrap()
        .clone();
    assert_eq!(
        seen.body,
        json!({"ids": [100]}),
        "numeric ids are sent as numbers"
    );
    let co = c.shop_checkout("pack-15", &new_idem_key()).await.unwrap();
    assert!(co.test && co.checkout_url.contains("/v1/shop/mock/checkout/"));
}

#[tokio::test]
async fn signed_out_and_expired_sessions() {
    let (base, _w) = mock_api(10).await;
    let anon = ApiClient::new(&base).unwrap();
    assert!(
        anon.shop_wallet().await.unwrap_err().is_unauthorized(),
        "no request without a session"
    );
    let stale = anon.with_bearer("bbs_revoked");
    let e = stale.shop_notices().await.unwrap_err();
    assert_eq!((e.code.as_str(), e.status), ("unauthorized", Some(401)));
}
