//! P20 shop (docs/systems/P20-shop-spec.md §8, §9, §11): catalog, wallet + append-only ledger, orders through the one
//! §8.1 purchase transaction, wishlist, notices, point packs, payments behind a provider adapter (only the MOCK
//! provider exists), signed webhooks, staff admin and the §8.7 integrity check. bb-api never delivers: it writes
//! orders/ledger rows and the worldserver's delivery worker does the rest (§8.2).
//!
//! Schemas: catalog tables in `{world}`, money tables in `{auth}`, ownership in `{chars}.account_vanity_collection`
//! (all created by the core migrations, P20.3); bb-api's own helper tables in `{web}` (migrations/0002_shop.sql).

pub mod admin;
pub mod catalog;
pub mod fixtures;
pub mod integrity;
pub mod mock;
pub mod orders;
pub mod payments;
pub mod pricing;
pub mod provider;
pub mod ulid;
pub mod vote;
pub mod wallet;

use crate::auth::{gm_level, AnyAuth, Session, Via};
use crate::error::{ApiError, ApiResult};
use crate::AppState;
use axum::extract::FromRequestParts;
use axum::http::request::Parts;
use axum::http::StatusCode;
use axum::routing::{get, post, put};
use axum::Router;
use serde_json::Value;
use std::sync::{Arc, Mutex};

/// In-memory shop state (catalog snapshot cache, payment provider, last integrity result).
pub struct ShopState {
    pub catalog: tokio::sync::Mutex<Option<Arc<catalog::Catalog>>>,
    pub provider: Option<Arc<dyn provider::PaymentProvider>>,
    /// Webhook key of the mock provider (only when provider = "mock"): the TEST page signs its self-webhooks with it.
    pub mock_key: Option<[u8; 32]>,
    pub last_integrity: Mutex<Option<Value>>,
}

impl ShopState {
    pub fn new(cfg: &crate::config::Config, db: &crate::db::Db, mock_key: [u8; 32]) -> Self {
        let mock = cfg.shop.payments.provider == "mock";
        let provider: Option<Arc<dyn provider::PaymentProvider>> = if mock {
            Some(Arc::new(provider::MockProvider::new(db.clone(), mock_key, cfg)))
        } else {
            None
        };
        Self {
            catalog: tokio::sync::Mutex::new(None),
            provider,
            mock_key: mock.then_some(mock_key),
            last_integrity: Mutex::new(None),
        }
    }
}

/// Stable shop error codes (spec §10.3, shared by all surfaces).
pub fn err(code: &'static str, message: impl Into<String>) -> ApiError {
    let status = match code {
        "shop_disabled" | "payments_unavailable" => StatusCode::SERVICE_UNAVAILABLE,
        "not_eligible" | "wallet_locked" => StatusCode::FORBIDDEN,
        "not_sold" => StatusCode::NOT_FOUND,
        "rate_limited" => StatusCode::TOO_MANY_REQUESTS,
        "internal" => StatusCode::SERVICE_UNAVAILABLE,
        "invalid_signature" => StatusCode::BAD_REQUEST,
        _ => StatusCode::CONFLICT, // insufficient_funds, owned, limit_reached, gift_not_allowed, target_offline_required …
    };
    ApiError::new(status, code, message)
}

pub fn require_enabled(st: &AppState) -> ApiResult<()> {
    if st.cfg.shop.enabled {
        Ok(())
    } else {
        Err(err("shop_disabled", "The shop is not enabled on this realm"))
    }
}

/// Optional session for public reads (catalog/offer detail add owned + wishlist flags when signed in).
pub struct OptAuth(pub Option<Session>);

impl FromRequestParts<AppState> for OptAuth {
    type Rejection = ApiError;
    async fn from_request_parts(parts: &mut Parts, st: &AppState) -> Result<Self, Self::Rejection> {
        let has_cookie = crate::auth::cookie_value(&parts.headers, st.cfg.cookie_name()).is_some();
        if !parts.headers.contains_key(axum::http::header::AUTHORIZATION) && !has_cookie {
            return Ok(OptAuth(None));
        }
        match AnyAuth::from_request_parts(parts, st).await {
            Ok(AnyAuth(s)) => Ok(OptAuth(Some(s))),
            // a stale cookie on a public page is not an error; a bad bearer token is (the launcher must re-auth)
            Err(e) if e.status == StatusCode::UNAUTHORIZED && !parts.headers.contains_key(axum::http::header::AUTHORIZATION) => Ok(OptAuth(None)),
            Err(e) => Err(e),
        }
    }
}

pub fn surface(s: &Session) -> &'static str {
    match s.via {
        Via::Cookie => "web",
        Via::Bearer => "launcher",
    }
}

pub fn actor(s: &Session) -> String {
    format!("account:{}", s.account_id)
}

/// Staff check for /v1/shop/admin/*: gmlevel ≥ shop.admin_min_gmlevel (default 3 = SEC_ADMINISTRATOR) or an account
/// named in shop.admin_accounts.
pub async fn is_staff(st: &AppState, s: &Session) -> ApiResult<bool> {
    if st.cfg.shop.admin_accounts.iter().any(|a| a.eq_ignore_ascii_case(&s.account)) {
        return Ok(true);
    }
    Ok(gm_level(st, s.account_id).await? >= i64::from(st.cfg.shop.admin_min_gmlevel.max(1)))
}

/// Suspended accounts keep a read-only shop (history visible), spec §14.
pub async fn require_not_banned(st: &AppState, account_id: u32) -> ApiResult<()> {
    if crate::routes::active_ban(st, account_id).await?.is_some() {
        return Err(err("not_eligible", "Suspended accounts can view the shop but cannot buy, gift or pay"));
    }
    Ok(())
}

/// Idempotency keys (spec §14: UUIDv4, 24 h uniqueness): 8–64 characters of [A-Za-z0-9_:-].
pub fn valid_idem(k: &str) -> bool {
    (8..=64).contains(&k.len()) && k.bytes().all(|c| c.is_ascii_alphanumeric() || matches!(c, b'-' | b'_' | b':'))
}

pub fn limit(st: &AppState, key: &str, n: u32, window: u64) -> ApiResult<()> {
    crate::routes::limit(st, key, n, window)
}

/// `shop_audit` row (inside the caller's transaction when one is passed).
pub async fn audit_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::MySql>,
    st: &AppState,
    actor_account: Option<u32>,
    kind: &str,
    action: &str,
    order_id: Option<&str>,
    detail: Value,
) -> ApiResult<()> {
    sqlx::query(
        &st.db
            .sql("INSERT INTO {auth}.shop_audit (actor_account, actor_kind, action, order_id, detail) VALUES (?, ?, ?, ?, ?)"),
    )
    .bind(actor_account)
    .bind(kind)
    .bind(action)
    .bind(order_id)
    .bind(detail.to_string())
    .execute(&mut **tx)
    .await?;
    Ok(())
}

pub fn router() -> Router<AppState> {
    Router::new()
        .route("/v1/shop/config", get(catalog::config))
        .route("/v1/shop/catalog", get(catalog::list))
        .route("/v1/shop/offers/{sku}", get(catalog::detail))
        .route("/v1/shop/offers/{sku}/preview", post(wallet::preview))
        .route("/v1/shop/search/suggest", get(catalog::suggest))
        .route("/v1/shop/packs", get(payments::packs))
        .route("/v1/shop/wallet", get(wallet::wallet).patch(wallet::patch_wallet))
        .route("/v1/shop/ledger", get(wallet::ledger))
        .route("/v1/shop/orders", get(orders::list).post(orders::create))
        .route("/v1/shop/orders/{id}", get(orders::get_one))
        .route("/v1/shop/orders/{id}/cancel", post(orders::cancel))
        .route("/v1/shop/orders/{id}/refund-request", post(orders::refund_request))
        .route("/v1/shop/orders/{id}/resend", post(orders::resend))
        .route("/v1/shop/gifts", get(orders::gifts_received))
        .route("/v1/shop/wishlist", get(wallet::wishlist))
        .route("/v1/shop/wishlist/{sku}", put(wallet::wishlist_put).delete(wallet::wishlist_delete))
        .route("/v1/shop/notices", get(wallet::notices))
        .route("/v1/shop/notices/seen", post(wallet::notices_seen))
        .route("/v1/shop/checkout", post(payments::checkout))
        .route("/v1/shop/payments", get(payments::list))
        .route("/v1/shop/payments/{id}", get(payments::get_one))
        .route("/v1/shop/mock/checkout/{session}", get(mock::page))
        .route("/v1/shop/mock/checkout/{session}/{action}", post(mock::action))
        .route("/v1/shop/admin/orders", get(admin::orders))
        .route("/v1/shop/admin/orders/{id}/refund", post(admin::refund_order))
        .route("/v1/shop/admin/orders/{id}/redeliver", post(admin::redeliver))
        .route("/v1/shop/admin/payments", get(admin::payments))
        .route("/v1/shop/admin/payments/{id}/refund", post(admin::refund_payment))
        .route("/v1/shop/admin/payments/{id}/chargeback", post(admin::chargeback_payment))
        .route("/v1/shop/admin/wallets", get(admin::wallets))
        .route("/v1/shop/admin/wallets/{account}/lock", post(admin::lock))
        .route("/v1/shop/admin/wallets/{account}/unlock", post(admin::unlock))
        .route("/v1/shop/admin/audit", get(admin::audit_log))
        .route("/v1/shop/admin/integrity", get(admin::integrity))
        .route("/v1/shop/admin/grant", post(admin::grant))
        .route("/v1/shop/admin/give", post(admin::give))
        .route("/v1/shop/admin/offers/{sku}", axum::routing::patch(admin::patch_offer))
        .route("/v1/shop/admin/rules", get(admin::rules).post(admin::add_rule))
        .route("/v1/shop/admin/promos/{id}", axum::routing::patch(admin::patch_promo))
        .route("/v1/shop/admin/wipe-test", post(admin::wipe_test))
        .route("/v1/shop/vote", get(vote::status))
        .route("/v1/shop/vote/{site}/start", post(vote::start))
        .route("/v1/shop/admin/vote/sites", get(vote::admin_list).post(vote::admin_create))
        .route("/v1/shop/admin/vote/sites/{id}", axum::routing::patch(vote::admin_patch))
}

/// The webhook route has its own (larger) body limit and no session/CSRF (spec §11: raw body, 64 KiB).
pub fn webhook_router() -> Router<AppState> {
    Router::new()
        .route("/v1/shop/payments/webhook/{provider}", post(payments::webhook))
        .route("/v1/shop/vote/callback/{site}", get(vote::callback).post(vote::callback))
}
