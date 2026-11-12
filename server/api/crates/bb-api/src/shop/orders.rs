//! Orders: the one purchase path of spec §8.1 (create, price from the DB, conditional wallet debit, ledger, lines and
//! audit in one REPEATABLE READ transaction), history, undo within 60 s (§8.5), refund requests (§8.6), resend of
//! failed lines, gifts (§8.3). Delivery is the worldserver's job (§8.2): orders leave here in state `paid`.

use super::catalog::{self, Catalog, Offer};
use super::wallet::{credit_dp, credit_vp, ledger_tx, lock_wallet, notice_tx, LedgerRow, Tx};
use super::{actor, audit_tx, err, require_enabled, require_not_banned, surface, ulid, valid_idem};
use crate::auth::{audit, AnyAuth};
use crate::db::{is_duplicate, RowExt};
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
use std::collections::{HashMap, HashSet};

#[derive(Deserialize, Default, Clone)]
#[serde(default, rename_all = "camelCase")]
pub struct LineReq {
    pub sku: String,
    /// "DP" (default when the offer has a DP price) or "VP".
    pub currency: Option<String>,
}

#[derive(Deserialize, Default, Clone)]
#[serde(default, rename_all = "camelCase")]
pub struct TargetReq {
    pub guid: Option<u32>,
}

#[derive(Deserialize, Default, Clone)]
#[serde(default, rename_all = "camelCase")]
pub struct GiftReq {
    pub to_character: Option<String>,
    pub message: Option<String>,
}

#[derive(Deserialize, Default, Clone)]
#[serde(default, rename_all = "camelCase")]
pub struct CreateBody {
    pub lines: Vec<LineReq>,
    pub target: Option<TargetReq>,
    pub gift: Option<GiftReq>,
    pub idem_key: Option<String>,
}

/// Who places the order.
pub struct Ctx {
    pub account_id: u32,
    pub actor: String,
    /// player | gm
    pub actor_kind: &'static str,
    pub surface: &'static str,
    /// GM give: price 0, no wallet debit (spec §12 `.shop give`).
    pub free: bool,
}

/// Gift message rules (§8.3): ≤ 140 characters, single line, no WoW escape sequences (`|c…|r`, `|H…|h`) or control
/// characters (the in-game chat filter runs again at delivery).
pub fn clean_message(m: &str) -> Result<String, ApiError> {
    let t: String = m.trim().chars().filter(|c| !c.is_control() && *c != '|').collect();
    if t.chars().count() > 140 {
        return Err(ApiError::invalid("message", "Gift message is limited to 140 characters"));
    }
    Ok(t)
}

struct Priced {
    offer: Offer,
    currency: &'static str,
    price: i64,
    owned_lines: Vec<String>,
}

async fn char_owned(st: &AppState, account_id: u32, guid: u32) -> ApiResult<Option<(String, bool, i64)>> {
    Ok(sqlx::query(&st.db.sql("SELECT name, online, level FROM {chars}.characters WHERE guid = ? AND account = ?"))
        .bind(guid)
        .bind(account_id)
        .fetch_optional(&st.db.pool)
        .await?
        .map(|r| (r.s("name"), r.i("online") != 0, r.i("level"))))
}

/// Recipient account of a gift, by character name on this realm (never the account name: privacy, §8.3).
async fn gift_recipient(st: &AppState, name: &str) -> ApiResult<Option<(u32, String)>> {
    if name.is_empty() || name.chars().count() > 12 || !name.chars().all(char::is_alphabetic) {
        return Ok(None);
    }
    Ok(
        sqlx::query(&st.db.sql("SELECT account, name FROM {chars}.characters WHERE name = ? AND account <> 0 LIMIT 1"))
            .bind(name)
            .fetch_optional(&st.db.pool)
            .await?
            .map(|r| (r.i("account") as u32, r.s("name"))),
    )
}

async fn already_bought(tx: &mut Tx<'_>, st: &AppState, account_id: u32, sku: &str) -> ApiResult<i64> {
    let r = sqlx::query(&st.db.sql(
        "SELECT CAST(COALESCE(SUM(l.count), 0) AS SIGNED) AS n FROM {auth}.shop_order_line l JOIN {auth}.shop_order o ON o.id = l.order_id \
         WHERE o.account_id = ? AND l.sku = ? AND o.state NOT IN ('cancelled', 'refunded') AND l.state <> 'refunded'",
    ))
    .bind(account_id)
    .bind(sku)
    .fetch_one(&mut **tx)
    .await?;
    Ok(r.i("n"))
}

async fn owned_in_tx(tx: &mut Tx<'_>, st: &AppState, account_id: u32) -> ApiResult<HashSet<i64>> {
    Ok(sqlx::query(&st.db.sql("SELECT item_id FROM {chars}.account_vanity_collection WHERE account_id = ?"))
        .bind(account_id)
        .fetch_all(&mut **tx)
        .await?
        .iter()
        .map(|r| r.i("item_id"))
        .collect())
}

/// Split a bundle price over its non-owned lines in proportion to their list prices (remainder on the first line),
/// so a later per-line refund returns exactly what was paid.
fn allocate(total: i64, weights: &[i64]) -> Vec<i64> {
    if weights.is_empty() {
        return vec![];
    }
    let sum: i64 = weights.iter().map(|w| (*w).max(1)).sum();
    let mut out: Vec<i64> = weights.iter().map(|w| total * (*w).max(1) / sum).collect();
    let rest = total - out.iter().sum::<i64>();
    out[0] += rest;
    out
}

/// Spec §8.1. Returns (created, order JSON); `created = false` is an idempotent replay of the same idemKey.
pub async fn place_order(st: &AppState, ctx: &Ctx, b: &CreateBody) -> ApiResult<(bool, Value)> {
    require_enabled(st)?;
    let idem = b.idem_key.clone().unwrap_or_default();
    if !valid_idem(&idem) {
        return Err(ApiError::invalid("idemKey", "idemKey must be 8-64 characters (a UUID)"));
    }
    if let Some(existing) = order_by_idem(st, ctx.account_id, &idem).await? {
        return Ok((false, order_json(st, &existing, ctx.account_id).await?));
    }
    if b.lines.is_empty() || b.lines.len() > st.cfg.shop.max_lines {
        return Err(ApiError::invalid("lines", format!("An order has 1-{} lines", st.cfg.shop.max_lines)));
    }
    if ctx.actor_kind == "player" {
        require_not_banned(st, ctx.account_id).await?;
    }
    // gift recipient (resolved before the transaction; re-checked at delivery by the worldserver)
    let mut gift: Option<(u32, String, String)> = None;
    if let Some(g) = b.gift.as_ref() {
        let name = g.to_character.as_deref().unwrap_or("").trim().to_string();
        let msg = clean_message(g.message.as_deref().unwrap_or(""))?;
        let (acc, cname) = gift_recipient(st, &name)
            .await?
            .ok_or_else(|| ApiError::invalid("toCharacter", "No character with that name on this realm"))?;
        if acc == ctx.account_id {
            return Err(err("gift_not_allowed", "You cannot send a gift to your own account"));
        }
        if crate::routes::active_ban(st, acc).await?.is_some() {
            return Err(err("gift_not_allowed", "That character cannot receive gifts right now"));
        }
        gift = Some((acc, cname, msg));
    }
    let target_guid = b.target.as_ref().and_then(|t| t.guid);
    let mut target_name = None;
    if let Some(g) = target_guid {
        let (name, _online, _lvl) = char_owned(st, ctx.account_id, g)
            .await?
            .ok_or_else(|| ApiError::invalid("target", "That character is not yours"))?;
        target_name = Some(name);
    }
    // fresh catalog rows (not the cache): prices are decided by the DB at purchase time (§4.1, §8.1 step 2)
    let cat = catalog::load(st).await?;
    let t = now();
    let order_id = ulid::new();
    let mut tx = st.db.pool.begin().await?;
    let ins = sqlx::query(&st.db.sql(
        "INSERT INTO {auth}.shop_order (id, account_id, idem_key, surface, realm_id, target_guid, gift_to_account, gift_message, state, total_dp, total_vp) \
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'created', 0, 0)",
    ))
    .bind(&order_id)
    .bind(ctx.account_id)
    .bind(&idem)
    .bind(ctx.surface)
    .bind(st.cfg.realm.id)
    .bind(target_guid)
    .bind(gift.as_ref().map(|g| g.0))
    .bind(gift.as_ref().map(|g| g.2.clone()).filter(|m| !m.is_empty()))
    .execute(&mut *tx)
    .await;
    if let Err(e) = ins {
        if is_duplicate(&e) {
            drop(tx);
            let existing = order_by_idem(st, ctx.account_id, &idem)
                .await?
                .ok_or_else(|| err("internal", "order replay lookup failed"))?;
            return Ok((false, order_json(st, &existing, ctx.account_id).await?));
        }
        return Err(e.into());
    }
    let owner = gift.as_ref().map_or(ctx.account_id, |g| g.0);
    let owned = owned_in_tx(&mut tx, st, owner).await?;
    let priced = price_lines(&mut tx, st, &cat, ctx, b, &owned, gift.is_some(), target_guid, t).await?;
    let total_dp: i64 = priced.iter().filter(|p| p.currency == "DP").map(|p| p.price).sum();
    let total_vp: i64 = priced.iter().filter(|p| p.currency == "VP").map(|p| p.price).sum();
    // self-set monthly limit (§13.5 #20)
    if ctx.actor_kind == "player" && total_dp > 0 {
        if let Some(lim) = super::wallet::monthly_limit(st, ctx.account_id).await? {
            let spent = super::wallet::spent_this_month(st, ctx.account_id).await?;
            if spent + total_dp > lim {
                return Err(err(
                    "limit_reached",
                    format!("This order would pass your monthly limit of {lim} DP ({spent} DP spent this month)"),
                ));
            }
        }
    }
    let reason = if gift.is_some() { "gift_sent" } else { "purchase" };
    if total_dp > 0 || total_vp > 0 {
        // §8.1 step 3: the conditional debit (assignments run left to right: promo_dp first, from the old dp)
        let r = sqlx::query(&st.db.sql(
            "UPDATE {auth}.shop_wallet SET promo_dp = LEAST(promo_dp, GREATEST(dp - ?, 0)), dp = dp - ?, vp = vp - ?, version = version + 1 \
             WHERE account_id = ? AND locked = 0 AND dp >= ? AND vp >= ?",
        ))
        .bind(total_dp)
        .bind(total_dp)
        .bind(total_vp)
        .bind(ctx.account_id)
        .bind(total_dp)
        .bind(total_vp)
        .execute(&mut *tx)
        .await?;
        if r.rows_affected() != 1 {
            let w = sqlx::query(&st.db.sql("SELECT dp, vp, locked FROM {auth}.shop_wallet WHERE account_id = ?"))
                .bind(ctx.account_id)
                .fetch_optional(&mut *tx)
                .await?;
            drop(tx); // rollback: the order row disappears, a retry with the same key may succeed later
            if w.as_ref().is_some_and(|w| w.i("locked") != 0) {
                return Err(err("wallet_locked", "Your wallet is locked; contact a Game Master"));
            }
            let (dp, vp) = w.map_or((0, 0), |w| (w.i("dp"), w.i("vp")));
            let short = if dp < total_dp {
                format!("{} DP", total_dp - dp)
            } else {
                format!("{} VP", total_vp - vp)
            };
            return Err(err("insufficient_funds", format!("Not enough points: {short} missing")));
        }
        let bal = sqlx::query(&st.db.sql("SELECT dp, vp FROM {auth}.shop_wallet WHERE account_id = ?"))
            .bind(ctx.account_id)
            .fetch_one(&mut *tx)
            .await?;
        if total_dp > 0 {
            ledger_tx(
                &mut tx,
                st,
                LedgerRow {
                    account_id: ctx.account_id,
                    currency: "DP",
                    delta: -total_dp,
                    balance_after: bal.i("dp"),
                    reason,
                    order_id: Some(&order_id),
                    payment_id: None,
                    actor: &ctx.actor,
                    note: None,
                },
            )
            .await?;
        }
        if total_vp > 0 {
            ledger_tx(
                &mut tx,
                st,
                LedgerRow {
                    account_id: ctx.account_id,
                    currency: "VP",
                    delta: -total_vp,
                    balance_after: bal.i("vp"),
                    reason,
                    order_id: Some(&order_id),
                    payment_id: None,
                    actor: &ctx.actor,
                    note: None,
                },
            )
            .await?;
        }
    }
    // order lines (bundles expanded: owned lines skipped_owned, price split over the rest)
    let mut line_no: u16 = 0;
    for p in &priced {
        let mut rows: Vec<(&Offer, i64, &'static str)> = vec![];
        if p.offer.kind == "bundle" && !p.offer.lines.is_empty() {
            let children: Vec<&Offer> = p.offer.lines.iter().filter_map(|l| cat.offer(l)).collect();
            let paying: Vec<&&Offer> = children.iter().filter(|c| !p.owned_lines.contains(&c.sku)).collect();
            let shares = allocate(p.price, &paying.iter().map(|c| c.price_dp.unwrap_or(1)).collect::<Vec<_>>());
            let mut si = 0;
            for c in &children {
                if p.owned_lines.contains(&c.sku) {
                    rows.push((c, 0, "skipped_owned"));
                } else {
                    rows.push((c, shares[si], "pending"));
                    si += 1;
                }
            }
        } else {
            rows.push((&p.offer, p.price, "pending"));
        }
        for (o, price, state) in rows {
            line_no += 1;
            let (pdp, pvp) = if p.currency == "VP" { (0, price) } else { (price, 0) };
            sqlx::query(
                &st.db.sql(
                    "INSERT INTO {auth}.shop_order_line (order_id, line_no, sku, kind, item_id, count, price_dp, price_vp, state, detail) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ),
            )
            .bind(&order_id)
            .bind(line_no)
            .bind(&o.sku)
            .bind(&o.kind)
            .bind(o.item_id)
            .bind(o.item_count)
            .bind(pdp)
            .bind(pvp)
            .bind(state)
            .bind((p.offer.sku != o.sku).then(|| format!("bundle {}", p.offer.sku)))
            .execute(&mut *tx)
            .await?;
        }
    }
    sqlx::query(
        &st.db
            .sql("UPDATE {auth}.shop_order SET state = 'paid', total_dp = ?, total_vp = ?, paid_at = UTC_TIMESTAMP() WHERE id = ?"),
    )
    .bind(total_dp)
    .bind(total_vp)
    .bind(&order_id)
    .execute(&mut *tx)
    .await?;
    let detail = json!({
        "lines": priced.iter().map(|p| json!({"sku": p.offer.sku, "currency": p.currency, "price": p.price, "ownedLines": p.owned_lines})).collect::<Vec<_>>(),
        "totalDp": total_dp, "totalVp": total_vp, "surface": ctx.surface, "idemKey": idem,
        "target": target_name, "giftTo": gift.as_ref().map(|g| g.1.clone()), "free": ctx.free,
    });
    audit_tx(&mut tx, st, Some(ctx.account_id), ctx.actor_kind, "order.create", Some(&order_id), detail).await?;
    tx.commit().await?;
    let o = order_row(st, &order_id).await?.ok_or_else(|| err("internal", "order vanished"))?;
    Ok((true, order_json(st, &o, ctx.account_id).await?))
}

#[allow(clippy::too_many_arguments)]
async fn price_lines(
    tx: &mut Tx<'_>,
    st: &AppState,
    cat: &Catalog,
    ctx: &Ctx,
    b: &CreateBody,
    owned: &HashSet<i64>,
    is_gift: bool,
    target: Option<u32>,
    t: i64,
) -> ApiResult<Vec<Priced>> {
    let mut out: Vec<Priced> = vec![];
    let mut seen_items: HashSet<i64> = HashSet::new();
    let mut counts: HashMap<String, i64> = HashMap::new();
    for l in &b.lines {
        let o = cat.offer(&l.sku).filter(|o| cat.listed(o, t)).ok_or_else(|| catalog::not_sold(&l.sku))?.clone();
        if o.kind == "points" {
            return Err(err("not_sold", "Point packs are bought on the Points page"));
        }
        if is_gift && (!o.flag("gift_ok") || o.kind == "service") {
            return Err(err("gift_not_allowed", format!("{} cannot be sent as a gift", o.name)));
        }
        if o.kind == "service" && target.is_none() {
            return Err(ApiError::invalid("target", format!("Pick the character for {}", o.name)));
        }
        let p = cat.price(&o, t, owned, &st.cfg.shop);
        // collection items: never twice (P20-D5), also not twice within one order
        let mut items: Vec<i64> = vec![];
        if o.is_collection() {
            items.extend(o.item_id);
        }
        for ls in &o.lines {
            if let Some(lo) = cat.offer(ls) {
                if lo.is_collection() && !p.owned_lines.contains(ls) {
                    items.extend(lo.item_id);
                }
            }
        }
        if o.is_collection() && o.item_id.is_some_and(|i| owned.contains(&i)) {
            return Err(err("owned", format!("{} is already in {} collection", o.name, if is_gift { "their" } else { "your" })));
        }
        if o.kind == "bundle" && !o.lines.is_empty() && p.owned_lines.len() >= o.lines.len() {
            return Err(err("owned", format!("Every item of {} is already owned", o.name)));
        }
        for i in items {
            if !seen_items.insert(i) {
                return Err(err("owned", format!("{} is in this order twice", o.name)));
            }
        }
        if let Some(max) = o.max_per_account {
            if !counts.contains_key(&o.sku) {
                let n = already_bought(tx, st, ctx.account_id, &o.sku).await?;
                counts.insert(o.sku.clone(), n);
            }
            let c = counts.get_mut(&o.sku).expect("inserted above");
            *c += o.item_count.max(1);
            if *c > max * o.item_count.max(1) {
                return Err(err("limit_reached", format!("{} is limited to {max} per account", o.name)));
            }
        }
        let want_vp = l.currency.as_deref() == Some("VP");
        let (currency, price) = match (want_vp, p.dp, p.vp) {
            (_, _, _) if ctx.free => ("DP", 0),
            (false, Some(dp), _) => ("DP", dp),
            (true, _, Some(vp)) => ("VP", vp),
            (false, None, Some(vp)) if l.currency.is_none() => ("VP", vp),
            _ => return Err(err("not_sold", format!("{} is not sold for {}", o.name, if want_vp { "VP" } else { "DP" }))),
        };
        out.push(Priced {
            owned_lines: p.owned_lines.clone(),
            offer: o,
            currency,
            price,
        });
    }
    Ok(out)
}

pub async fn order_by_idem(st: &AppState, account_id: u32, idem: &str) -> ApiResult<Option<sqlx::mysql::MySqlRow>> {
    Ok(sqlx::query(&st.db.sql(&format!("{ORDER_SELECT} WHERE account_id = ? AND idem_key = ?")))
        .bind(account_id)
        .bind(idem)
        .fetch_optional(&st.db.pool)
        .await?)
}

const ORDER_SELECT: &str = "SELECT id, account_id, idem_key, surface, realm_id, target_guid, gift_to_account, gift_message, state, total_dp, total_vp, \
     CAST(UNIX_TIMESTAMP(created_at) AS SIGNED) AS created, CAST(UNIX_TIMESTAMP(paid_at) AS SIGNED) AS paid, CAST(UNIX_TIMESTAMP(delivered_at) AS SIGNED) AS delivered \
     FROM {auth}.shop_order";

pub async fn order_row(st: &AppState, id: &str) -> ApiResult<Option<sqlx::mysql::MySqlRow>> {
    Ok(sqlx::query(&st.db.sql(&format!("{ORDER_SELECT} WHERE id = ?")))
        .bind(id)
        .fetch_optional(&st.db.pool)
        .await?)
}

/// Order JSON as seen by `viewer` (the buyer, or the gift recipient).
pub async fn order_json(st: &AppState, r: &sqlx::mysql::MySqlRow, viewer: u32) -> ApiResult<Value> {
    let id = r.s("id");
    let cat = catalog::snapshot(st).await?;
    let lines = sqlx::query(&st.db.sql(
        "SELECT line_no, sku, kind, item_id, count, price_dp, price_vp, state, CAST(UNIX_TIMESTAMP(delivered_at) AS SIGNED) AS d, detail FROM {auth}.shop_order_line WHERE order_id = ? ORDER BY line_no",
    ))
    .bind(&id)
    .fetch_all(&st.db.pool)
    .await?;
    let created = r.i("created");
    let state = r.s("state");
    let buyer = r.i("account_id") as u32 == viewer;
    let t = now();
    let is_gift = r.oi("gift_to_account").is_some();
    let audit = sqlx::query(
        &st.db
            .sql("SELECT detail FROM {auth}.shop_audit WHERE order_id = ? AND action = 'order.create' ORDER BY id LIMIT 1"),
    )
    .bind(&id)
    .fetch_optional(&st.db.pool)
    .await?
    .and_then(|a| a.os("detail"))
    .and_then(|d| serde_json::from_str::<Value>(&d).ok())
    .unwrap_or(Value::Null);
    let target_name = match r.oi("target_guid") {
        Some(g) => sqlx::query(&st.db.sql("SELECT name FROM {chars}.characters WHERE guid = ?"))
            .bind(g)
            .fetch_optional(&st.db.pool)
            .await?
            .map(|x| x.s("name")),
        None => None,
    };
    let paid = r.oi("paid").unwrap_or(created);
    let line_json: Vec<Value> = lines
        .iter()
        .map(|l| {
            let sku = l.s("sku");
            let o = cat.offer(&sku);
            let refundable = o.is_some_and(|o| o.flag("refund_ok"));
            json!({"lineNo": l.i("line_no"), "sku": sku, "kind": l.s("kind"), "itemId": l.oi("item_id"), "count": l.i("count"),
                   "name": o.map(|o| o.name.clone()).unwrap_or_else(|| sku.clone()), "icon": o.and_then(|o| o.icon.clone()), "quality": o.map(|o| o.quality),
                   "priceDp": l.i("price_dp"), "priceVp": l.i("price_vp"), "state": l.s("state"), "deliveredAt": l.oi("d").map(iso), "detail": l.os("detail"),
                   "refundable": refundable})
        })
        .collect();
    let any_refundable_line = lines
        .iter()
        .any(|l| matches!(l.s("state").as_str(), "delivered" | "mailed") && cat.offer(&l.s("sku")).is_some_and(|o| o.flag("refund_ok")));
    let can_cancel = buyer && matches!(state.as_str(), "created" | "paid") && r.s("surface") != "gm" && t < created + st.cfg.shop.cancel_secs;
    let can_refund = buyer && !is_gift && matches!(state.as_str(), "delivered" | "partially_delivered") && t < paid + st.cfg.shop.refund_days * 86400 && any_refundable_line;
    let can_resend = buyer && matches!(state.as_str(), "failed" | "partially_delivered") && lines.iter().any(|l| l.s("state") == "failed");
    Ok(json!({
        "id": id, "state": state, "surface": r.s("surface"), "createdAt": iso(created), "paidAt": r.oi("paid").map(iso), "deliveredAt": r.oi("delivered").map(iso),
        "totalDp": r.i("total_dp"), "totalVp": r.i("total_vp"),
        "target": r.oi("target_guid").map(|g| json!({"guid": g, "name": target_name})),
        "gift": is_gift.then(|| json!({"toCharacter": if buyer { audit["giftTo"].clone() } else { Value::Null }, "message": r.os("gift_message"), "from": if buyer { Value::Null } else { json!(target_name) }})),
        "lines": line_json,
        "canCancel": can_cancel, "cancelUntil": can_cancel.then(|| iso(created + st.cfg.shop.cancel_secs)), "cancellableUntil": can_cancel.then(|| iso(created + st.cfg.shop.cancel_secs)),
        "canRequestRefund": can_refund, "refundUntil": can_refund.then(|| iso(paid + st.cfg.shop.refund_days * 86400)),
        "canResend": can_resend,
    }))
}

/// POST /v1/shop/orders {lines:[{sku}], target?:{guid}, gift?:{toCharacter,message}, idemKey}
pub async fn create(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, JsonBody(b): JsonBody<CreateBody>) -> ApiResult<Response> {
    require_enabled(&st)?;
    // idempotent replays are answered before the rate limit (a retry storm of one order never locks the account out)
    if let Some(k) = b.idem_key.as_deref().filter(|k| valid_idem(k)) {
        if let Some(existing) = order_by_idem(&st, s.account_id, k).await? {
            return Ok((StatusCode::OK, Json(order_json(&st, &existing, s.account_id).await?)).into_response());
        }
    }
    super::limit(&st, &format!("shop-order:{}", s.account_id), st.cfg.shop.limits.orders_per_hour, 3600)?;
    let ctx = Ctx {
        account_id: s.account_id,
        actor: actor(&s),
        actor_kind: "player",
        surface: surface(&s),
        free: false,
    };
    let (created, o) = place_order(&st, &ctx, &b).await?;
    if created {
        audit(
            &st,
            Some(s.account_id),
            "shop.order",
            ip,
            Some(&format!("{} {} DP", o["id"].as_str().unwrap_or(""), o["totalDp"])),
        )
        .await;
    }
    Ok((if created { StatusCode::CREATED } else { StatusCode::OK }, Json(o)).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct ListQuery {
    page: Option<u32>,
    state: Option<String>,
}

/// GET /v1/shop/orders?page=&state= (20 per page, newest first)
pub async fn list(State(st): State<AppState>, AnyAuth(s): AnyAuth, Query(q): Query<ListQuery>) -> ApiResult<Response> {
    require_enabled(&st)?;
    let page = q.page.unwrap_or(1).clamp(1, 500);
    let state = q.state.filter(|x| !x.is_empty());
    let rows = sqlx::query(&st.db.sql(&format!(
        "{ORDER_SELECT} WHERE account_id = ? AND (? IS NULL OR state = ?) ORDER BY id DESC LIMIT 21 OFFSET ?"
    )))
    .bind(s.account_id)
    .bind(&state)
    .bind(&state)
    .bind((page - 1) * 20)
    .fetch_all(&st.db.pool)
    .await?;
    let mut items = vec![];
    for r in rows.iter().take(20) {
        items.push(order_json(&st, r, s.account_id).await?);
    }
    Ok(Json(json!({"page": page, "hasMore": rows.len() > 20, "items": items, "spentThisMonth": super::wallet::spent_this_month(&st, s.account_id).await?})).into_response())
}

async fn own_order(st: &AppState, account_id: u32, id: &str) -> ApiResult<sqlx::mysql::MySqlRow> {
    if !ulid::valid(id) {
        return Err(ApiError::not_found());
    }
    let r = order_row(st, id).await?.ok_or_else(ApiError::not_found)?;
    if r.i("account_id") as u32 != account_id && r.oi("gift_to_account") != Some(i64::from(account_id)) {
        return Err(ApiError::not_found());
    }
    Ok(r)
}

/// GET /v1/shop/orders/{id} (buyer or gift recipient)
pub async fn get_one(State(st): State<AppState>, AnyAuth(s): AnyAuth, Path(id): Path<String>) -> ApiResult<Response> {
    require_enabled(&st)?;
    let r = own_order(&st, s.account_id, &id).await?;
    Ok(Json(order_json(&st, &r, s.account_id).await?).into_response())
}

/// Refund an order's not-yet-refunded lines back to the buyer's wallet (DP and VP), mark them refunded.
/// `only_lines` = None → every line. Returns (dp, vp) refunded.
pub async fn refund_lines_tx(tx: &mut Tx<'_>, st: &AppState, order_id: &str, buyer: u32, only_lines: Option<&[i64]>, actor: &str, note: &str) -> ApiResult<(i64, i64)> {
    let lines = sqlx::query(
        &st.db
            .sql("SELECT line_no, price_dp, price_vp, state FROM {auth}.shop_order_line WHERE order_id = ? FOR UPDATE"),
    )
    .bind(order_id)
    .fetch_all(&mut **tx)
    .await?;
    let (mut dp, mut vp) = (0, 0);
    for l in &lines {
        let n = l.i("line_no");
        if l.s("state") == "refunded" || only_lines.is_some_and(|o| !o.contains(&n)) {
            continue;
        }
        dp += l.i("price_dp");
        vp += l.i("price_vp");
        sqlx::query(
            &st.db
                .sql("UPDATE {auth}.shop_order_line SET state = 'refunded', detail = ? WHERE order_id = ? AND line_no = ?"),
        )
        .bind(note.chars().take(255).collect::<String>())
        .bind(order_id)
        .bind(n)
        .execute(&mut **tx)
        .await?;
    }
    let mut w = lock_wallet(tx, st, buyer).await?;
    credit_dp(tx, st, buyer, &mut w, dp, false, "refund", Some(order_id), None, actor, Some(note)).await?;
    credit_vp(tx, st, buyer, &mut w, vp, "refund", Some(order_id), actor, Some(note)).await?;
    Ok((dp, vp))
}

/// POST /v1/shop/orders/{id}/cancel — §8.5 undo: within shop.cancel_secs, before the worldserver claimed it.
pub async fn cancel(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, Path(id): Path<String>) -> ApiResult<Response> {
    require_enabled(&st)?;
    let r = own_order(&st, s.account_id, &id).await?;
    if r.i("account_id") as u32 != s.account_id {
        return Err(ApiError::not_found());
    }
    let mut tx = st.db.pool.begin().await?;
    // the worldserver claims with UPDATE … SET state='delivering' WHERE state='paid': whichever commits first wins
    let u = sqlx::query(&st.db.sql(
        "UPDATE {auth}.shop_order SET state = 'cancelled' WHERE id = ? AND account_id = ? AND surface <> 'gm' AND state IN ('created', 'paid') AND created_at > UTC_TIMESTAMP() - INTERVAL ? SECOND",
    ))
    .bind(&id)
    .bind(s.account_id)
    .bind(st.cfg.shop.cancel_secs)
    .execute(&mut *tx)
    .await?;
    if u.rows_affected() != 1 {
        return Err(err("not_cancellable", "This order can no longer be cancelled (already delivering or past the undo window)"));
    }
    let (dp, vp) = refund_lines_tx(&mut tx, &st, &id, s.account_id, None, &actor(&s), "cancelled within the undo window").await?;
    notice_tx(&mut tx, &st, s.account_id, "refund", Some(&id), None).await?;
    audit_tx(&mut tx, &st, Some(s.account_id), "player", "order.cancel", Some(&id), json!({"dp": dp, "vp": vp})).await?;
    tx.commit().await?;
    audit(&st, Some(s.account_id), "shop.cancel", ip, Some(&id)).await;
    let r = order_row(&st, &id).await?.ok_or_else(ApiError::not_found)?;
    Ok(Json(order_json(&st, &r, s.account_id).await?).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct RefundReqBody {
    lines: Option<Vec<i64>>,
    reason: Option<String>,
}

/// POST /v1/shop/orders/{id}/refund-request {lines?, reason} — §8.6: within shop.refund_days for delivered, refundable
/// lines; a GM decides (admin refund / `.shop refund`).
pub async fn refund_request(
    State(st): State<AppState>,
    ClientIp(ip): ClientIp,
    AnyAuth(s): AnyAuth,
    Path(id): Path<String>,
    JsonBody(b): JsonBody<RefundReqBody>,
) -> ApiResult<Response> {
    require_enabled(&st)?;
    let r = own_order(&st, s.account_id, &id).await?;
    let o = order_json(&st, &r, s.account_id).await?;
    if o["canRequestRefund"] != json!(true) {
        return Err(err(
            "not_eligible",
            "This order cannot be refunded (gift, not delivered yet, not refundable, or older than the refund window)",
        ));
    }
    let reason: String = b.reason.unwrap_or_default().trim().chars().filter(|c| !c.is_control()).take(255).collect();
    if reason.chars().count() < 3 {
        return Err(ApiError::invalid("reason", "Tell us briefly why (3-255 characters)"));
    }
    super::limit(&st, &format!("shop-refund:{}", s.account_id), st.cfg.shop.limits.refund_requests_per_day, 86_400)?;
    let eligible: Vec<i64> = o["lines"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|l| l["refundable"] == json!(true) && matches!(l["state"].as_str(), Some("delivered" | "mailed")))
        .filter_map(|l| l["lineNo"].as_i64())
        .collect();
    let lines: Vec<i64> = match b.lines {
        Some(ls) => ls.into_iter().filter(|n| eligible.contains(n)).collect(),
        None => eligible,
    };
    if lines.is_empty() {
        return Err(ApiError::invalid("lines", "None of these lines can be refunded"));
    }
    let mut tx = st.db.pool.begin().await?;
    let u = sqlx::query(
        &st.db
            .sql("UPDATE {auth}.shop_order SET state = 'refund_requested' WHERE id = ? AND account_id = ? AND state IN ('delivered', 'partially_delivered')"),
    )
    .bind(&id)
    .bind(s.account_id)
    .execute(&mut *tx)
    .await?;
    if u.rows_affected() != 1 {
        return Err(err("not_eligible", "This order cannot be refunded right now"));
    }
    audit_tx(
        &mut tx,
        &st,
        Some(s.account_id),
        "player",
        "order.refund_request",
        Some(&id),
        json!({"lines": lines, "reason": reason, "previousState": o["state"]}),
    )
    .await?;
    tx.commit().await?;
    audit(&st, Some(s.account_id), "shop.refund_request", ip, Some(&id)).await;
    let r = order_row(&st, &id).await?.ok_or_else(ApiError::not_found)?;
    Ok((StatusCode::ACCEPTED, Json(order_json(&st, &r, s.account_id).await?)).into_response())
}

/// POST /v1/shop/orders/{id}/resend — "re-send" (§13.5 #12): failed lines go back to `pending` and the order to
/// `paid`, so the worldserver's delivery worker tries again (the player-side twin of `.shop redeliver`).
pub async fn resend(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, Path(id): Path<String>) -> ApiResult<Response> {
    require_enabled(&st)?;
    let r = own_order(&st, s.account_id, &id).await?;
    if r.i("account_id") as u32 != s.account_id {
        return Err(ApiError::not_found());
    }
    super::limit(&st, &format!("shop-resend:{}", s.account_id), 5, 86_400)?;
    let mut tx = st.db.pool.begin().await?;
    let n = sqlx::query(
        &st.db
            .sql("UPDATE {auth}.shop_order_line SET state = 'pending', detail = 'resend requested' WHERE order_id = ? AND state = 'failed'"),
    )
    .bind(&id)
    .execute(&mut *tx)
    .await?
    .rows_affected();
    let u = sqlx::query(
        &st.db
            .sql("UPDATE {auth}.shop_order SET state = 'paid' WHERE id = ? AND state IN ('failed', 'partially_delivered')"),
    )
    .bind(&id)
    .execute(&mut *tx)
    .await?;
    if n == 0 || u.rows_affected() != 1 {
        return Err(err("not_eligible", "Nothing to re-send: no failed lines"));
    }
    audit_tx(&mut tx, &st, Some(s.account_id), "player", "order.resend", Some(&id), json!({"lines": n})).await?;
    tx.commit().await?;
    audit(&st, Some(s.account_id), "shop.resend", ip, Some(&id)).await;
    let r = order_row(&st, &id).await?.ok_or_else(ApiError::not_found)?;
    Ok((StatusCode::ACCEPTED, Json(order_json(&st, &r, s.account_id).await?)).into_response())
}

/// GET /v1/shop/gifts — gifts received (sender shown by the character they chose, never the account).
pub async fn gifts_received(State(st): State<AppState>, AnyAuth(s): AnyAuth, Query(q): Query<ListQuery>) -> ApiResult<Response> {
    require_enabled(&st)?;
    let page = q.page.unwrap_or(1).clamp(1, 500);
    let rows = sqlx::query(&st.db.sql(&format!(
        "{ORDER_SELECT} WHERE gift_to_account = ? AND state NOT IN ('created', 'cancelled') ORDER BY id DESC LIMIT 21 OFFSET ?"
    )))
    .bind(s.account_id)
    .bind((page - 1) * 20)
    .fetch_all(&st.db.pool)
    .await?;
    let mut items = vec![];
    for r in rows.iter().take(20) {
        items.push(order_json(&st, r, s.account_id).await?);
    }
    Ok(Json(json!({"page": page, "hasMore": rows.len() > 20, "items": items})).into_response())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn allocation_is_exact_and_proportional() {
        assert_eq!(allocate(1000, &[500, 500]), vec![500, 500]);
        assert_eq!(allocate(1001, &[1, 1, 1]), vec![335, 333, 333]);
        assert_eq!(allocate(0, &[10, 20]), vec![0, 0]);
        assert_eq!(allocate(900, &[100, 200]).iter().sum::<i64>(), 900);
        assert!(allocate(5, &[]).is_empty());
    }

    #[test]
    fn gift_messages_are_cleaned_and_capped() {
        assert_eq!(clean_message("  Happy |cffff0000birthday|r!\n ").unwrap(), "Happy cffff0000birthdayr!");
        assert!(clean_message(&"x".repeat(141)).is_err());
        assert_eq!(clean_message(&"é".repeat(140)).unwrap().chars().count(), 140);
    }
}
