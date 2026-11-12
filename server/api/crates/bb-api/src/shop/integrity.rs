//! Integrity check (spec §8.7): Σ ledger = wallet per account and currency, orders stuck in `delivering` > 10 min,
//! succeeded payments without a credit row. Mismatches are reported (API log + admin page), never fixed automatically.

use crate::db::RowExt;
use crate::error::ApiResult;
use crate::security::{iso, now};
use crate::AppState;
use serde_json::{json, Value};

pub async fn run(st: &AppState) -> ApiResult<Value> {
    let p = &st.db.pool;
    let wallets = sqlx::query(&st.db.sql(
        "SELECT a.account_id, CAST(COALESCE(w.dp, 0) AS SIGNED) AS dp, CAST(COALESCE(w.vp, 0) AS SIGNED) AS vp, CAST(a.ldp AS SIGNED) AS ldp, CAST(a.lvp AS SIGNED) AS lvp FROM \
         (SELECT account_id, SUM(CASE WHEN currency = 'DP' THEN delta ELSE 0 END) AS ldp, SUM(CASE WHEN currency = 'VP' THEN delta ELSE 0 END) AS lvp FROM {auth}.shop_ledger GROUP BY account_id \
          UNION SELECT account_id, 0, 0 FROM {auth}.shop_wallet WHERE account_id NOT IN (SELECT account_id FROM {auth}.shop_ledger)) a \
         LEFT JOIN {auth}.shop_wallet w ON w.account_id = a.account_id",
    ))
    .fetch_all(p)
    .await?;
    let mismatches: Vec<Value> = wallets
        .iter()
        .filter(|r| r.i("dp") != r.i("ldp") || r.i("vp") != r.i("lvp"))
        .map(|r| json!({"accountId": r.i("account_id"), "walletDp": r.i("dp"), "ledgerDp": r.i("ldp"), "walletVp": r.i("vp"), "ledgerVp": r.i("lvp")}))
        .collect();
    let stuck = sqlx::query(&st.db.sql(
        "SELECT id, account_id, CAST(UNIX_TIMESTAMP(COALESCE(paid_at, created_at)) AS SIGNED) AS t FROM {auth}.shop_order \
         WHERE state = 'delivering' AND COALESCE(paid_at, created_at) < UTC_TIMESTAMP() - INTERVAL 10 MINUTE ORDER BY id LIMIT 100",
    ))
    .fetch_all(p)
    .await?;
    let stuck: Vec<Value> = stuck
        .iter()
        .map(|r| json!({"orderId": r.s("id"), "accountId": r.i("account_id"), "since": iso(r.i("t"))}))
        .collect();
    let unpaid = sqlx::query(&st.db.sql(
        "SELECT pm.id, pm.account_id FROM {auth}.shop_payment pm WHERE pm.state IN ('succeeded', 'refunded', 'charged_back') \
         AND NOT EXISTS (SELECT 1 FROM {auth}.shop_ledger l WHERE l.payment_id = pm.id AND l.reason = 'payment') LIMIT 100",
    ))
    .fetch_all(p)
    .await?;
    let unpaid: Vec<Value> = unpaid.iter().map(|r| json!({"paymentId": r.s("id"), "accountId": r.i("account_id")})).collect();
    let ok = mismatches.is_empty() && stuck.is_empty() && unpaid.is_empty();
    if !ok {
        tracing::warn!(
            wallet_mismatches = mismatches.len(),
            stuck_orders = stuck.len(),
            uncredited_payments = unpaid.len(),
            "shop integrity check: MISMATCH (see /v1/shop/admin/integrity)"
        );
    } else {
        tracing::info!(wallets = wallets.len(), "shop integrity check: ok");
    }
    let out = json!({"ok": ok, "checkedAt": iso(now()), "wallets": wallets.len(), "walletMismatches": mismatches, "stuckOrders": stuck, "uncreditedPayments": unpaid});
    *st.shop.last_integrity.lock().unwrap_or_else(|e| e.into_inner()) = Some(out.clone());
    Ok(out)
}
