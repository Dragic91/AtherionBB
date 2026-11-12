//! Wallet + append-only ledger (spec §4.4, §5, §8.1 step 3-4, §8.6), wishlist with sale alerts (§13.5 #5), notices
//! (§8.4) and the self-set monthly spending limit (§13.5 #20). Every balance change is one `shop_ledger` row written in
//! the same transaction as the `shop_wallet` update; the wallet row is a cached sum the integrity job re-derives.

use super::catalog::{snapshot, viewer};
use super::{err, require_enabled};
use crate::auth::{audit, AnyAuth};
use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::extract::{ClientIp, JsonBody};
use crate::security::{iso, now};
use crate::AppState;
use axum::extract::{Path, Query, State};
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use axum::Json;
use serde::Deserialize;
use serde_json::{json, Value};
use sqlx::{MySql, Transaction};

pub type Tx<'a> = Transaction<'a, MySql>;

pub struct LedgerRow<'a> {
    pub account_id: u32,
    pub currency: &'a str,
    pub delta: i64,
    pub balance_after: i64,
    pub reason: &'a str,
    pub order_id: Option<&'a str>,
    pub payment_id: Option<&'a str>,
    pub actor: &'a str,
    pub note: Option<&'a str>,
}

pub async fn ledger_tx(tx: &mut Tx<'_>, st: &AppState, r: LedgerRow<'_>) -> ApiResult<()> {
    sqlx::query(
        &st.db
            .sql("INSERT INTO {auth}.shop_ledger (account_id, currency, delta, balance_after, reason, order_id, payment_id, actor, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"),
    )
    .bind(r.account_id)
    .bind(r.currency)
    .bind(r.delta)
    .bind(r.balance_after)
    .bind(r.reason)
    .bind(r.order_id)
    .bind(r.payment_id)
    .bind(r.actor)
    .bind(r.note.map(|n| n.chars().take(255).collect::<String>()))
    .execute(&mut **tx)
    .await?;
    Ok(())
}

pub struct WalletRow {
    pub dp: i64,
    pub vp: i64,
    pub promo_dp: i64,
    pub locked: bool,
}

/// Lock (create if missing) the account's wallet row for the rest of the transaction.
pub async fn lock_wallet(tx: &mut Tx<'_>, st: &AppState, account_id: u32) -> ApiResult<WalletRow> {
    sqlx::query(
        &st.db
            .sql("INSERT IGNORE INTO {auth}.shop_wallet (account_id, dp, vp, promo_dp, locked, version) VALUES (?, 0, 0, 0, 0, 0)"),
    )
    .bind(account_id)
    .execute(&mut **tx)
    .await?;
    let r = sqlx::query(&st.db.sql("SELECT dp, vp, promo_dp, locked FROM {auth}.shop_wallet WHERE account_id = ? FOR UPDATE"))
        .bind(account_id)
        .fetch_one(&mut **tx)
        .await?;
    Ok(WalletRow {
        dp: r.i("dp"),
        vp: r.i("vp"),
        promo_dp: r.i("promo_dp"),
        locked: r.i("locked") != 0,
    })
}

/// Credit DP (and the promotional part of it) to a locked wallet row; returns the new DP balance.
#[allow(clippy::too_many_arguments)]
pub async fn credit_dp(
    tx: &mut Tx<'_>,
    st: &AppState,
    account_id: u32,
    w: &mut WalletRow,
    delta: i64,
    promo: bool,
    reason: &str,
    order_id: Option<&str>,
    payment_id: Option<&str>,
    actor: &str,
    note: Option<&str>,
) -> ApiResult<i64> {
    if delta == 0 {
        return Ok(w.dp);
    }
    w.dp += delta;
    if promo && delta > 0 {
        w.promo_dp += delta;
    }
    w.promo_dp = w.promo_dp.min(w.dp.max(0));
    sqlx::query(&st.db.sql("UPDATE {auth}.shop_wallet SET dp = ?, promo_dp = ?, version = version + 1 WHERE account_id = ?"))
        .bind(w.dp)
        .bind(w.promo_dp)
        .bind(account_id)
        .execute(&mut **tx)
        .await?;
    ledger_tx(
        tx,
        st,
        LedgerRow {
            account_id,
            currency: "DP",
            delta,
            balance_after: w.dp,
            reason,
            order_id,
            payment_id,
            actor,
            note,
        },
    )
    .await?;
    Ok(w.dp)
}

#[allow(clippy::too_many_arguments)]
pub async fn credit_vp(
    tx: &mut Tx<'_>,
    st: &AppState,
    account_id: u32,
    w: &mut WalletRow,
    delta: i64,
    reason: &str,
    order_id: Option<&str>,
    actor: &str,
    note: Option<&str>,
) -> ApiResult<()> {
    if delta == 0 {
        return Ok(());
    }
    w.vp = (w.vp + delta).max(0);
    sqlx::query(&st.db.sql("UPDATE {auth}.shop_wallet SET vp = ?, version = version + 1 WHERE account_id = ?"))
        .bind(w.vp)
        .bind(account_id)
        .execute(&mut **tx)
        .await?;
    ledger_tx(
        tx,
        st,
        LedgerRow {
            account_id,
            currency: "VP",
            delta,
            balance_after: w.vp,
            reason,
            order_id,
            payment_id: None,
            actor,
            note,
        },
    )
    .await
}

pub async fn set_locked(tx: &mut Tx<'_>, st: &AppState, account_id: u32, locked: bool) -> ApiResult<()> {
    sqlx::query(&st.db.sql("UPDATE {auth}.shop_wallet SET locked = ?, version = version + 1 WHERE account_id = ?"))
        .bind(locked)
        .bind(account_id)
        .execute(&mut **tx)
        .await?;
    Ok(())
}

pub async fn notice_tx(tx: &mut Tx<'_>, st: &AppState, account_id: u32, kind: &str, order_id: Option<&str>, sku: Option<&str>) -> ApiResult<()> {
    sqlx::query(&st.db.sql("INSERT INTO {auth}.shop_notice (account_id, kind, order_id, sku) VALUES (?, ?, ?, ?)"))
        .bind(account_id)
        .bind(kind)
        .bind(order_id)
        .bind(sku)
        .execute(&mut **tx)
        .await?;
    Ok(())
}

/// DP spent this calendar month (UTC): purchases + gifts minus refunds of those orders.
pub async fn spent_this_month(st: &AppState, account_id: u32) -> ApiResult<i64> {
    let r = sqlx::query(&st.db.sql(
        "SELECT CAST(COALESCE(-SUM(delta), 0) AS SIGNED) AS s FROM {auth}.shop_ledger WHERE account_id = ? AND currency = 'DP' \
         AND created_at >= DATE_FORMAT(UTC_TIMESTAMP(), '%Y-%m-01') AND (reason IN ('purchase', 'gift_sent') OR (reason = 'refund' AND order_id IS NOT NULL))",
    ))
    .bind(account_id)
    .fetch_one(&st.db.pool)
    .await?;
    Ok(r.i("s").max(0))
}

pub async fn monthly_limit(st: &AppState, account_id: u32) -> ApiResult<Option<i64>> {
    Ok(sqlx::query(&st.db.sql("SELECT monthly_limit_dp FROM {web}.shop_pref WHERE account_id = ?"))
        .bind(account_id)
        .fetch_optional(&st.db.pool)
        .await?
        .and_then(|r| r.oi("monthly_limit_dp")))
}

/// GET /v1/shop/wallet → {dp, vp, promoDp, locked, pending, spentThisMonth, monthlyLimit, test}
pub async fn wallet(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    require_enabled(&st)?;
    let w = sqlx::query(&st.db.sql("SELECT dp, vp, promo_dp, locked FROM {auth}.shop_wallet WHERE account_id = ?"))
        .bind(s.account_id)
        .fetch_optional(&st.db.pool)
        .await?;
    let pending = sqlx::query(
        &st.db
            .sql("SELECT COUNT(*) AS n FROM {auth}.shop_order WHERE account_id = ? AND state IN ('paid', 'delivering')"),
    )
    .bind(s.account_id)
    .fetch_one(&st.db.pool)
    .await?
    .i("n");
    let unseen = sqlx::query(&st.db.sql("SELECT COUNT(*) AS n FROM {auth}.shop_notice WHERE account_id = ? AND seen_at IS NULL"))
        .bind(s.account_id)
        .fetch_one(&st.db.pool)
        .await?
        .i("n");
    let (dp, vp, promo, locked) = w.map_or((0, 0, 0, false), |r| (r.i("dp"), r.i("vp"), r.i("promo_dp"), r.i("locked") != 0));
    Ok(Json(json!({
        "dp": dp, "vp": vp, "promoDp": promo, "locked": locked, "pending": pending, "unseenNotices": unseen,
        "spentThisMonth": spent_this_month(&st, s.account_id).await?, "monthlyLimit": monthly_limit(&st, s.account_id).await?,
        "test": st.shop.provider.as_ref().is_some_and(|p| p.is_test()),
    }))
    .into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct WalletPatch {
    /// Self-set monthly DP spending limit; null/0 clears it.
    monthly_limit: Option<i64>,
}

/// PATCH /v1/shop/wallet {monthlyLimit} — self-set spending limit (§13.5 #20). Lowering applies at once; raising too
/// (it is the player's own limit, not a parental control).
pub async fn patch_wallet(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, JsonBody(b): JsonBody<WalletPatch>) -> ApiResult<Response> {
    require_enabled(&st)?;
    super::limit(&st, &format!("shop-pref:{}", s.account_id), 20, 3600)?;
    let lim = b.monthly_limit.filter(|v| *v > 0);
    if lim.is_some_and(|v| v > 1_000_000) {
        return Err(ApiError::invalid("monthlyLimit", "Limit must be 1..1000000 DP"));
    }
    sqlx::query(&st.db.sql(
        "INSERT INTO {web}.shop_pref (account_id, monthly_limit_dp, updated_at) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE monthly_limit_dp = VALUES(monthly_limit_dp), updated_at = VALUES(updated_at)",
    ))
    .bind(s.account_id)
    .bind(lim)
    .bind(now())
    .execute(&st.db.pool)
    .await?;
    audit(&st, Some(s.account_id), "shop.limit", ip, Some(&format!("monthly_limit={lim:?}"))).await;
    wallet(State(st), AnyAuth(s)).await
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct PageQuery {
    page: Option<u32>,
}

/// GET /v1/shop/ledger?page= (25 per page, newest first)
pub async fn ledger(State(st): State<AppState>, AnyAuth(s): AnyAuth, Query(q): Query<PageQuery>) -> ApiResult<Response> {
    require_enabled(&st)?;
    let page = q.page.unwrap_or(1).clamp(1, 400);
    let rows = sqlx::query(&st.db.sql(
        "SELECT id, currency, delta, balance_after, reason, order_id, payment_id, note, CAST(UNIX_TIMESTAMP(created_at) AS SIGNED) AS t \
         FROM {auth}.shop_ledger WHERE account_id = ? ORDER BY id DESC LIMIT 26 OFFSET ?",
    ))
    .bind(s.account_id)
    .bind((page - 1) * 25)
    .fetch_all(&st.db.pool)
    .await?;
    let items: Vec<Value> = rows
        .iter()
        .take(25)
        .map(|r| {
            json!({"id": r.i("id"), "currency": r.s("currency"), "delta": r.i("delta"), "balanceAfter": r.i("balance_after"), "reason": r.s("reason"),
                   "orderId": r.os("order_id"), "paymentId": r.os("payment_id"), "test": r.os("note").is_some_and(|n| n.starts_with("test")), "note": r.os("note"), "at": iso(r.i("t")), "createdAt": iso(r.i("t"))})
        })
        .collect();
    Ok(Json(json!({"page": page, "hasMore": rows.len() > 25, "items": items})).into_response())
}

// ------------------------------------------------------------------------------------------------ wishlist

/// GET /v1/shop/wishlist → offers (same shape as the catalog) + notifySale
pub async fn wishlist(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    require_enabled(&st)?;
    let c = snapshot(&st).await?;
    let v = viewer(&st, Some(s.account_id)).await?;
    let t = now();
    let rows = sqlx::query(
        &st.db
            .sql("SELECT sku, notify_sale, CAST(UNIX_TIMESTAMP(added_at) AS SIGNED) AS t FROM {auth}.shop_wishlist WHERE account_id = ? ORDER BY added_at DESC"),
    )
    .bind(s.account_id)
    .fetch_all(&st.db.pool)
    .await?;
    let items: Vec<Value> = rows
        .iter()
        .filter_map(|r| {
            let o = c.offer(&r.s("sku"))?;
            let mut j = super::catalog::offer_json(&c, o, t, &v, &st.cfg.shop);
            j["notifySale"] = json!(r.i("notify_sale") != 0);
            j["addedAt"] = json!(iso(r.i("t")));
            j["available"] = json!(c.listed(o, t));
            Some(j)
        })
        .collect();
    Ok(Json(json!({"items": items})).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct WishBody {
    notify_sale: Option<bool>,
}

/// PUT /v1/shop/wishlist/{sku} {notifySale?} — add or update (idempotent)
pub async fn wishlist_put(State(st): State<AppState>, AnyAuth(s): AnyAuth, Path(sku): Path<String>, JsonBody(b): JsonBody<WishBody>) -> ApiResult<Response> {
    require_enabled(&st)?;
    super::limit(&st, &format!("shop-wish:{}", s.account_id), st.cfg.shop.limits.wishlist_per_hour, 3600)?;
    let c = snapshot(&st).await?;
    if !c.offer(&sku).is_some_and(|o| c.listed(o, now())) {
        return Err(ApiError::not_found());
    }
    let n = sqlx::query(&st.db.sql("SELECT COUNT(*) AS n FROM {auth}.shop_wishlist WHERE account_id = ?"))
        .bind(s.account_id)
        .fetch_one(&st.db.pool)
        .await?
        .i("n");
    if n >= 200 {
        return Err(err("limit_reached", "Your wishlist is full (200 items)"));
    }
    let notify = b.notify_sale.unwrap_or(true);
    sqlx::query(
        &st.db
            .sql("INSERT INTO {auth}.shop_wishlist (account_id, sku, notify_sale) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE notify_sale = VALUES(notify_sale)"),
    )
    .bind(s.account_id)
    .bind(&sku)
    .bind(notify)
    .execute(&st.db.pool)
    .await?;
    Ok(Json(json!({"sku": sku, "wishlisted": true, "notifySale": notify})).into_response())
}

/// DELETE /v1/shop/wishlist/{sku}
pub async fn wishlist_delete(State(st): State<AppState>, AnyAuth(s): AnyAuth, Path(sku): Path<String>) -> ApiResult<Response> {
    require_enabled(&st)?;
    super::limit(&st, &format!("shop-wish:{}", s.account_id), st.cfg.shop.limits.wishlist_per_hour, 3600)?;
    sqlx::query(&st.db.sql("DELETE FROM {auth}.shop_wishlist WHERE account_id = ? AND sku = ?"))
        .bind(s.account_id)
        .bind(&sku)
        .execute(&st.db.pool)
        .await?;
    Ok(StatusCode::NO_CONTENT.into_response())
}

// ------------------------------------------------------------------------------------------------ notices

/// Sale alerts: one `sale` notice per wishlisted offer (notify_sale = 1) per sale window, created lazily for one
/// account (GET /notices) or for all (housekeeping).
pub async fn sale_alerts(st: &AppState, account_id: Option<u32>) -> ApiResult<u64> {
    if !st.cfg.shop.enabled {
        return Ok(0);
    }
    let c = snapshot(st).await?;
    let t = now();
    let rows = match account_id {
        Some(a) => {
            sqlx::query(&st.db.sql("SELECT account_id, sku FROM {auth}.shop_wishlist WHERE notify_sale = 1 AND account_id = ?"))
                .bind(a)
                .fetch_all(&st.db.pool)
                .await?
        }
        None => {
            sqlx::query(&st.db.sql("SELECT account_id, sku FROM {auth}.shop_wishlist WHERE notify_sale = 1 LIMIT 20000"))
                .fetch_all(&st.db.pool)
                .await?
        }
    };
    let mut made = 0;
    for r in rows {
        let sku = r.s("sku");
        let Some(o) = c.offer(&sku).filter(|o| c.listed(o, t)) else { continue };
        let p = c.price(o, t, &Default::default(), &st.cfg.shop);
        let (Some(_), Some(_)) = (p.sale, p.sale_ends) else { continue };
        let (slugs, ids) = c.lineage(o.category_id);
        let Some((_, ri)) = super::pricing::best_sale(p.list.unwrap_or(0), &o.sku, &slugs, &ids, &c.rules, t) else {
            continue;
        };
        let starts = c.rules[ri].starts_at;
        let res = sqlx::query(&st.db.sql(
            "INSERT INTO {auth}.shop_notice (account_id, kind, sku) SELECT ?, 'sale', ? FROM DUAL WHERE NOT EXISTS \
             (SELECT 1 FROM {auth}.shop_notice WHERE account_id = ? AND kind = 'sale' AND sku = ? AND created_at >= FROM_UNIXTIME(?))",
        ))
        .bind(r.i("account_id"))
        .bind(&sku)
        .bind(r.i("account_id"))
        .bind(&sku)
        .bind(starts)
        .execute(&st.db.pool)
        .await?;
        made += res.rows_affected();
    }
    Ok(made)
}

/// GET /v1/shop/notices → {unseen, items}
pub async fn notices(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    require_enabled(&st)?;
    sale_alerts(&st, Some(s.account_id)).await?;
    let c = snapshot(&st).await?;
    let rows = sqlx::query(
        &st.db
            .sql("SELECT id, kind, order_id, sku, CAST(UNIX_TIMESTAMP(created_at) AS SIGNED) AS t, seen_at FROM {auth}.shop_notice WHERE account_id = ? ORDER BY id DESC LIMIT 50"),
    )
    .bind(s.account_id)
    .fetch_all(&st.db.pool)
    .await?;
    let items: Vec<Value> = rows
        .iter()
        .map(|r| {
            let sku = r.os("sku");
            let o = sku.as_deref().and_then(|k| c.offer(k));
            json!({"id": r.i("id"), "kind": r.s("kind"), "orderId": r.os("order_id"), "sku": sku, "name": o.map(|o| o.name.clone()),
                   "icon": o.and_then(|o| o.icon.clone()), "quality": o.map(|o| o.quality), "at": iso(r.i("t")), "createdAt": iso(r.i("t")), "seen": r.os("seen_at").is_some(), "seenAt": r.os("seen_at")})
        })
        .collect();
    let unseen = items.iter().filter(|i| i["seen"] == json!(false)).count();
    Ok(Json(json!({"unseen": unseen, "items": items})).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct SeenBody {
    ids: Vec<i64>,
    all: bool,
}

/// POST /v1/shop/notices/seen {ids:[…]} | {all:true}
pub async fn notices_seen(State(st): State<AppState>, AnyAuth(s): AnyAuth, JsonBody(b): JsonBody<SeenBody>) -> ApiResult<Response> {
    require_enabled(&st)?;
    // no ids = all (launcher client); {all: true} = all (website)
    if b.all || b.ids.is_empty() {
        sqlx::query(
            &st.db
                .sql("UPDATE {auth}.shop_notice SET seen_at = UTC_TIMESTAMP() WHERE account_id = ? AND seen_at IS NULL"),
        )
        .bind(s.account_id)
        .execute(&st.db.pool)
        .await?;
    } else {
        for id in b.ids.iter().take(100) {
            sqlx::query(
                &st.db
                    .sql("UPDATE {auth}.shop_notice SET seen_at = UTC_TIMESTAMP() WHERE id = ? AND account_id = ? AND seen_at IS NULL"),
            )
            .bind(id)
            .bind(s.account_id)
            .execute(&st.db.pool)
            .await?;
        }
    }
    let unseen = sqlx::query(&st.db.sql("SELECT COUNT(*) AS n FROM {auth}.shop_notice WHERE account_id = ? AND seen_at IS NULL"))
        .bind(s.account_id)
        .fetch_one(&st.db.pool)
        .await?
        .i("n");
    Ok(Json(json!({"unseen": unseen})).into_response())
}

/// POST /v1/shop/offers/{sku}/preview — "Preview in game" (spec §13.3): queues a `preview` notice; the worldserver
/// shows the try-on (DressUpModel) at the next login / within its poll interval. No model files on the web.
pub async fn preview(State(st): State<AppState>, AnyAuth(s): AnyAuth, Path(sku): Path<String>) -> ApiResult<Response> {
    require_enabled(&st)?;
    super::limit(&st, &format!("shop-preview:{}", s.account_id), 30, 3600)?;
    let c = snapshot(&st).await?;
    let o = c.offer(&sku).filter(|o| c.listed(o, now())).ok_or_else(ApiError::not_found)?;
    if o.display_id <= 0 {
        return Err(err("not_eligible", "This offer has no model to preview"));
    }
    let mut tx = st.db.pool.begin().await?;
    notice_tx(&mut tx, &st, s.account_id, "preview", None, Some(&sku)).await?;
    tx.commit().await?;
    Ok((StatusCode::ACCEPTED, Json(json!({"sku": sku, "queued": true}))).into_response())
}
