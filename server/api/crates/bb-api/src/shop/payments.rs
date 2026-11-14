//! Point packs and payments (spec §5.2, §9.1, §9.4): pack list with live bonus tiers and promotions, checkout through
//! the active provider, payment history/receipts, and the webhook state machine that credits DP exactly once
//! (idempotent on `(provider, event_id)` and on the payment state) and reverses it on refund/chargeback.

use super::orders::{place_order, CreateBody, Ctx, LineReq};
use super::pricing::{self, Promo};
use super::provider::{CheckoutRequest, MockProvider, WebhookEvent, MOCK_SIG_HEADER};
use super::wallet::{credit_dp, lock_wallet, notice_tx, set_locked};
use super::{actor, audit_tx, err, require_enabled, require_not_banned, ulid, valid_idem, OptAuth};
use crate::auth::{audit, AnyAuth};
use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::extract::{ClientIp, JsonBody};
use crate::security::{ct_eq, iso, now, sha256_hex};
use crate::AppState;
use axum::body::Bytes;
use axum::extract::{Path, Query, State};
use axum::http::{HeaderMap, HeaderValue, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::Json;
use serde::Deserialize;
use serde_json::{json, Value};

pub struct Pack {
    pub sku: String,
    pub dp: i64,
    pub bonus: i64,
    pub price_minor: i64,
    pub currency: String,
    pub evidence: String,
}

pub async fn load_packs(st: &AppState, only_enabled: bool) -> ApiResult<Vec<Pack>> {
    let rows = sqlx::query(
        &st.db
            .sql("SELECT sku, dp, bonus_dp, price_minor, currency, evidence, enabled FROM {world}.shop_pack ORDER BY price_minor, id"),
    )
    .fetch_all(&st.db.pool)
    .await?;
    Ok(rows
        .iter()
        .filter(|r| !only_enabled || r.i("enabled") != 0)
        .map(|r| Pack {
            sku: r.s("sku"),
            dp: r.i("dp"),
            bonus: r.i("bonus_dp"),
            price_minor: r.i("price_minor"),
            currency: r.s("currency"),
            evidence: r.s("evidence"),
        })
        .collect())
}

pub async fn load_promos(st: &AppState) -> ApiResult<Vec<(Promo, Value)>> {
    let rows = sqlx::query(&st.db.sql(
        "SELECT id, kind, value, gift_sku, threshold_minor, CAST(UNIX_TIMESTAMP(starts_at) AS SIGNED) AS s, CAST(UNIX_TIMESTAMP(ends_at) AS SIGNED) AS e, enabled, label, evidence \
         FROM {world}.shop_promo ORDER BY id",
    ))
    .fetch_all(&st.db.pool)
    .await?;
    Ok(rows
        .iter()
        .map(|r| {
            let p = Promo {
                id: r.i("id"),
                kind: r.s("kind"),
                value: r.i("value"),
                gift_sku: r.os("gift_sku"),
                threshold_minor: r.oi("threshold_minor"),
                starts_at: r.oi("s"),
                ends_at: r.oi("e"),
                enabled: r.i("enabled") != 0,
            };
            let meta = json!({"label": r.os("label"), "evidence": r.os("evidence")});
            (p, meta)
        })
        .collect())
}

fn promo_json(p: &Promo, meta: &Value, gift_name: Option<String>) -> Value {
    json!({"id": p.id, "kind": p.kind, "value": p.value, "giftSku": p.gift_sku, "giftName": gift_name, "thresholdMinor": p.threshold_minor,
           "startsAt": p.starts_at.map(iso), "endsAt": p.ends_at.map(iso), "enabled": p.enabled, "label": meta["label"], "evidence": meta["evidence"]})
}

/// GET /v1/shop/packs — public: point packs (+ live bonus), active promotions, test flag.
pub async fn packs(State(st): State<AppState>) -> ApiResult<Response> {
    require_enabled(&st)?;
    let t = now();
    let promos = load_promos(&st).await?;
    let active: Vec<Promo> = promos.iter().filter(|(p, _)| p.active(t)).map(|(p, _)| p.clone()).collect();
    let cat = super::catalog::snapshot(&st).await?;
    let packs: Vec<Value> = load_packs(&st, true)
        .await?
        .iter()
        .map(|p| {
            let c = pricing::credit(p.dp, p.bonus, p.price_minor, &active, t);
            json!({"sku": p.sku, "dp": p.dp, "bonusDp": p.bonus, "promoDp": c.promo, "totalDp": c.total(), "priceMinor": p.price_minor, "currency": p.currency,
                   "evidence": p.evidence, "inferred": p.evidence.starts_with("inferred"), "gifts": c.gifts})
        })
        .collect();
    let provider = st.shop.provider.as_ref();
    let pay = &st.cfg.shop.payments;
    let mut r = Json(json!({
        "test": provider.is_some_and(|p| p.is_test()),
        "provider": provider.map_or("none", |p| p.id()),
        "paymentsAvailable": provider.is_some(),
        "currency": pay.currency,
        "packs": packs,
        "promos": promos.iter().filter(|(p, _)| p.active(t)).map(|(p, m)| promo_json(p, m, p.gift_sku.as_deref().and_then(|g| cat.offer(g)).map(|o| o.name.clone()))).collect::<Vec<_>>(),
        "custom": (pay.custom_min > 0).then(|| json!({"min": pay.custom_min, "max": pay.custom_max, "dpPerUnit": 1})),
        "bonusTiers": pricing::BONUS_TIERS.iter().map(|(a, b)| json!({"min": a, "bonusDp": b})).collect::<Vec<_>>(),
    }))
    .into_response();
    r.headers_mut().insert(axum::http::header::CACHE_CONTROL, HeaderValue::from_static("public, max-age=30"));
    Ok(r)
}

/// DP and bonus a payment buys: the pack row if it still has the paid price, else 1 DP per currency unit + live tier.
pub async fn payment_amounts(st: &AppState, pack_sku: &str, amount_minor: i64) -> ApiResult<(i64, i64)> {
    if pack_sku != "custom" {
        if let Some(p) = load_packs(st, false).await?.into_iter().find(|p| p.sku == pack_sku && p.price_minor == amount_minor) {
            return Ok((p.dp, p.bonus));
        }
    }
    let units = amount_minor / 100;
    Ok((units, pricing::tier_bonus(units)))
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct CheckoutBody {
    pack_sku: Option<String>,
    /// Free amount in whole currency units (§5.2).
    custom_amount: Option<i64>,
    idem_key: Option<String>,
}

/// POST /v1/shop/checkout {packSku | customAmount, idemKey} → {paymentId, checkoutUrl, …}
pub async fn checkout(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, JsonBody(b): JsonBody<CheckoutBody>) -> ApiResult<Response> {
    require_enabled(&st)?;
    let provider = st.shop.provider.clone().ok_or_else(|| err("payments_unavailable", "Payments are not available"))?;
    let idem = b.idem_key.unwrap_or_default();
    if !valid_idem(&idem) {
        return Err(ApiError::invalid("idemKey", "idemKey must be 8-64 characters (a UUID)"));
    }
    // idempotent replay: same payment, a fresh checkout URL while it is still open
    if let Some(k) = sqlx::query(&st.db.sql("SELECT payment_id FROM {web}.shop_checkout_key WHERE account_id = ? AND idem_key = ?"))
        .bind(s.account_id)
        .bind(&idem)
        .fetch_optional(&st.db.pool)
        .await?
    {
        let pid = k.s("payment_id");
        let p = payment_row(&st, &pid).await?.ok_or_else(ApiError::not_found)?;
        let url = match provider.resume_checkout(&p.s("provider_payment_id")).await {
            Ok(Some(sess)) => Some(sess.url),
            Ok(None) => None,
            Err(e) => return Err(ApiError::internal("checkout resume", e)),
        };
        let mut j = payment_json(&st, &p).await?;
        j["paymentId"] = json!(pid);
        j["checkoutUrl"] = json!(url);
        j["replay"] = json!(true);
        return Ok(Json(j).into_response());
    }
    require_not_banned(&st, s.account_id).await?;
    super::limit(&st, &format!("shop-checkout:{}", s.account_id), st.cfg.shop.limits.checkout_per_hour, 3600)?;
    let pay = &st.cfg.shop.payments;
    let (pack_sku, label, amount_minor, currency, dp, bonus) = match (b.pack_sku.as_deref(), b.custom_amount) {
        (Some(sku), None) => {
            let p = load_packs(&st, true)
                .await?
                .into_iter()
                .find(|p| p.sku == sku)
                .ok_or_else(|| err("not_sold", "No such point pack"))?;
            (
                p.sku.clone(),
                format!("{} Donation Points", p.dp + p.bonus),
                p.price_minor,
                p.currency.clone(),
                p.dp,
                p.bonus,
            )
        }
        (None, Some(units)) if pay.custom_min > 0 && (pay.custom_min..=pay.custom_max).contains(&units) => {
            let bonus = pricing::tier_bonus(units);
            (
                "custom".to_string(),
                format!("{} Donation Points", units + bonus),
                units * 100,
                pay.currency.clone(),
                units,
                bonus,
            )
        }
        (None, Some(_)) => {
            return Err(ApiError::invalid(
                "customAmount",
                format!("Pick a whole amount from {} to {}", pay.custom_min, pay.custom_max),
            ))
        }
        _ => return Err(ApiError::invalid("packSku", "Pick a point pack")),
    };
    let payment_id = ulid::new();
    let req = CheckoutRequest {
        payment_id: payment_id.clone(),
        account_id: s.account_id,
        pack_sku: pack_sku.clone(),
        label,
        amount_minor,
        currency: currency.clone(),
        dp,
        bonus_dp: bonus,
        return_url: return_url(&st, &payment_id),
    };
    let sess = provider.create_checkout(&req).await.map_err(|e| ApiError::internal("checkout", e))?;
    let mut tx = st.db.pool.begin().await?;
    sqlx::query(&st.db.sql(
        "INSERT INTO {auth}.shop_payment (id, account_id, provider, provider_payment_id, pack_sku, amount_minor, currency, state, test) VALUES (?, ?, ?, ?, ?, ?, ?, 'created', ?)",
    ))
    .bind(&payment_id)
    .bind(s.account_id)
    .bind(provider.id())
    .bind(&sess.provider_payment_id)
    .bind(&pack_sku)
    .bind(amount_minor)
    .bind(&currency)
    .bind(provider.is_test())
    .execute(&mut *tx)
    .await?;
    let ins = sqlx::query(
        &st.db
            .sql("INSERT INTO {web}.shop_checkout_key (account_id, idem_key, payment_id, created_at) VALUES (?, ?, ?, ?)"),
    )
    .bind(s.account_id)
    .bind(&idem)
    .bind(&payment_id)
    .bind(now())
    .execute(&mut *tx)
    .await;
    if let Err(e) = ins {
        if crate::db::is_duplicate(&e) {
            return Err(err("conflict", "This checkout is already being created; retry"));
        }
        return Err(e.into());
    }
    audit_tx(
        &mut tx,
        &st,
        Some(s.account_id),
        "player",
        "payment.checkout",
        None,
        json!({"paymentId": payment_id, "pack": pack_sku, "amountMinor": amount_minor, "provider": provider.id(), "test": provider.is_test()}),
    )
    .await?;
    tx.commit().await?;
    audit(&st, Some(s.account_id), "shop.checkout", ip, Some(&format!("{payment_id} {pack_sku} {amount_minor}"))).await;
    Ok((
        StatusCode::CREATED,
        Json(
            json!({"paymentId": payment_id, "checkoutUrl": sess.url, "expiresAt": iso(sess.expires_at), "test": provider.is_test(), "provider": provider.id(),
                    "packSku": pack_sku, "amountMinor": amount_minor, "currency": currency, "dp": dp, "bonusDp": bonus}),
        ),
    )
        .into_response())
}

const PAYMENT_SELECT: &str = "SELECT id, account_id, provider, provider_payment_id, pack_sku, amount_minor, currency, state, test, \
     CAST(UNIX_TIMESTAMP(created_at) AS SIGNED) AS created, CAST(UNIX_TIMESTAMP(updated_at) AS SIGNED) AS updated FROM {auth}.shop_payment";

pub async fn payment_row(st: &AppState, id: &str) -> ApiResult<Option<sqlx::mysql::MySqlRow>> {
    Ok(sqlx::query(&st.db.sql(&format!("{PAYMENT_SELECT} WHERE id = ?")))
        .bind(id)
        .fetch_optional(&st.db.pool)
        .await?)
}

pub async fn payment_json(st: &AppState, r: &sqlx::mysql::MySqlRow) -> ApiResult<Value> {
    let id = r.s("id");
    let rows = sqlx::query(
        &st.db
            .sql("SELECT reason, CAST(SUM(delta) AS SIGNED) AS d FROM {auth}.shop_ledger WHERE payment_id = ? GROUP BY reason"),
    )
    .bind(&id)
    .fetch_all(&st.db.pool)
    .await?;
    let sum = |reason: &str| rows.iter().find(|x| x.s("reason") == reason).map_or(0, |x| x.i("d"));
    let (dp, bonus) = payment_amounts(st, &r.s("pack_sku"), r.i("amount_minor")).await?;
    Ok(json!({
        "id": id, "provider": r.s("provider"), "packSku": r.s("pack_sku"), "amountMinor": r.i("amount_minor"), "currency": r.s("currency"),
        "state": r.s("state"), "test": r.i("test") != 0, "createdAt": iso(r.i("created")), "updatedAt": iso(r.i("updated")),
        "dp": dp, "bonusDp": bonus,
        "credited": {"payment": sum("payment"), "bonus": sum("pack_bonus"), "promo": sum("promo"), "refunded": -sum("refund"), "chargedBack": -sum("chargeback")},
    }))
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct PageQuery {
    page: Option<u32>,
}

/// GET /v1/shop/payments?page=
pub async fn list(State(st): State<AppState>, AnyAuth(s): AnyAuth, Query(q): Query<PageQuery>) -> ApiResult<Response> {
    require_enabled(&st)?;
    let page = q.page.unwrap_or(1).clamp(1, 500);
    let rows = sqlx::query(&st.db.sql(&format!("{PAYMENT_SELECT} WHERE account_id = ? ORDER BY id DESC LIMIT 21 OFFSET ?")))
        .bind(s.account_id)
        .bind((page - 1) * 20)
        .fetch_all(&st.db.pool)
        .await?;
    let mut items = vec![];
    for r in rows.iter().take(20) {
        items.push(payment_json(&st, r).await?);
    }
    Ok(Json(json!({"page": page, "hasMore": rows.len() > 20, "items": items, "test": st.shop.provider.as_ref().is_some_and(|p| p.is_test())})).into_response())
}

/// The website receipt page for a payment, with its signed receipt token (providers return the buyer here).
pub fn return_url(st: &AppState, payment_id: &str) -> String {
    format!("{}/shop/checkout/return/?payment={}&r={}", st.cfg.shop_web_url(), payment_id, st.keys.receipt_token(payment_id))
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct ReceiptQuery {
    r: Option<String>,
}

/// GET /v1/shop/payments/{id}[?r=] — the checkout return page polls this (it never credits, §9.1 step 3).
/// The owner's session sees everything incl. the wallet. A valid receipt token `r` (from the return URL) shows the
/// payment's status to any browser (another website login, or none: launcher purchases), never the wallet.
pub async fn get_one(State(st): State<AppState>, OptAuth(s): OptAuth, Path(id): Path<String>, Query(q): Query<ReceiptQuery>) -> ApiResult<Response> {
    require_enabled(&st)?;
    if !ulid::valid(&id) {
        return Err(ApiError::not_found());
    }
    let r = payment_row(&st, &id).await?.ok_or_else(ApiError::not_found)?;
    let owner = r.i("account_id") as u32;
    if s.as_ref().map(|s| s.account_id) != Some(owner) {
        let ok = q.r.as_deref().is_some_and(|t| ct_eq(t.as_bytes(), st.keys.receipt_token(&id).as_bytes()));
        if !ok {
            return Err(if s.is_none() && q.r.is_none() { ApiError::unauthorized() } else { ApiError::not_found() });
        }
        let mut j = payment_json(&st, &r).await?;
        j["walletDp"] = Value::Null;
        j["otherAccount"] = json!(true);
        j["signedIn"] = json!(s.is_some());
        return Ok(Json(j).into_response());
    }
    let mut j = payment_json(&st, &r).await?;
    let w = sqlx::query(&st.db.sql("SELECT dp FROM {auth}.shop_wallet WHERE account_id = ?"))
        .bind(owner)
        .fetch_optional(&st.db.pool)
        .await?;
    j["walletDp"] = json!(w.map_or(0, |w| w.i("dp")));
    Ok(Json(j).into_response())
}

/// POST /v1/shop/payments/webhook/{provider} — raw body, provider signature, no session/CSRF.
pub async fn webhook(State(st): State<AppState>, Path(provider): Path<String>, headers: HeaderMap, body: Bytes) -> ApiResult<Response> {
    let out = handle_webhook(&st, &provider, &headers, &body).await?;
    Ok(Json(out).into_response())
}

/// The one webhook path (real route and the mock's self-webhooks both come through here).
pub async fn handle_webhook(st: &AppState, provider_id: &str, headers: &HeaderMap, body: &[u8]) -> ApiResult<Value> {
    let p = st.shop.provider.clone().filter(|p| p.id() == provider_id).ok_or_else(ApiError::not_found)?;
    let ev = p.verify_webhook(headers, body).map_err(|e| {
        tracing::warn!(provider = provider_id, error = %e, "shop webhook refused");
        err("invalid_signature", "Webhook signature invalid")
    })?;
    let (event_id, ppid) = ev.ids();
    let mut tx = st.db.pool.begin().await?;
    let ins = sqlx::query(
        &st.db
            .sql("INSERT INTO {auth}.shop_payment_event (provider, event_id, payment_id, type, payload_sha256) VALUES (?, ?, NULL, ?, ?)"),
    )
    .bind(provider_id)
    .bind(event_id)
    .bind(ev.kind())
    .bind(sha256_hex(body))
    .execute(&mut *tx)
    .await;
    if let Err(e) = ins {
        if crate::db::is_duplicate(&e) {
            return Ok(json!({"ok": true, "duplicate": true}));
        }
        return Err(e.into());
    }
    let pay = sqlx::query(
        &st.db
            .sql("SELECT id, account_id, pack_sku, amount_minor, state, test FROM {auth}.shop_payment WHERE provider = ? AND provider_payment_id = ? FOR UPDATE"),
    )
    .bind(provider_id)
    .bind(ppid)
    .fetch_optional(&mut *tx)
    .await?;
    let Some(pay) = pay else {
        tx.commit().await?;
        tracing::warn!(provider = provider_id, "shop webhook for an unknown payment (recorded, ignored)");
        return Ok(json!({"ok": true, "ignored": "unknown payment"}));
    };
    let (pid, account, state, test) = (pay.s("id"), pay.i("account_id") as u32, pay.s("state"), pay.i("test") != 0);
    sqlx::query(&st.db.sql("UPDATE {auth}.shop_payment_event SET payment_id = ? WHERE provider = ? AND event_id = ?"))
        .bind(&pid)
        .bind(provider_id)
        .bind(event_id)
        .execute(&mut *tx)
        .await?;
    let actor = format!("provider:{provider_id}");
    let note = |what: &str| if test { format!("test: {what}") } else { what.to_string() };
    let mut gifts: Vec<String> = vec![];
    let new_state: Option<&'static str> = match &ev {
        WebhookEvent::Pending { .. } if state == "created" => Some("pending"),
        WebhookEvent::Failed { .. } if matches!(state.as_str(), "created" | "pending") => Some("failed"),
        WebhookEvent::Cancelled { .. } if matches!(state.as_str(), "created" | "pending") => Some("cancelled"),
        WebhookEvent::Succeeded { .. } if matches!(state.as_str(), "created" | "pending" | "failed" | "cancelled") => {
            let (dp, bonus) = payment_amounts(st, &pay.s("pack_sku"), pay.i("amount_minor")).await?;
            let promos: Vec<Promo> = load_promos(st).await?.into_iter().map(|(p, _)| p).collect();
            let c = pricing::credit(dp, bonus, pay.i("amount_minor"), &promos, now());
            let mut w = lock_wallet(&mut tx, st, account).await?;
            credit_dp(
                &mut tx,
                st,
                account,
                &mut w,
                c.dp,
                false,
                "payment",
                None,
                Some(&pid),
                &actor,
                Some(&note(&format!("pack {}", pay.s("pack_sku")))),
            )
            .await?;
            credit_dp(
                &mut tx,
                st,
                account,
                &mut w,
                c.bonus,
                false,
                "pack_bonus",
                None,
                Some(&pid),
                &actor,
                Some(&note("pack bonus")),
            )
            .await?;
            credit_dp(&mut tx, st, account, &mut w, c.promo, true, "promo", None, Some(&pid), &actor, Some(&note("promotion"))).await?;
            notice_tx(&mut tx, st, account, "balance", None, None).await?;
            gifts = c.gifts.clone();
            audit_tx(
                &mut tx,
                st,
                None,
                "provider",
                "payment.succeeded",
                None,
                json!({"paymentId": pid, "dp": c.dp, "bonus": c.bonus, "promo": c.promo, "gifts": c.gifts, "test": test}),
            )
            .await?;
            Some("succeeded")
        }
        WebhookEvent::Refunded { amount_minor, .. } if matches!(state.as_str(), "succeeded" | "refunded") => {
            let (credited, reversed) = credited(&mut tx, st, &pid).await?;
            let paid = pay.i("amount_minor").max(1);
            let want = ((credited * amount_minor + paid - 1) / paid).min(credited - reversed).max(0);
            let mut w = lock_wallet(&mut tx, st, account).await?;
            let take = want.min(w.dp.max(0));
            credit_dp(
                &mut tx,
                st,
                account,
                &mut w,
                -take,
                false,
                "refund",
                None,
                Some(&pid),
                &actor,
                Some(&note(&format!("payment refund {amount_minor}/{paid} (bonus first)"))),
            )
            .await?;
            if take < want {
                set_locked(&mut tx, st, account, true).await?;
                tracing::warn!(payment = %pid, account, short = want - take, "shop: refund larger than the balance; wallet locked for a GM");
            }
            notice_tx(&mut tx, st, account, "refund", None, None).await?;
            audit_tx(
                &mut tx,
                st,
                None,
                "provider",
                "payment.refunded",
                None,
                json!({"paymentId": pid, "amountMinor": amount_minor, "dp": take, "short": want - take}),
            )
            .await?;
            Some("refunded")
        }
        WebhookEvent::ChargedBack { .. } if matches!(state.as_str(), "succeeded" | "refunded") => {
            let (credited, reversed) = credited(&mut tx, st, &pid).await?;
            let mut w = lock_wallet(&mut tx, st, account).await?;
            // the only path that may take the balance below zero (§8.6)
            credit_dp(
                &mut tx,
                st,
                account,
                &mut w,
                -(credited - reversed).max(0),
                false,
                "chargeback",
                None,
                Some(&pid),
                &actor,
                Some(&note("chargeback")),
            )
            .await?;
            set_locked(&mut tx, st, account, true).await?;
            audit_tx(
                &mut tx,
                st,
                None,
                "provider",
                "payment.charged_back",
                None,
                json!({"paymentId": pid, "dp": credited - reversed, "walletLocked": true}),
            )
            .await?;
            tracing::warn!(payment = %pid, account, "shop: CHARGEBACK — wallet locked, GM review needed");
            Some("charged_back")
        }
        _ => None,
    };
    if let Some(ns) = new_state {
        sqlx::query(&st.db.sql("UPDATE {auth}.shop_payment SET state = ? WHERE id = ?"))
            .bind(ns)
            .bind(&pid)
            .execute(&mut *tx)
            .await?;
    }
    tx.commit().await?;
    // spend-threshold gifts (§5.2): free orders, delivered by the worldserver like any order
    for g in gifts {
        let ctx = Ctx {
            account_id: account,
            actor: actor.clone(),
            actor_kind: "api",
            surface: "gm",
            free: true,
        };
        let b = CreateBody {
            lines: vec![LineReq { sku: g.clone(), currency: None }],
            target: None,
            gift: None,
            idem_key: Some(format!("pg-{pid}-{}", &sha256_hex(g.as_bytes())[..8])),
        };
        if let Err(e) = place_order(st, &ctx, &b).await {
            tracing::warn!(payment = %pid, gift = %g, error = %e.message, "shop: promo gift not granted");
        }
    }
    Ok(json!({"ok": true, "paymentId": pid, "from": state, "to": new_state.unwrap_or(&state), "event": ev.kind()}))
}

/// (DP credited by a payment, DP already reversed by refunds/chargebacks)
async fn credited(tx: &mut super::wallet::Tx<'_>, st: &AppState, pid: &str) -> ApiResult<(i64, i64)> {
    let r = sqlx::query(&st.db.sql(
        "SELECT CAST(COALESCE(SUM(CASE WHEN reason IN ('payment', 'pack_bonus', 'promo') THEN delta END), 0) AS SIGNED) AS c, \
         CAST(COALESCE(-SUM(CASE WHEN reason IN ('refund', 'chargeback') THEN delta END), 0) AS SIGNED) AS r FROM {auth}.shop_ledger WHERE payment_id = ?",
    ))
    .bind(pid)
    .fetch_one(&mut **tx)
    .await?;
    Ok((r.i("c"), r.i("r")))
}

/// Mock only: build, sign and deliver a webhook to ourselves through the normal verify path (spec §9.3).
pub async fn mock_emit(st: &AppState, kind: &str, provider_payment_id: &str, amount_minor: i64) -> ApiResult<Value> {
    let key = st.shop.mock_key.ok_or_else(ApiError::not_found)?;
    let mut ev = [0u8; 12];
    rand::RngCore::fill_bytes(&mut rand::rngs::OsRng, &mut ev);
    let body = json!({"id": format!("evt_{}", hex::encode(ev)), "type": format!("payment.{kind}"), "providerPaymentId": provider_payment_id, "amountMinor": amount_minor, "created": now()}).to_string();
    let mut h = HeaderMap::new();
    h.insert(
        MOCK_SIG_HEADER,
        HeaderValue::from_str(&MockProvider::sign(&key, now(), body.as_bytes())).map_err(|e| ApiError::internal("mock sign", e))?,
    );
    let out = handle_webhook(st, "mock", &h, body.as_bytes()).await?;
    // keep the mock's own session state in step (its fetch_status/refund read it)
    if let Some(to) = out["to"].as_str() {
        let s = if matches!(to, "created") { "open" } else { to };
        sqlx::query(&st.db.sql("UPDATE {web}.shop_mock_session SET state = ? WHERE provider_payment_id = ?"))
            .bind(s)
            .bind(provider_payment_id)
            .execute(&st.db.pool)
            .await?;
    }
    Ok(out)
}

/// Staff money refund (§9.4): ask the provider, the provider's webhook reverses the credit.
pub async fn provider_refund(st: &AppState, payment_id: &str, amount_minor: Option<i64>, reason: &str, staff: &crate::auth::Session) -> ApiResult<Value> {
    let p = st.shop.provider.clone().ok_or_else(|| err("payments_unavailable", "Payments are not available"))?;
    let r = payment_row(st, payment_id).await?.ok_or_else(ApiError::not_found)?;
    if !matches!(r.s("state").as_str(), "succeeded" | "refunded") {
        return Err(err("not_eligible", "Only succeeded payments can be refunded"));
    }
    let amount = amount_minor.unwrap_or(r.i("amount_minor")).clamp(1, r.i("amount_minor"));
    let ack = p.refund(&r.s("provider_payment_id"), amount, reason).await.map_err(|e| err("not_eligible", e))?;
    let mut tx = st.db.pool.begin().await?;
    audit_tx(
        &mut tx,
        st,
        Some(staff.account_id),
        "gm",
        "payment.refund_requested",
        None,
        json!({"paymentId": payment_id, "amountMinor": amount, "reason": reason, "refundId": ack.provider_refund_id, "actor": actor(staff)}),
    )
    .await?;
    tx.commit().await?;
    // the mock answers with its signed webhook right away; a real provider calls our webhook route later
    if p.id() == "mock" {
        return mock_emit(st, "refunded", &r.s("provider_payment_id"), amount).await;
    }
    Ok(json!({"ok": true, "refundId": ack.provider_refund_id, "pending": true}))
}
