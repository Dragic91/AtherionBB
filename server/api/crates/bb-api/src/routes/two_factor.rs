//! Two-factor authentication (docs/systems/TWO-FACTOR.md): status, setup, confirm, disable, and the code check of the
//! website and launcher logins. TOTP secrets are sealed with the server key (`Keys::totp`); recovery codes are stored
//! as keyed hashes and work once. The game login is not involved.

use super::{account_by_id, limit, no_content, password_ok, profile};
use crate::auth::{audit, AnyAuth};
use crate::db::{is_duplicate, RowExt};
use crate::error::{ApiError, ApiResult};
use crate::extract::{ClientIp, JsonBody};
use crate::security::{iso, now};
use crate::totp;
use crate::AppState;
use axum::extract::State;
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use axum::Json;
use serde::Deserialize;
use serde_json::json;
use std::net::IpAddr;
use zeroize::Zeroizing;

struct TotpRow {
    secret: Zeroizing<Vec<u8>>,
    enabled_at: Option<i64>,
    last_step: Option<i64>,
}

async fn load(st: &AppState, account_id: u32) -> ApiResult<Option<TotpRow>> {
    let r = sqlx::query(&st.db.sql("SELECT secret_sealed, enabled_at, last_step FROM {web}.account_totp WHERE account_id = ?"))
        .bind(account_id)
        .fetch_optional(&st.db.pool)
        .await?;
    let Some(r) = r else { return Ok(None) };
    // A secret that no longer opens (changed BB_API_MASTER_KEY) fails closed.
    let secret = totp::open(&st.keys.totp, account_id, &r.bytes("secret_sealed").unwrap_or_default())
        .ok_or_else(|| ApiError::internal("two-factor secret", "sealed secret does not open with the current key"))?;
    Ok(Some(TotpRow {
        secret,
        enabled_at: r.oi("enabled_at"),
        last_step: r.oi("last_step"),
    }))
}

/// Accept a TOTP code once: the step is stored atomically, so a replay (or a concurrent second use) fails.
async fn use_code(st: &AppState, account_id: u32, row: &TotpRow, code: &str) -> ApiResult<bool> {
    let Some(step) = totp::verify(&row.secret, code, now(), row.last_step) else {
        return Ok(false);
    };
    let r = sqlx::query(
        &st.db
            .sql("UPDATE {web}.account_totp SET last_step = ?, updated_at = ? WHERE account_id = ? AND enabled_at IS NOT NULL AND (last_step IS NULL OR last_step < ?)"),
    )
    .bind(step)
    .bind(now())
    .bind(account_id)
    .bind(step)
    .execute(&st.db.pool)
    .await?;
    Ok(r.rows_affected() == 1)
}

/// Spend a recovery code (single use).
async fn use_recovery(st: &AppState, account_id: u32, code: &str) -> ApiResult<bool> {
    let Some(n) = totp::normalize_recovery_code(code) else { return Ok(false) };
    let h = totp::recovery_hash(&st.keys.recovery, account_id, &n);
    let r = sqlx::query(
        &st.db
            .sql("UPDATE {web}.account_recovery_code SET used_at = ? WHERE account_id = ? AND code_hash = ? AND used_at IS NULL"),
    )
    .bind(now())
    .bind(account_id)
    .bind(&h[..])
    .execute(&st.db.pool)
    .await?;
    Ok(r.rows_affected() == 1)
}

fn given(v: Option<&str>) -> Option<&str> {
    v.map(str::trim).filter(|s| !s.is_empty())
}

/// Outcome of the second factor at login.
pub enum LoginCode {
    /// 2FA is off, or a valid code was given.
    Pass,
    /// 2FA is on and the body has no code.
    Missing,
    /// The given code (field `otp` or `recoveryCode`) is wrong or already used.
    Wrong(&'static str),
}

pub async fn login_check(st: &AppState, account_id: u32, ip: IpAddr, otp: Option<&str>, recovery: Option<&str>, via: &str) -> ApiResult<LoginCode> {
    let Some(row) = load(st, account_id).await?.filter(|r| r.enabled_at.is_some()) else {
        return Ok(LoginCode::Pass);
    };
    if let Some(code) = given(otp) {
        return Ok(if use_code(st, account_id, &row, code).await? {
            LoginCode::Pass
        } else {
            LoginCode::Wrong("otp")
        });
    }
    if let Some(code) = given(recovery) {
        if use_recovery(st, account_id, code).await? {
            audit(st, Some(account_id), "recovery_code_used", ip, Some(via)).await;
            return Ok(LoginCode::Pass);
        }
        return Ok(LoginCode::Wrong("recoveryCode"));
    }
    Ok(LoginCode::Missing)
}

/// 401 `otp_required`; `field` names the code that was sent and refused.
pub fn otp_required(field: Option<&'static str>) -> ApiError {
    let msg = if field.is_some() { "Invalid two-factor code" } else { "Two-factor code required" };
    let mut e = ApiError::new(StatusCode::UNAUTHORIZED, "otp_required", msg);
    e.field = field;
    e
}

async fn codes_left(st: &AppState, account_id: u32) -> ApiResult<i64> {
    let r = sqlx::query(&st.db.sql("SELECT COUNT(*) AS n FROM {web}.account_recovery_code WHERE account_id = ? AND used_at IS NULL"))
        .bind(account_id)
        .fetch_one(&st.db.pool)
        .await?;
    Ok(r.i("n"))
}

/// Status for the account page and the data export.
pub async fn status_json(st: &AppState, account_id: u32) -> ApiResult<serde_json::Value> {
    let r = sqlx::query(&st.db.sql("SELECT enabled_at FROM {web}.account_totp WHERE account_id = ?"))
        .bind(account_id)
        .fetch_optional(&st.db.pool)
        .await?;
    let enabled_at = r.as_ref().and_then(|r| r.oi("enabled_at"));
    let left = if enabled_at.is_some() { codes_left(st, account_id).await? } else { 0 };
    Ok(json!({
        "enabled": enabled_at.is_some(),
        "enabledAt": enabled_at.map(iso),
        "pending": r.is_some() && enabled_at.is_none(),
        "recoveryCodesLeft": left,
    }))
}

/// GET /v1/account/2fa
pub async fn status(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    Ok(Json(status_json(&st, s.account_id).await?).into_response())
}

/// POST /v1/account/2fa/setup → a new pending secret (base32 + otpauth URI). Not active until confirmed; a second call
/// replaces the pending secret.
pub async fn setup(State(st): State<AppState>, AnyAuth(s): AnyAuth, JsonBody(_): JsonBody<serde_json::Value>) -> ApiResult<Response> {
    limit(&st, &st.keys.rl_key("2fa", &s.account), st.cfg.limits.login_per_min, 60)?;
    let enabled = || ApiError::conflict("2fa_enabled", "Two-factor authentication is already on");
    if load(&st, s.account_id).await?.is_some_and(|r| r.enabled_at.is_some()) {
        return Err(enabled());
    }
    let secret = Zeroizing::new(totp::new_secret());
    let t = now();
    sqlx::query(&st.db.sql("DELETE FROM {web}.account_totp WHERE account_id = ? AND enabled_at IS NULL"))
        .bind(s.account_id)
        .execute(&st.db.pool)
        .await?;
    let res = sqlx::query(
        &st.db
            .sql("INSERT INTO {web}.account_totp (account_id, secret_sealed, created_at, updated_at) VALUES (?, ?, ?, ?)"),
    )
    .bind(s.account_id)
    .bind(totp::seal(&st.keys.totp, s.account_id, &secret[..]))
    .bind(t)
    .bind(t)
    .execute(&st.db.pool)
    .await;
    match res {
        Ok(_) => {}
        Err(e) if is_duplicate(&e) => return Err(enabled()),
        Err(e) => return Err(e.into()),
    }
    let b32 = Zeroizing::new(totp::base32_encode(&secret[..]));
    Ok(Json(json!({
        "secret": b32.as_str(),
        "otpauthUri": totp::otpauth_uri(&s.account, &b32),
        "issuer": totp::ISSUER,
        "account": s.account,
        "digits": totp::DIGITS,
        "period": totp::PERIOD,
        "algorithm": "SHA1",
    }))
    .into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct ConfirmBody {
    code: Option<String>,
}

/// POST /v1/account/2fa/confirm {code} → enables 2FA and returns the 10 recovery codes (shown once).
pub async fn confirm(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, JsonBody(b): JsonBody<ConfirmBody>) -> ApiResult<Response> {
    limit(&st, &st.keys.rl_key("2fa", &s.account), st.cfg.limits.login_per_min, 60)?;
    let row = load(&st, s.account_id)
        .await?
        .ok_or_else(|| ApiError::conflict("2fa_not_pending", "Start the setup first"))?;
    if row.enabled_at.is_some() {
        return Err(ApiError::conflict("2fa_enabled", "Two-factor authentication is already on"));
    }
    let step = totp::verify(&row.secret, b.code.as_deref().unwrap_or(""), now(), None).ok_or_else(|| ApiError::invalid("code", "Invalid code"))?;
    let t = now();
    let codes: Vec<String> = (0..totp::RECOVERY_CODES).map(|_| totp::new_recovery_code()).collect();
    let mut tx = st.db.pool.begin().await?;
    let r = sqlx::query(
        &st.db
            .sql("UPDATE {web}.account_totp SET enabled_at = ?, last_step = ?, updated_at = ? WHERE account_id = ? AND enabled_at IS NULL"),
    )
    .bind(t)
    .bind(step)
    .bind(t)
    .bind(s.account_id)
    .execute(&mut *tx)
    .await?;
    if r.rows_affected() != 1 {
        return Err(ApiError::conflict("2fa_not_pending", "Start the setup first"));
    }
    sqlx::query(&st.db.sql("DELETE FROM {web}.account_recovery_code WHERE account_id = ?"))
        .bind(s.account_id)
        .execute(&mut *tx)
        .await?;
    for c in &codes {
        let n = totp::normalize_recovery_code(c).expect("generated code is canonical");
        sqlx::query(&st.db.sql("INSERT INTO {web}.account_recovery_code (account_id, code_hash, created_at) VALUES (?, ?, ?)"))
            .bind(s.account_id)
            .bind(&totp::recovery_hash(&st.keys.recovery, s.account_id, &n)[..])
            .bind(t)
            .execute(&mut *tx)
            .await?;
    }
    tx.commit().await?;
    audit(&st, Some(s.account_id), "2fa_enabled", ip, None).await;
    notice(
        &st,
        s.account_id,
        "Two-factor authentication is on",
        "Two-factor authentication was turned on for your Atherion account. If this was not you, reset your password now.",
    )
    .await?;
    Ok(Json(json!({"enabled": true, "enabledAt": iso(t), "recoveryCodes": codes})).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct DisableBody {
    password: Option<Zeroizing<String>>,
    code: Option<String>,
    recovery_code: Option<String>,
}

/// POST /v1/account/2fa/disable {password, code | recoveryCode} → 204.
pub async fn disable(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, JsonBody(b): JsonBody<DisableBody>) -> ApiResult<Response> {
    limit(&st, &st.keys.rl_key("pw", &s.account), st.cfg.limits.password_per_hour, 3600)?;
    let acc = account_by_id(&st, s.account_id).await?.ok_or_else(ApiError::unauthorized)?;
    let row = load(&st, acc.id)
        .await?
        .filter(|r| r.enabled_at.is_some())
        .ok_or_else(|| ApiError::conflict("2fa_not_enabled", "Two-factor authentication is off"))?;
    if !password_ok(Some(&acc), b.password.as_deref().map(String::as_str).unwrap_or("")) {
        audit(&st, Some(acc.id), "2fa_disable_failed", ip, None).await;
        return Err(ApiError::invalid_credentials(Some("password")));
    }
    let ok = if let Some(c) = given(b.code.as_deref()) {
        use_code(&st, acc.id, &row, c).await?.then_some(()).ok_or_else(|| ApiError::invalid("code", "Invalid code"))
    } else if let Some(c) = given(b.recovery_code.as_deref()) {
        let used = use_recovery(&st, acc.id, c).await?;
        if used {
            audit(&st, Some(acc.id), "recovery_code_used", ip, Some("disable")).await;
        }
        used.then_some(()).ok_or_else(|| ApiError::invalid("recoveryCode", "Invalid recovery code"))
    } else {
        Err(ApiError::invalid("code", "Enter a code from your authenticator app or a recovery code"))
    };
    if let Err(e) = ok {
        audit(&st, Some(acc.id), "2fa_disable_failed", ip, None).await;
        return Err(e);
    }
    sqlx::query(&st.db.sql("DELETE FROM {web}.account_recovery_code WHERE account_id = ?"))
        .bind(acc.id)
        .execute(&st.db.pool)
        .await?;
    sqlx::query(&st.db.sql("DELETE FROM {web}.account_totp WHERE account_id = ?"))
        .bind(acc.id)
        .execute(&st.db.pool)
        .await?;
    audit(&st, Some(acc.id), "2fa_disabled", ip, None).await;
    notice(
        &st,
        acc.id,
        "Two-factor authentication is off",
        "Two-factor authentication was turned off for your Atherion account. If this was not you, reset your password now.",
    )
    .await?;
    Ok(no_content())
}

async fn notice(st: &AppState, account_id: u32, subject: &str, body: &str) -> ApiResult<()> {
    let p = profile(st, account_id).await?;
    if let Some(addr) = p.email.filter(|_| p.email_verified) {
        st.mailer.send(&addr, subject, body, Some("/account/forgot/".into()));
    }
    Ok(())
}
