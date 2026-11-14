//! Payment provider adapter (spec §9.2) and the only provider built now: the MOCK (§9.3, owner decision P20-O1). A
//! real provider later = one more file implementing [`PaymentProvider`] + its webhook route; the DP amount is never
//! decided by a provider (it comes from `shop_pack`).
//!
//! Mock: checkout = a bb-api-served TEST page (`/v1/shop/mock/checkout/{session}`, shop::mock) whose buttons make bb-api
//! send itself a webhook signed `HMAC-SHA256(key, ts + "." + body)` through the normal verify path
//! (`shop::payments::handle_webhook`), random event ids, replay window `shop.payments.webhook_tolerance_secs`.
//! Sessions live in `{web}.shop_mock_session` (migrations/0002_shop.sql).

use crate::config::Config;
use crate::db::{Db, RowExt};
use crate::security::{ct_eq, hash_token, hmac, new_token, now};
use axum::http::HeaderMap;
use serde::Deserialize;
use std::future::Future;
use std::pin::Pin;

pub type BoxFut<'a, T> = Pin<Box<dyn Future<Output = Result<T, String>> + Send + 'a>>;

pub struct CheckoutRequest {
    pub payment_id: String,
    pub account_id: u32,
    pub pack_sku: String,
    pub label: String,
    pub amount_minor: i64,
    pub currency: String,
    pub dp: i64,
    pub bonus_dp: i64,
    /// Where the provider sends the buyer back: the website receipt page with the signed receipt token (`r`).
    pub return_url: String,
}

#[derive(Debug, Clone)]
pub struct CheckoutSession {
    pub url: String,
    pub provider_payment_id: String,
    pub expires_at: i64,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum WebhookEvent {
    Succeeded {
        event_id: String,
        provider_payment_id: String,
    },
    Pending {
        event_id: String,
        provider_payment_id: String,
    },
    Failed {
        event_id: String,
        provider_payment_id: String,
    },
    Cancelled {
        event_id: String,
        provider_payment_id: String,
    },
    Refunded {
        event_id: String,
        provider_payment_id: String,
        amount_minor: i64,
    },
    ChargedBack {
        event_id: String,
        provider_payment_id: String,
    },
}

impl WebhookEvent {
    pub fn ids(&self) -> (&str, &str) {
        match self {
            Self::Succeeded { event_id, provider_payment_id }
            | Self::Pending { event_id, provider_payment_id }
            | Self::Failed { event_id, provider_payment_id }
            | Self::Cancelled { event_id, provider_payment_id }
            | Self::Refunded {
                event_id, provider_payment_id, ..
            }
            | Self::ChargedBack { event_id, provider_payment_id } => (event_id, provider_payment_id),
        }
    }
    pub fn kind(&self) -> &'static str {
        match self {
            Self::Succeeded { .. } => "succeeded",
            Self::Pending { .. } => "pending",
            Self::Failed { .. } => "failed",
            Self::Cancelled { .. } => "cancelled",
            Self::Refunded { .. } => "refunded",
            Self::ChargedBack { .. } => "charged_back",
        }
    }
}

#[derive(Debug, Clone)]
pub struct RefundAck {
    pub provider_refund_id: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PaymentStatus {
    pub state: String,
    pub refunded_minor: i64,
}

pub trait PaymentProvider: Send + Sync {
    /// "mock", later "stripe", "paypal", …
    fn id(&self) -> &'static str;
    /// mock = true; a real provider = false with live keys, true with sandbox keys.
    fn is_test(&self) -> bool;
    fn create_checkout<'a>(&'a self, p: &'a CheckoutRequest) -> BoxFut<'a, CheckoutSession>;
    /// A fresh checkout URL for an existing, still open payment (idempotent checkout replays).
    fn resume_checkout<'a>(&'a self, provider_payment_id: &'a str) -> BoxFut<'a, Option<CheckoutSession>>;
    /// Signature + timestamp tolerance; Err = forged, stale or malformed.
    fn verify_webhook(&self, headers: &HeaderMap, body: &[u8]) -> Result<WebhookEvent, String>;
    fn refund<'a>(&'a self, provider_payment_id: &'a str, amount_minor: i64, reason: &'a str) -> BoxFut<'a, RefundAck>;
    fn fetch_status<'a>(&'a self, provider_payment_id: &'a str) -> BoxFut<'a, PaymentStatus>;
}

pub const MOCK_SIG_HEADER: &str = "bb-mock-signature";
const SESSION_SECS: i64 = 30 * 60;

pub struct MockProvider {
    db: Db,
    key: [u8; 32],
    base_url: String,
    tolerance: i64,
}

impl MockProvider {
    pub fn new(db: Db, key: [u8; 32], cfg: &Config) -> Self {
        Self {
            db,
            key,
            base_url: format!("{}/api", cfg.shop_web_url()),
            tolerance: cfg.shop.payments.webhook_tolerance_secs.max(30),
        }
    }

    /// `t=<unix>,v1=<hex hmac(ts + "." + body)>`
    pub fn sign(key: &[u8; 32], ts: i64, body: &[u8]) -> String {
        let mut msg = format!("{ts}.").into_bytes();
        msg.extend_from_slice(body);
        format!("t={ts},v1={}", hex::encode(hmac(key, &msg)))
    }

    pub fn key(&self) -> &[u8; 32] {
        &self.key
    }

    async fn open_session(&self, payment_id: &str, ppid: &str) -> Result<CheckoutSession, String> {
        let (token, hash) = new_token("bbm_");
        let t = now();
        sqlx::query(
            &self
                .db
                .sql("UPDATE {web}.shop_mock_session SET token_hash = ?, expires_at = ? WHERE provider_payment_id = ? AND state IN ('open', 'pending')"),
        )
        .bind(&hash[..])
        .bind(t + SESSION_SECS)
        .bind(ppid)
        .execute(&self.db.pool)
        .await
        .map_err(|e| e.to_string())?;
        let _ = payment_id;
        Ok(CheckoutSession {
            url: format!("{}/v1/shop/mock/checkout/{token}", self.base_url),
            provider_payment_id: ppid.to_string(),
            expires_at: t + SESSION_SECS,
        })
    }
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct MockEventBody {
    id: String,
    #[serde(rename = "type")]
    kind: String,
    provider_payment_id: String,
    #[serde(default)]
    amount_minor: i64,
}

impl PaymentProvider for MockProvider {
    fn id(&self) -> &'static str {
        "mock"
    }
    fn is_test(&self) -> bool {
        true
    }

    fn create_checkout<'a>(&'a self, p: &'a CheckoutRequest) -> BoxFut<'a, CheckoutSession> {
        Box::pin(async move {
            let ppid = format!("mock_{}", super::ulid::new());
            let (token, hash) = new_token("bbm_");
            let t = now();
            sqlx::query(&self.db.sql(
                "INSERT INTO {web}.shop_mock_session (token_hash, payment_id, provider_payment_id, account_id, label, amount_minor, currency, dp, bonus_dp, state, created_at, expires_at) \
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)",
            ))
            .bind(&hash[..])
            .bind(&p.payment_id)
            .bind(&ppid)
            .bind(p.account_id)
            .bind(p.label.chars().take(96).collect::<String>())
            .bind(p.amount_minor)
            .bind(&p.currency)
            .bind(p.dp)
            .bind(p.bonus_dp)
            .bind(t)
            .bind(t + SESSION_SECS)
            .execute(&self.db.pool)
            .await
            .map_err(|e| e.to_string())?;
            Ok(CheckoutSession {
                url: format!("{}/v1/shop/mock/checkout/{token}", self.base_url),
                provider_payment_id: ppid,
                expires_at: t + SESSION_SECS,
            })
        })
    }

    fn resume_checkout<'a>(&'a self, provider_payment_id: &'a str) -> BoxFut<'a, Option<CheckoutSession>> {
        Box::pin(async move {
            let r = sqlx::query(&self.db.sql("SELECT payment_id, state FROM {web}.shop_mock_session WHERE provider_payment_id = ?"))
                .bind(provider_payment_id)
                .fetch_optional(&self.db.pool)
                .await
                .map_err(|e| e.to_string())?;
            match r {
                Some(r) if matches!(r.s("state").as_str(), "open" | "pending") => Ok(Some(self.open_session(&r.s("payment_id"), provider_payment_id).await?)),
                _ => Ok(None),
            }
        })
    }

    fn verify_webhook(&self, headers: &HeaderMap, body: &[u8]) -> Result<WebhookEvent, String> {
        let h = headers.get(MOCK_SIG_HEADER).and_then(|v| v.to_str().ok()).ok_or("missing signature header")?;
        let mut ts = None;
        let mut sig = None;
        for part in h.split(',') {
            match part.trim().split_once('=') {
                Some(("t", v)) => ts = v.parse::<i64>().ok(),
                Some(("v1", v)) => sig = hex::decode(v).ok(),
                _ => {}
            }
        }
        let (ts, sig) = (ts.ok_or("bad timestamp")?, sig.ok_or("bad signature")?);
        if (now() - ts).abs() > self.tolerance {
            return Err("timestamp outside the replay window".into());
        }
        let mut msg = format!("{ts}.").into_bytes();
        msg.extend_from_slice(body);
        if !ct_eq(&hmac(&self.key, &msg), &sig) {
            return Err("signature mismatch".into());
        }
        let b: MockEventBody = serde_json::from_slice(body).map_err(|_| "malformed event body".to_string())?;
        if b.id.is_empty() || b.id.len() > 128 || b.provider_payment_id.is_empty() || b.provider_payment_id.len() > 128 {
            return Err("malformed ids".into());
        }
        let (event_id, provider_payment_id) = (b.id, b.provider_payment_id);
        Ok(match b.kind.as_str() {
            "payment.succeeded" => WebhookEvent::Succeeded { event_id, provider_payment_id },
            "payment.pending" => WebhookEvent::Pending { event_id, provider_payment_id },
            "payment.failed" => WebhookEvent::Failed { event_id, provider_payment_id },
            "payment.cancelled" => WebhookEvent::Cancelled { event_id, provider_payment_id },
            "payment.refunded" if b.amount_minor > 0 => WebhookEvent::Refunded {
                event_id,
                provider_payment_id,
                amount_minor: b.amount_minor,
            },
            "payment.charged_back" => WebhookEvent::ChargedBack { event_id, provider_payment_id },
            other => return Err(format!("unknown event type {other}")),
        })
    }

    fn refund<'a>(&'a self, provider_payment_id: &'a str, amount_minor: i64, _reason: &'a str) -> BoxFut<'a, RefundAck> {
        Box::pin(async move {
            let r = sqlx::query(&self.db.sql(
                "UPDATE {web}.shop_mock_session SET refunded_minor = LEAST(amount_minor, refunded_minor + ?) WHERE provider_payment_id = ? AND state IN ('succeeded', 'refunded') AND refunded_minor < amount_minor",
            ))
            .bind(amount_minor)
            .bind(provider_payment_id)
            .execute(&self.db.pool)
            .await
            .map_err(|e| e.to_string())?;
            if r.rows_affected() != 1 {
                return Err("payment not refundable (not succeeded or already fully refunded)".into());
            }
            Ok(RefundAck {
                provider_refund_id: format!("mockrf_{}", super::ulid::new()),
            })
        })
    }

    fn fetch_status<'a>(&'a self, provider_payment_id: &'a str) -> BoxFut<'a, PaymentStatus> {
        Box::pin(async move {
            let r = sqlx::query(&self.db.sql("SELECT state, refunded_minor FROM {web}.shop_mock_session WHERE provider_payment_id = ?"))
                .bind(provider_payment_id)
                .fetch_optional(&self.db.pool)
                .await
                .map_err(|e| e.to_string())?
                .ok_or("unknown payment")?;
            Ok(PaymentStatus {
                state: r.s("state"),
                refunded_minor: r.i("refunded_minor"),
            })
        })
    }
}

/// Look up an open mock session by its URL token (the token is the single-use capability of the TEST page).
pub async fn mock_session(db: &Db, token: &str) -> Result<Option<sqlx::mysql::MySqlRow>, sqlx::Error> {
    if !token.starts_with("bbm_") || token.len() > 80 {
        return Ok(None);
    }
    sqlx::query(&db.sql(
        "SELECT token_hash, payment_id, provider_payment_id, account_id, label, amount_minor, currency, dp, bonus_dp, state, created_at, expires_at, used_at, refunded_minor \
         FROM {web}.shop_mock_session WHERE token_hash = ?",
    ))
    .bind(&hash_token(token)[..])
    .fetch_optional(&db.pool)
    .await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn signature_format_roundtrip() {
        let k = [7u8; 32];
        let s = MockProvider::sign(&k, 1_700_000_000, b"{\"a\":1}");
        assert!(s.starts_with("t=1700000000,v1="));
        assert_eq!(s.len(), "t=1700000000,v1=".len() + 64);
        assert_ne!(s, MockProvider::sign(&k, 1_700_000_000, b"{\"a\":2}"));
        assert_ne!(s, MockProvider::sign(&[8u8; 32], 1_700_000_000, b"{\"a\":1}"));
    }
}
