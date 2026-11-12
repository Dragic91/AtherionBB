//! Staff endpoints /v1/shop/admin/* (spec §11 "A", §12): the website/launcher twins of the `.shop` GM commands.
//! Every write is audited (`shop_audit` + `audit_log`). Staff cannot grant to their own account (GrootCoin rule).
//! Revoking delivered content (unlock rows, items in bags) needs the worldserver's in-memory state, so a refund with
//! `mode = "revoke"` is refused here and done in game with `.shop refund … revoke`.

use super::catalog::{invalidate, snapshot};
use super::orders::{place_order, refund_lines_tx, CreateBody, Ctx, LineReq, TargetReq};
use super::wallet::{credit_dp, credit_vp, lock_wallet, notice_tx, set_locked};
use super::{actor, audit_tx, err, is_staff, require_enabled};
use crate::auth::{audit, AnyAuth, Session};
use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::extract::{ClientIp, JsonBody};
use crate::security::{iso, now};
use crate::AppState;
use axum::extract::{FromRequestParts, Path, Query, State};
use axum::http::request::Parts;
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use axum::Json;
use serde::Deserialize;
use serde_json::{json, Value};

pub struct StaffAuth(pub Session);

impl FromRequestParts<AppState> for StaffAuth {
    type Rejection = ApiError;
    async fn from_request_parts(parts: &mut Parts, st: &AppState) -> Result<Self, Self::Rejection> {
        let AnyAuth(s) = AnyAuth::from_request_parts(parts, st).await?;
        require_enabled(st)?;
        if !is_staff(st, &s).await? {
            return Err(ApiError::forbidden("Staff only"));
        }
        super::limit(st, &format!("shop-admin:{}", s.account_id), st.cfg.shop.limits.admin_per_min, 60)?;
        Ok(StaffAuth(s))
    }
}

/// Account id from "123", an account name or a character name.
async fn resolve_account(st: &AppState, who: &str) -> ApiResult<Option<u32>> {
    let who = who.trim();
    if who.is_empty() {
        return Ok(None);
    }
    if let Ok(id) = who.parse::<u32>() {
        return Ok(Some(id));
    }
    if let Some(a) = crate::routes::account_by_name(st, &bb_srp6::upper_only_latin(who)).await? {
        return Ok(Some(a.id));
    }
    Ok(sqlx::query(&st.db.sql("SELECT account FROM {chars}.characters WHERE name = ? AND account <> 0 LIMIT 1"))
        .bind(who)
        .fetch_optional(&st.db.pool)
        .await?
        .map(|r| r.i("account") as u32))
}

fn reason_ok(r: &Option<String>) -> ApiResult<String> {
    let r: String = r.as_deref().unwrap_or("").trim().chars().filter(|c| !c.is_control()).take(200).collect();
    if r.chars().count() < 3 {
        return Err(ApiError::invalid("reason", "A reason (3-200 characters) is required for the audit log"));
    }
    Ok(r)
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct AdminQuery {
    state: Option<String>,
    account: Option<String>,
    order: Option<String>,
    page: Option<u32>,
}

/// GET /v1/shop/admin/orders?state=&account=&page=
pub async fn orders(State(st): State<AppState>, StaffAuth(_s): StaffAuth, Query(q): Query<AdminQuery>) -> ApiResult<Response> {
    let acc = match q.account.as_deref() {
        Some(a) if !a.is_empty() => Some(resolve_account(&st, a).await?.ok_or_else(ApiError::not_found)?),
        _ => None,
    };
    let state = q.state.filter(|s| !s.is_empty());
    let page = q.page.unwrap_or(1).clamp(1, 1000);
    let rows = sqlx::query(&st.db.sql(
        "SELECT id, account_id, surface, state, total_dp, total_vp, target_guid, gift_to_account, CAST(UNIX_TIMESTAMP(created_at) AS SIGNED) AS t FROM {auth}.shop_order \
         WHERE (? IS NULL OR account_id = ?) AND (? IS NULL OR state = ?) ORDER BY id DESC LIMIT 51 OFFSET ?",
    ))
    .bind(acc)
    .bind(acc)
    .bind(&state)
    .bind(&state)
    .bind((page - 1) * 50)
    .fetch_all(&st.db.pool)
    .await?;
    let items: Vec<Value> = rows
        .iter()
        .take(50)
        .map(|r| {
            json!({"id": r.s("id"), "accountId": r.i("account_id"), "surface": r.s("surface"), "state": r.s("state"), "totalDp": r.i("total_dp"), "totalVp": r.i("total_vp"),
                   "targetGuid": r.oi("target_guid"), "gift": r.oi("gift_to_account").is_some(), "createdAt": iso(r.i("t"))})
        })
        .collect();
    let requested = sqlx::query(&st.db.sql("SELECT COUNT(*) AS n FROM {auth}.shop_order WHERE state = 'refund_requested'"))
        .fetch_one(&st.db.pool)
        .await?
        .i("n");
    Ok(Json(json!({"page": page, "hasMore": rows.len() > 50, "items": items, "refundRequests": requested})).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct RefundBody {
    lines: Option<Vec<i64>>,
    mode: Option<String>,
    deny: bool,
    reason: Option<String>,
}

/// POST /v1/shop/admin/orders/{id}/refund {lines?, mode: keep|revoke, deny?, reason}
pub async fn refund_order(
    State(st): State<AppState>,
    ClientIp(ip): ClientIp,
    StaffAuth(s): StaffAuth,
    Path(id): Path<String>,
    JsonBody(b): JsonBody<RefundBody>,
) -> ApiResult<Response> {
    let reason = reason_ok(&b.reason)?;
    let o = super::orders::order_row(&st, &id).await?.ok_or_else(ApiError::not_found)?;
    let buyer = o.i("account_id") as u32;
    let mut tx = st.db.pool.begin().await?;
    if b.deny {
        let u = sqlx::query(&st.db.sql("UPDATE {auth}.shop_order SET state = 'delivered' WHERE id = ? AND state = 'refund_requested'"))
            .bind(&id)
            .execute(&mut *tx)
            .await?;
        if u.rows_affected() != 1 {
            return Err(err("not_eligible", "No open refund request on this order"));
        }
        audit_tx(&mut tx, &st, Some(s.account_id), "gm", "order.refund_denied", Some(&id), json!({"reason": reason})).await?;
        tx.commit().await?;
        audit(&st, Some(s.account_id), "shop.admin.refund_deny", ip, Some(&id)).await;
        return Ok(Json(json!({"ok": true, "orderId": id, "state": "delivered"})).into_response());
    }
    if b.mode.as_deref() == Some("revoke") {
        return Err(err(
            "not_eligible",
            "Revoking delivered content needs the worldserver: use `.shop refund <order> revoke <reason>` in game",
        ));
    }
    if matches!(o.s("state").as_str(), "cancelled" | "refunded") {
        return Err(err("not_eligible", "Order already cancelled or refunded"));
    }
    let (dp, vp) = refund_lines_tx(&mut tx, &st, &id, buyer, b.lines.as_deref(), &actor(&s), &format!("GM refund (kept): {reason}")).await?;
    let left = sqlx::query(
        &st.db
            .sql("SELECT COUNT(*) AS n FROM {auth}.shop_order_line WHERE order_id = ? AND state NOT IN ('refunded', 'skipped_owned')"),
    )
    .bind(&id)
    .fetch_one(&mut *tx)
    .await?
    .i("n");
    let new_state = if left == 0 {
        "refunded".to_string()
    } else if o.s("state") == "refund_requested" {
        "delivered".to_string()
    } else {
        o.s("state")
    };
    sqlx::query(&st.db.sql("UPDATE {auth}.shop_order SET state = ? WHERE id = ?"))
        .bind(&new_state)
        .bind(&id)
        .execute(&mut *tx)
        .await?;
    notice_tx(&mut tx, &st, buyer, "refund", Some(&id), None).await?;
    audit_tx(
        &mut tx,
        &st,
        Some(s.account_id),
        "gm",
        "order.refund",
        Some(&id),
        json!({"dp": dp, "vp": vp, "lines": b.lines, "mode": "keep", "reason": reason}),
    )
    .await?;
    tx.commit().await?;
    audit(&st, Some(s.account_id), "shop.admin.refund", ip, Some(&format!("{id} {dp} DP"))).await;
    Ok(Json(json!({"ok": true, "orderId": id, "state": new_state, "refundedDp": dp, "refundedVp": vp})).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct RedeliverBody {
    line: Option<i64>,
    reason: Option<String>,
}

/// POST /v1/shop/admin/orders/{id}/redeliver {line?} — requeue failed lines (or one given line)
pub async fn redeliver(
    State(st): State<AppState>,
    ClientIp(ip): ClientIp,
    StaffAuth(s): StaffAuth,
    Path(id): Path<String>,
    JsonBody(b): JsonBody<RedeliverBody>,
) -> ApiResult<Response> {
    let mut tx = st.db.pool.begin().await?;
    let n =
        match b.line {
            Some(l) => sqlx::query(&st.db.sql(
                "UPDATE {auth}.shop_order_line SET state = 'pending', detail = 'GM redeliver' WHERE order_id = ? AND line_no = ? AND state NOT IN ('refunded', 'skipped_owned')",
            ))
            .bind(&id)
            .bind(l)
            .execute(&mut *tx)
            .await?
            .rows_affected(),
            None => sqlx::query(
                &st.db
                    .sql("UPDATE {auth}.shop_order_line SET state = 'pending', detail = 'GM redeliver' WHERE order_id = ? AND state = 'failed'"),
            )
            .bind(&id)
            .execute(&mut *tx)
            .await?
            .rows_affected(),
        };
    if n == 0 {
        return Err(err("not_eligible", "Nothing to redeliver"));
    }
    sqlx::query(
        &st.db
            .sql("UPDATE {auth}.shop_order SET state = 'paid' WHERE id = ? AND state NOT IN ('cancelled', 'refunded')"),
    )
    .bind(&id)
    .execute(&mut *tx)
    .await?;
    audit_tx(
        &mut tx,
        &st,
        Some(s.account_id),
        "gm",
        "order.redeliver",
        Some(&id),
        json!({"lines": n, "line": b.line, "reason": b.reason}),
    )
    .await?;
    tx.commit().await?;
    audit(&st, Some(s.account_id), "shop.admin.redeliver", ip, Some(&id)).await;
    Ok(Json(json!({"ok": true, "orderId": id, "requeued": n})).into_response())
}

/// GET /v1/shop/admin/payments?state=&account=&page=
pub async fn payments(State(st): State<AppState>, StaffAuth(_s): StaffAuth, Query(q): Query<AdminQuery>) -> ApiResult<Response> {
    let acc = match q.account.as_deref() {
        Some(a) if !a.is_empty() => Some(resolve_account(&st, a).await?.ok_or_else(ApiError::not_found)?),
        _ => None,
    };
    let state = q.state.filter(|s| !s.is_empty());
    let page = q.page.unwrap_or(1).clamp(1, 1000);
    let rows = sqlx::query(&st.db.sql(
        "SELECT id, account_id, provider, pack_sku, amount_minor, currency, state, test, CAST(UNIX_TIMESTAMP(created_at) AS SIGNED) AS t FROM {auth}.shop_payment \
         WHERE (? IS NULL OR account_id = ?) AND (? IS NULL OR state = ?) ORDER BY id DESC LIMIT 51 OFFSET ?",
    ))
    .bind(acc)
    .bind(acc)
    .bind(&state)
    .bind(&state)
    .bind((page - 1) * 50)
    .fetch_all(&st.db.pool)
    .await?;
    let items: Vec<Value> = rows
        .iter()
        .take(50)
        .map(|r| {
            json!({"id": r.s("id"), "accountId": r.i("account_id"), "provider": r.s("provider"), "packSku": r.s("pack_sku"), "amountMinor": r.i("amount_minor"),
                   "currency": r.s("currency"), "state": r.s("state"), "test": r.i("test") != 0, "createdAt": iso(r.i("t"))})
        })
        .collect();
    Ok(Json(json!({"page": page, "hasMore": rows.len() > 50, "items": items})).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct PayRefundBody {
    amount_minor: Option<i64>,
    reason: Option<String>,
}

/// POST /v1/shop/admin/payments/{id}/refund {amountMinor?, reason} — money refund via the provider (§9.4)
pub async fn refund_payment(
    State(st): State<AppState>,
    ClientIp(ip): ClientIp,
    StaffAuth(s): StaffAuth,
    Path(id): Path<String>,
    JsonBody(b): JsonBody<PayRefundBody>,
) -> ApiResult<Response> {
    let reason = reason_ok(&b.reason)?;
    let out = super::payments::provider_refund(&st, &id, b.amount_minor, &reason, &s).await?;
    audit(&st, Some(s.account_id), "shop.admin.payment_refund", ip, Some(&id)).await;
    Ok(Json(out).into_response())
}

/// POST /v1/shop/admin/payments/{id}/chargeback {reason} — mock provider only: simulate a chargeback (§9.4 tests).
pub async fn chargeback_payment(
    State(st): State<AppState>,
    ClientIp(ip): ClientIp,
    StaffAuth(s): StaffAuth,
    Path(id): Path<String>,
    JsonBody(b): JsonBody<PayRefundBody>,
) -> ApiResult<Response> {
    let reason = reason_ok(&b.reason)?;
    if st.shop.mock_key.is_none() {
        return Err(err("not_eligible", "Chargebacks come from the payment provider; only the mock can simulate one"));
    }
    let r = super::payments::payment_row(&st, &id).await?.ok_or_else(ApiError::not_found)?;
    let out = super::payments::mock_emit(&st, "charged_back", &r.s("provider_payment_id"), 0).await?;
    audit(&st, Some(s.account_id), "shop.admin.chargeback_sim", ip, Some(&format!("{id} {reason}"))).await;
    Ok(Json(out).into_response())
}

/// GET /v1/shop/admin/wallets?account= — one wallet + last 10 ledger rows, or the 50 largest balances.
pub async fn wallets(State(st): State<AppState>, StaffAuth(_s): StaffAuth, Query(q): Query<AdminQuery>) -> ApiResult<Response> {
    if let Some(a) = q.account.as_deref().filter(|a| !a.is_empty()) {
        let id = resolve_account(&st, a).await?.ok_or_else(ApiError::not_found)?;
        let w = sqlx::query(&st.db.sql("SELECT dp, vp, promo_dp, locked FROM {auth}.shop_wallet WHERE account_id = ?"))
            .bind(id)
            .fetch_optional(&st.db.pool)
            .await?;
        let l = sqlx::query(&st.db.sql(
            "SELECT id, currency, delta, balance_after, reason, order_id, payment_id, actor, note, CAST(UNIX_TIMESTAMP(created_at) AS SIGNED) AS t FROM {auth}.shop_ledger WHERE account_id = ? ORDER BY id DESC LIMIT 10",
        ))
        .bind(id)
        .fetch_all(&st.db.pool)
        .await?;
        let ledger: Vec<Value> = l
            .iter()
            .map(|r| {
                json!({"id": r.i("id"), "currency": r.s("currency"), "delta": r.i("delta"), "balanceAfter": r.i("balance_after"), "reason": r.s("reason"),
                           "orderId": r.os("order_id"), "paymentId": r.os("payment_id"), "actor": r.s("actor"), "note": r.os("note"), "at": iso(r.i("t"))})
            })
            .collect();
        return Ok(Json(
            json!({"accountId": id, "dp": w.as_ref().map_or(0, |w| w.i("dp")), "vp": w.as_ref().map_or(0, |w| w.i("vp")), "promoDp": w.as_ref().map_or(0, |w| w.i("promo_dp")),
                              "locked": w.as_ref().is_some_and(|w| w.i("locked") != 0), "ledger": ledger}),
        )
        .into_response());
    }
    let rows = sqlx::query(
        &st.db
            .sql("SELECT account_id, dp, vp, promo_dp, locked FROM {auth}.shop_wallet ORDER BY locked DESC, dp DESC LIMIT 50"),
    )
    .fetch_all(&st.db.pool)
    .await?;
    let items: Vec<Value> = rows
        .iter()
        .map(|r| json!({"accountId": r.i("account_id"), "dp": r.i("dp"), "vp": r.i("vp"), "promoDp": r.i("promo_dp"), "locked": r.i("locked") != 0}))
        .collect();
    Ok(Json(json!({"items": items})).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct ReasonBody {
    reason: Option<String>,
}

async fn set_lock(st: AppState, ip: std::net::IpAddr, s: Session, who: String, b: ReasonBody, locked: bool) -> ApiResult<Response> {
    let reason = reason_ok(&b.reason)?;
    let id = resolve_account(&st, &who).await?.ok_or_else(ApiError::not_found)?;
    let mut tx = st.db.pool.begin().await?;
    lock_wallet(&mut tx, &st, id).await?;
    set_locked(&mut tx, &st, id, locked).await?;
    audit_tx(
        &mut tx,
        &st,
        Some(s.account_id),
        "gm",
        if locked { "wallet.lock" } else { "wallet.unlock" },
        None,
        json!({"accountId": id, "reason": reason}),
    )
    .await?;
    tx.commit().await?;
    audit(
        &st,
        Some(s.account_id),
        if locked { "shop.admin.lock" } else { "shop.admin.unlock" },
        ip,
        Some(&id.to_string()),
    )
    .await;
    Ok(Json(json!({"ok": true, "accountId": id, "locked": locked})).into_response())
}

/// POST /v1/shop/admin/wallets/{account}/lock {reason}
pub async fn lock(State(st): State<AppState>, ClientIp(ip): ClientIp, StaffAuth(s): StaffAuth, Path(who): Path<String>, JsonBody(b): JsonBody<ReasonBody>) -> ApiResult<Response> {
    set_lock(st, ip, s, who, b, true).await
}

/// POST /v1/shop/admin/wallets/{account}/unlock {reason}
pub async fn unlock(
    State(st): State<AppState>,
    ClientIp(ip): ClientIp,
    StaffAuth(s): StaffAuth,
    Path(who): Path<String>,
    JsonBody(b): JsonBody<ReasonBody>,
) -> ApiResult<Response> {
    set_lock(st, ip, s, who, b, false).await
}

/// GET /v1/shop/admin/audit?order=&page=
pub async fn audit_log(State(st): State<AppState>, StaffAuth(_s): StaffAuth, Query(q): Query<AdminQuery>) -> ApiResult<Response> {
    let page = q.page.unwrap_or(1).clamp(1, 1000);
    let order = q.order.filter(|o| !o.is_empty());
    let rows = sqlx::query(&st.db.sql(
        "SELECT id, CAST(UNIX_TIMESTAMP(at) AS SIGNED) AS t, actor_account, actor_kind, action, order_id, detail FROM {auth}.shop_audit WHERE (? IS NULL OR order_id = ?) ORDER BY id DESC LIMIT 51 OFFSET ?",
    ))
    .bind(&order)
    .bind(&order)
    .bind((page - 1) * 50)
    .fetch_all(&st.db.pool)
    .await?;
    let items: Vec<Value> = rows
        .iter()
        .take(50)
        .map(|r| {
            json!({"id": r.i("id"), "at": iso(r.i("t")), "actorAccount": r.oi("actor_account"), "actorKind": r.s("actor_kind"), "action": r.s("action"),
                   "orderId": r.os("order_id"), "detail": r.os("detail").and_then(|d| serde_json::from_str::<Value>(&d).ok())})
        })
        .collect();
    Ok(Json(json!({"page": page, "hasMore": rows.len() > 50, "items": items})).into_response())
}

/// GET /v1/shop/admin/integrity — run the §8.7 check now
pub async fn integrity(State(st): State<AppState>, StaffAuth(_s): StaffAuth) -> ApiResult<Response> {
    Ok(Json(super::integrity::run(&st).await?).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct GrantBody {
    account: Option<String>,
    character: Option<String>,
    dp: i64,
    vp: i64,
    reason: Option<String>,
}

/// POST /v1/shop/admin/grant {account|character, dp, vp?, reason} — positive = `gm_grant` (promotional DP),
/// negative = `correction` (`.shop take`). Capped at shop.max_grant per call; never the caller's own account.
pub async fn grant(State(st): State<AppState>, ClientIp(ip): ClientIp, StaffAuth(s): StaffAuth, JsonBody(b): JsonBody<GrantBody>) -> ApiResult<Response> {
    let reason = reason_ok(&b.reason)?;
    let who = b.account.or(b.character).unwrap_or_default();
    let id = resolve_account(&st, &who).await?.ok_or_else(ApiError::not_found)?;
    if id == s.account_id {
        return Err(ApiError::forbidden("Staff cannot grant points to their own account"));
    }
    let max = st.cfg.shop.max_grant;
    if b.dp == 0 && b.vp == 0 || b.dp.abs() > max || b.vp.abs() > max {
        return Err(ApiError::invalid("dp", format!("Grant 1..{max} DP/VP (negative = correction)")));
    }
    let mut tx = st.db.pool.begin().await?;
    let mut w = lock_wallet(&mut tx, &st, id).await?;
    let act = actor(&s).replace("account:", "gm:");
    if b.dp < 0 && w.dp + b.dp < 0 {
        return Err(err("insufficient_funds", format!("The wallet holds only {} DP", w.dp)));
    }
    let r = if b.dp >= 0 { "gm_grant" } else { "correction" };
    credit_dp(&mut tx, &st, id, &mut w, b.dp, b.dp > 0, r, None, None, &act, Some(&reason)).await?;
    credit_vp(&mut tx, &st, id, &mut w, b.vp, if b.vp >= 0 { "gm_grant" } else { "correction" }, None, &act, Some(&reason)).await?;
    notice_tx(&mut tx, &st, id, "balance", None, None).await?;
    audit_tx(
        &mut tx,
        &st,
        Some(s.account_id),
        "gm",
        "wallet.grant",
        None,
        json!({"accountId": id, "dp": b.dp, "vp": b.vp, "reason": reason}),
    )
    .await?;
    tx.commit().await?;
    audit(&st, Some(s.account_id), "shop.admin.grant", ip, Some(&format!("{id} {} DP {} VP", b.dp, b.vp))).await;
    Ok(Json(json!({"ok": true, "accountId": id, "dp": w.dp, "vp": w.vp})).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct GiveBody {
    character: Option<String>,
    sku: Option<String>,
    reason: Option<String>,
}

/// POST /v1/shop/admin/give {character, sku, reason} — a free order (surface gm, price 0), `.shop give`.
pub async fn give(State(st): State<AppState>, ClientIp(ip): ClientIp, StaffAuth(s): StaffAuth, JsonBody(b): JsonBody<GiveBody>) -> ApiResult<Response> {
    let reason = reason_ok(&b.reason)?;
    let name = b.character.unwrap_or_default();
    let ch = sqlx::query(&st.db.sql("SELECT guid, account FROM {chars}.characters WHERE name = ? AND account <> 0"))
        .bind(name.trim())
        .fetch_optional(&st.db.pool)
        .await?
        .ok_or_else(ApiError::not_found)?;
    let account = ch.i("account") as u32;
    if account == s.account_id {
        return Err(ApiError::forbidden("Staff cannot give shop items to their own account"));
    }
    let ctx = Ctx {
        account_id: account,
        actor: actor(&s).replace("account:", "gm:"),
        actor_kind: "gm",
        surface: "gm",
        free: true,
    };
    let body = CreateBody {
        lines: vec![LineReq {
            sku: b.sku.unwrap_or_default(),
            currency: None,
        }],
        target: Some(TargetReq { guid: Some(ch.i("guid") as u32) }),
        gift: None,
        idem_key: Some(format!("gm-{}", super::ulid::new())),
    };
    let (_, order) = place_order(&st, &ctx, &body).await?;
    let mut tx = st.db.pool.begin().await?;
    audit_tx(
        &mut tx,
        &st,
        Some(s.account_id),
        "gm",
        "order.give",
        order["id"].as_str(),
        json!({"character": name, "reason": reason}),
    )
    .await?;
    tx.commit().await?;
    audit(&st, Some(s.account_id), "shop.admin.give", ip, order["id"].as_str()).await;
    Ok((StatusCode::CREATED, Json(order)).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct OfferPatch {
    price_dp: Option<i64>,
    hidden: Option<bool>,
    reason: Option<String>,
}

/// PATCH /v1/shop/admin/offers/{sku} {priceDp?, hidden?, reason} → bumps catalogVersion
pub async fn patch_offer(
    State(st): State<AppState>,
    ClientIp(ip): ClientIp,
    StaffAuth(s): StaffAuth,
    Path(sku): Path<String>,
    JsonBody(b): JsonBody<OfferPatch>,
) -> ApiResult<Response> {
    let reason = reason_ok(&b.reason)?;
    let c = snapshot(&st).await?;
    let before = c.offer(&sku).ok_or_else(ApiError::not_found)?.clone();
    if let Some(p) = b.price_dp {
        if !(0..=100_000).contains(&p) {
            return Err(ApiError::invalid("priceDp", "Price must be 0..100000 DP"));
        }
        sqlx::query(&st.db.sql("UPDATE {world}.shop_offer SET price_dp = ? WHERE sku = ?"))
            .bind(p)
            .bind(&sku)
            .execute(&st.db.pool)
            .await?;
    }
    match b.hidden {
        Some(true) => {
            sqlx::query(
                &st.db
                    .sql("UPDATE {world}.shop_offer SET flags = CONCAT_WS(',', NULLIF(flags, ''), 'hidden') WHERE sku = ? AND NOT FIND_IN_SET('hidden', flags)"),
            )
            .bind(&sku)
            .execute(&st.db.pool)
            .await?;
        }
        Some(false) => {
            sqlx::query(
                &st.db
                    .sql("UPDATE {world}.shop_offer SET flags = TRIM(BOTH ',' FROM REPLACE(CONCAT(',', flags, ','), ',hidden,', ',')) WHERE sku = ?"),
            )
            .bind(&sku)
            .execute(&st.db.pool)
            .await?;
        }
        None => {}
    }
    let mut tx = st.db.pool.begin().await?;
    audit_tx(
        &mut tx,
        &st,
        Some(s.account_id),
        "gm",
        "offer.update",
        None,
        json!({"sku": sku, "priceDp": {"from": before.price_dp, "to": b.price_dp}, "hidden": b.hidden, "reason": reason}),
    )
    .await?;
    tx.commit().await?;
    invalidate(&st).await;
    audit(&st, Some(s.account_id), "shop.admin.offer", ip, Some(&sku)).await;
    let c = snapshot(&st).await?;
    Ok(Json(json!({"ok": true, "sku": sku, "catalogVersion": c.version(now())})).into_response())
}

/// GET /v1/shop/admin/rules — price rules, promotions, packs
pub async fn rules(State(st): State<AppState>, StaffAuth(_s): StaffAuth) -> ApiResult<Response> {
    let c = snapshot(&st).await?;
    let t = now();
    let rules: Vec<Value> = c.rules.iter().map(|r| json!({"id": r.id, "scope": r.scope, "ref": r.reference, "pct": r.pct, "priceDp": r.price_dp, "startsAt": iso(r.starts_at), "endsAt": iso(r.ends_at), "label": r.label, "active": r.active(t)})).collect();
    let promos: Vec<Value> = super::payments::load_promos(&st)
        .await?
        .iter()
        .map(|(p, m)| json!({"id": p.id, "kind": p.kind, "value": p.value, "giftSku": p.gift_sku, "thresholdMinor": p.threshold_minor, "startsAt": p.starts_at.map(iso), "endsAt": p.ends_at.map(iso), "enabled": p.enabled, "active": p.active(t), "label": m["label"], "evidence": m["evidence"]}))
        .collect();
    let packs: Vec<Value> = super::payments::load_packs(&st, false)
        .await?
        .iter()
        .map(|p| json!({"sku": p.sku, "dp": p.dp, "bonusDp": p.bonus, "priceMinor": p.price_minor, "currency": p.currency, "evidence": p.evidence}))
        .collect();
    Ok(Json(json!({"rules": rules, "promos": promos, "packs": packs})).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct RuleBody {
    scope: Option<String>,
    #[serde(rename = "ref")]
    reference: Option<String>,
    pct: Option<i64>,
    price_dp: Option<i64>,
    starts_at: Option<i64>,
    ends_at: Option<i64>,
    label: Option<String>,
}

/// POST /v1/shop/admin/rules {scope, ref, pct|priceDp, startsAt?, endsAt, label} — a sale always has an end (§13.6).
pub async fn add_rule(State(st): State<AppState>, ClientIp(ip): ClientIp, StaffAuth(s): StaffAuth, JsonBody(b): JsonBody<RuleBody>) -> ApiResult<Response> {
    let scope = b.scope.unwrap_or_default();
    if !["offer", "category", "all"].contains(&scope.as_str()) || (scope != "all" && b.reference.as_deref().unwrap_or("").is_empty()) {
        return Err(ApiError::invalid("scope", "scope offer|category needs ref; or scope all"));
    }
    if b.pct.is_some() == b.price_dp.is_some() || b.pct.is_some_and(|p| !(1..=90).contains(&p)) || b.price_dp.is_some_and(|p| p < 0) {
        return Err(ApiError::invalid("pct", "Give either pct (1-90) or priceDp"));
    }
    let start = b.starts_at.unwrap_or_else(now);
    let end = b.ends_at.ok_or_else(|| ApiError::invalid("endsAt", "A sale needs an end time (honest-shop rule)"))?;
    if end <= start || end - start > 62 * 86400 {
        return Err(ApiError::invalid("endsAt", "A sale lasts between 1 second and 62 days"));
    }
    let label: Option<String> = b.label.map(|l| l.chars().filter(|c| !c.is_control()).take(64).collect());
    let r = sqlx::query(
        &st.db
            .sql("INSERT INTO {world}.shop_price_rule (scope, ref, pct, price_dp, starts_at, ends_at, label) VALUES (?, ?, ?, ?, FROM_UNIXTIME(?), FROM_UNIXTIME(?), ?)"),
    )
    .bind(&scope)
    .bind(&b.reference)
    .bind(b.pct)
    .bind(b.price_dp)
    .bind(start)
    .bind(end)
    .bind(&label)
    .execute(&st.db.pool)
    .await?;
    let id = r.last_insert_id();
    let mut tx = st.db.pool.begin().await?;
    audit_tx(
        &mut tx,
        &st,
        Some(s.account_id),
        "gm",
        "rule.add",
        None,
        json!({"id": id, "scope": scope, "ref": b.reference, "pct": b.pct, "priceDp": b.price_dp, "startsAt": start, "endsAt": end}),
    )
    .await?;
    tx.commit().await?;
    invalidate(&st).await;
    audit(&st, Some(s.account_id), "shop.admin.rule", ip, Some(&id.to_string())).await;
    Ok((StatusCode::CREATED, Json(json!({"ok": true, "id": id}))).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct PromoPatch {
    enabled: Option<bool>,
    starts_at: Option<i64>,
    ends_at: Option<i64>,
    reason: Option<String>,
}

/// PATCH /v1/shop/admin/promos/{id} {enabled, startsAt?, endsAt?, reason} — promos are off by default (§5.2, §13.6);
/// enabling one needs an end time.
pub async fn patch_promo(
    State(st): State<AppState>,
    ClientIp(ip): ClientIp,
    StaffAuth(s): StaffAuth,
    Path(id): Path<u32>,
    JsonBody(b): JsonBody<PromoPatch>,
) -> ApiResult<Response> {
    let reason = reason_ok(&b.reason)?;
    let (p, _) = super::payments::load_promos(&st)
        .await?
        .into_iter()
        .find(|(p, _)| p.id == i64::from(id))
        .ok_or_else(ApiError::not_found)?;
    let ends = b.ends_at.or(p.ends_at);
    if b.enabled == Some(true) && ends.is_none_or(|e| e <= now()) {
        return Err(ApiError::invalid("endsAt", "An enabled promotion needs an end time in the future (honest-shop rule)"));
    }
    sqlx::query(&st.db.sql(
        "UPDATE {world}.shop_promo SET enabled = COALESCE(?, enabled), starts_at = COALESCE(FROM_UNIXTIME(?), starts_at), ends_at = COALESCE(FROM_UNIXTIME(?), ends_at) WHERE id = ?",
    ))
    .bind(b.enabled)
    .bind(b.starts_at)
    .bind(b.ends_at)
    .bind(id)
    .execute(&st.db.pool)
    .await?;
    let mut tx = st.db.pool.begin().await?;
    audit_tx(
        &mut tx,
        &st,
        Some(s.account_id),
        "gm",
        "promo.update",
        None,
        json!({"id": id, "enabled": b.enabled, "startsAt": b.starts_at, "endsAt": b.ends_at, "reason": reason}),
    )
    .await?;
    tx.commit().await?;
    audit(&st, Some(s.account_id), "shop.admin.promo", ip, Some(&id.to_string())).await;
    Ok(Json(json!({"ok": true, "id": id})).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct WipeBody {
    confirm: Option<String>,
}

/// POST /v1/shop/admin/wipe-test {confirm: "wipe-test"} — remove test-mode DP (§9.5) with `correction` ledger rows
/// (append-only: nothing is deleted); test payments stay visible with test = 1.
pub async fn wipe_test(State(st): State<AppState>, ClientIp(ip): ClientIp, StaffAuth(s): StaffAuth, JsonBody(b): JsonBody<WipeBody>) -> ApiResult<Response> {
    if b.confirm.as_deref() != Some("wipe-test") {
        return Err(ApiError::invalid("confirm", "Send {\"confirm\": \"wipe-test\"} to remove all test-mode DP"));
    }
    // test DP = Σ test-payment ledger rows written after the account's last wipe (re-running is a no-op; test DP that
    // was already spent is reported, never taken from real DP later)
    let rows = sqlx::query(&st.db.sql(
        "SELECT l.account_id, CAST(SUM(l.delta) AS SIGNED) AS d FROM {auth}.shop_ledger l JOIN {auth}.shop_payment p ON p.id = l.payment_id \
         WHERE p.test = 1 AND l.id > COALESCE((SELECT MAX(c.id) FROM {auth}.shop_ledger c WHERE c.account_id = l.account_id AND c.reason = 'correction' AND c.note LIKE 'test: wipe-test%'), 0) \
         GROUP BY l.account_id HAVING SUM(l.delta) > 0",
    ))
    .fetch_all(&st.db.pool)
    .await?;
    let mut tx = st.db.pool.begin().await?;
    let mut out = vec![];
    for r in &rows {
        let acc = r.i("account_id") as u32;
        let mut w = lock_wallet(&mut tx, &st, acc).await?;
        let take = r.i("d").min(w.dp.max(0));
        let act = actor(&s).replace("account:", "gm:");
        let note = format!("test: wipe-test (test-mode DP removed: {take} of {})", r.i("d"));
        if take > 0 {
            credit_dp(&mut tx, &st, acc, &mut w, -take, false, "correction", None, None, &act, Some(&note)).await?;
        } else {
            // a zero row still marks the wipe point for this account
            super::wallet::ledger_tx(
                &mut tx,
                &st,
                super::wallet::LedgerRow {
                    account_id: acc,
                    currency: "DP",
                    delta: 0,
                    balance_after: w.dp,
                    reason: "correction",
                    order_id: None,
                    payment_id: None,
                    actor: &act,
                    note: Some(&note),
                },
            )
            .await?;
        }
        out.push(json!({"accountId": acc, "testDp": r.i("d"), "removed": take, "spent": r.i("d") - take}));
    }
    audit_tx(&mut tx, &st, Some(s.account_id), "gm", "wallet.wipe_test", None, json!({"accounts": out.len()})).await?;
    tx.commit().await?;
    audit(&st, Some(s.account_id), "shop.admin.wipe_test", ip, Some(&format!("{} accounts", out.len()))).await;
    Ok(Json(json!({"ok": true, "accounts": out})).into_response())
}
