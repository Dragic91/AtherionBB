//! The launcher's shop calls against a REAL bb-api with the shop on and the MOCK payment provider (gated: `BB_SHOP_LIVE=1`,
//! otherwise a SKIP line is printed). Never the owner's live API: a private bb-api on its own port against the disposable
//! schema `bb_shop_test` (`bb-api seed-test`, `POST /__mock/reset`; see docs/evidence/P20-launcher-report.txt for the setup).
//!
//! Env: `BB_SHOP_LIVE_URL` (default http://127.0.0.1:8798/), `BB_SHOP_LIVE_ACCOUNT` / `BB_SHOP_LIVE_PASSWORD` (a seeded test
//! account, e.g. BBPLAYER), `BB_SHOP_LIVE_SAMPLES` (optional: write the raw JSON answers there for the engine-ts
//! normalizer test). The test resets the shop fixtures first and only touches the `*_test` schema behind that API.

use bb_api_client::shop::{self, CatalogQuery, NewOrder, OrderGift, OrderLine};
use bb_api_client::{ApiClient, Password};
use serde_json::{Value, json};

fn env(k: &str) -> String {
    std::env::var(k).unwrap_or_default()
}

#[tokio::test]
async fn shop_against_real_bb_api() {
    if env("BB_SHOP_LIVE") != "1" {
        println!("SKIP shop live tests (BB_SHOP_LIVE != 1)");
        return;
    }
    let base = match env("BB_SHOP_LIVE_URL") {
        s if s.is_empty() => "http://127.0.0.1:8798/".to_string(),
        s => s,
    };
    assert!(
        base.contains("127.0.0.1") && !base.contains(":8095"),
        "never the owner's live API"
    );
    let anon = ApiClient::new(&base).unwrap(); // also installs the rustls crypto provider
    let http = reqwest::Client::builder()
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .unwrap();
    let reset = http
        .post(format!("{}__mock/reset", base))
        .send()
        .await
        .unwrap();
    assert_eq!(
        reset.status().as_u16(),
        204,
        "fixture reset (dev endpoints on a *_test schema)"
    );
    let mut samples = serde_json::Map::new();
    let mut keep = |k: &str, v: &Value| {
        samples.insert(k.into(), v.clone());
    };

    // ---- public reads (no session)
    let cfg = anon.shop_config().await.unwrap();
    assert_eq!(
        (cfg["provider"].as_str(), cfg["test"].as_bool()),
        (Some("mock"), Some(true))
    );
    keep("config", &cfg);
    let cat = anon.shop_catalog(&CatalogQuery::default()).await.unwrap();
    assert!(!cat["offers"].as_array().unwrap().is_empty());
    assert!(
        cat["offers"][0]["owned"].is_null(),
        "anonymous: no owned flag"
    );
    println!(
        "PASS public config + catalog ({} offers on page 1)",
        cat["offers"].as_array().unwrap().len()
    );

    // ---- sign in (the launcher's own login call), then the signed-in reads
    let r = anon
        .login(
            &env("BB_SHOP_LIVE_ACCOUNT"),
            Password::new(env("BB_SHOP_LIVE_PASSWORD")),
            "p20-launcher-test",
            "P20 launcher test",
        )
        .await
        .expect("login with the seeded test account");
    let c = anon.clone().with_bearer(r.session.token.clone());
    let q = CatalogQuery {
        owned: Some(false),
        sort: Some("price_asc".into()),
        min: Some(1),
        max: Some(400),
        ..Default::default()
    };
    let cat = c.shop_catalog(&q).await.unwrap();
    let offers = cat["offers"].as_array().unwrap().clone();
    assert!(
        offers.iter().all(|o| o["owned"] == json!(false)),
        "owned=unowned filter"
    );
    let prices: Vec<i64> = offers
        .iter()
        .filter_map(|o| o["priceDp"].as_i64().or(o["finalPriceDp"].as_i64()))
        .collect();
    assert!(
        prices.windows(2).all(|w| w[0] <= w[1]),
        "price_asc with minDp/maxDp: {prices:?}"
    );
    keep("catalog", &cat);
    println!(
        "PASS signed-in catalog: owned=unowned, price_asc, minDp/maxDp ({} offers)",
        offers.len()
    );
    let sale = c
        .shop_catalog(&CatalogQuery {
            sale: true,
            ..Default::default()
        })
        .await
        .unwrap();
    keep("catalogSale", &sale);

    let pick = offers
        .iter()
        .find(|o| o["purchasable"] == json!(true) && o["kind"] == json!("vanity"))
        .or_else(|| offers.iter().find(|o| o["purchasable"] == json!(true)))
        .expect("a purchasable offer")
        .clone();
    let sku = pick["sku"].as_str().unwrap().to_string();
    let detail = c.shop_offer(&sku).await.unwrap();
    keep("detail", &detail);
    let word = pick["name"]
        .as_str()
        .unwrap()
        .split_whitespace()
        .find(|w| w.len() >= 3)
        .unwrap_or("Reins")
        .to_string();
    let sug = c.shop_suggest(&word).await.unwrap();
    assert!(
        !sug["suggestions"].as_array().unwrap().is_empty(),
        "suggestions for {word}"
    );
    keep("suggest", &sug);
    println!("PASS detail {sku} + suggestions for '{word}'");

    // ---- buy: idempotent, charged once, Undo refunds
    let w0 = c.shop_wallet().await.unwrap()["dp"].as_i64().unwrap();
    let key = shop::new_idem_key();
    let o = NewOrder {
        lines: vec![OrderLine { sku: sku.clone() }],
        target: None,
        gift: None,
        idem_key: key.clone(),
    };
    let first = c.shop_order_create(o.clone()).await.unwrap();
    let again = c.shop_order_create(o).await.unwrap();
    assert_eq!(first["id"], again["id"], "same idemKey = same order");
    let price = first["totalDp"].as_i64().unwrap();
    let w1 = c.shop_wallet().await.unwrap();
    assert_eq!(w1["dp"].as_i64().unwrap(), w0 - price, "charged once");
    keep("order", &first);
    keep("wallet", &w1);
    println!(
        "PASS order {} ({price} DP) idempotent, charged once",
        first["id"]
    );
    let cancelled = c
        .shop_order_cancel(first["id"].as_str().unwrap())
        .await
        .unwrap();
    assert_eq!(cancelled["state"], "cancelled");
    assert_eq!(
        c.shop_wallet().await.unwrap()["dp"].as_i64().unwrap(),
        w0,
        "Undo refunds"
    );
    println!("PASS Undo within the cancel window refunds");
    let orders = c.shop_orders(1).await.unwrap();
    keep("orders", &orders);
    keep("ledger", &c.shop_ledger(1).await.unwrap());

    // ---- gift to an unknown character: the §10.3 / §11 error the UI turns into a sentence
    let e = c
        .shop_order_create(NewOrder {
            lines: vec![OrderLine { sku: sku.clone() }],
            target: None,
            gift: Some(OrderGift {
                to_character: "Nobodyzzq".into(),
                message: Some("hi".into()),
            }),
            idem_key: shop::new_idem_key(),
        })
        .await
        .unwrap_err();
    println!(
        "PASS unknown gift recipient refused: code={} field={:?}",
        e.code, e.field
    );
    assert!(
        e.code == "invalid_input" || e.code == "gift_not_allowed" || e.code == "not_found",
        "{e:?}"
    );

    // ---- wishlist + notices (sale alerts come from wishlisted sale items)
    let on_sale = sale["offers"]
        .as_array()
        .unwrap()
        .iter()
        .find_map(|o| o["sku"].as_str().map(str::to_string));
    let wsku = on_sale.clone().unwrap_or(sku.clone());
    c.shop_wishlist_put(&wsku, true).await.unwrap();
    let wl = c.shop_wishlist().await.unwrap();
    assert!(
        wl["items"]
            .as_array()
            .unwrap()
            .iter()
            .any(|i| i["sku"] == json!(wsku))
    );
    keep("wishlist", &wl);
    let n = c.shop_notices().await.unwrap().normalized();
    keep("notices", &serde_json::to_value(&n).unwrap());
    if on_sale.is_some() {
        assert!(
            n.items
                .iter()
                .any(|x| x.kind == "sale" && x.sku.as_deref() == Some(wsku.as_str())),
            "sale alert for a wishlisted sale item"
        );
    }
    c.shop_notices_seen(None).await.unwrap();
    assert_eq!(
        c.shop_notices().await.unwrap().unseen,
        0,
        "notices/seen {{all:true}}"
    );
    c.shop_wishlist_delete(&wsku).await.unwrap();
    println!(
        "PASS wishlist add/list/remove, sale alert, notices marked seen ({} items)",
        n.items.len()
    );

    // ---- preview in game
    let pv = c.shop_preview(&sku).await;
    println!(
        "INFO preview in game: {:?}",
        pv.as_ref()
            .map(|v| v.to_string())
            .map_err(|e| e.code.clone())
    );

    // ---- points: mock checkout, URL rule, pay, credit
    let packs = c.shop_packs().await.unwrap();
    keep("packs", &packs);
    let co = c
        .shop_checkout("pack-15", &shop::new_idem_key())
        .await
        .unwrap();
    assert!(co.test);
    let api = url::Url::parse(&base).unwrap();
    assert!(
        shop::checkout_url_ok(&co.checkout_url, &api, true),
        "private build opens {}",
        co.checkout_url
    );
    assert!(
        !shop::checkout_url_ok(&co.checkout_url, &api, false),
        "public build refuses the mock page"
    );
    let token = co.checkout_url.rsplit('/').next().unwrap();
    let pay = http
        .post(format!("{base}v1/shop/mock/checkout/{token}/pay"))
        .send()
        .await
        .unwrap();
    assert!(
        pay.status().is_success() || pay.status().is_redirection(),
        "mock pay: {}",
        pay.status()
    );
    let p = c.shop_payment(&co.payment_id).await.unwrap();
    assert_eq!(p["state"], "succeeded");
    keep("payment", &p);
    keep("payments", &c.shop_payments(1).await.unwrap());
    let w2 = c.shop_wallet().await.unwrap()["dp"].as_i64().unwrap();
    assert_eq!(w2, w0 + 15 + 3, "15 DP + 3 bonus credited once");
    println!(
        "PASS mock checkout ({}) → paid → +18 DP; URL rule private ok / public refused",
        co.checkout_url
    );

    if let Ok(path) = std::env::var("BB_SHOP_LIVE_SAMPLES") {
        std::fs::write(
            &path,
            serde_json::to_vec_pretty(&Value::Object(samples)).unwrap(),
        )
        .unwrap();
        println!("INFO samples written to {path}");
    }
}
