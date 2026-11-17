//! Account lifecycle (WEBSITE §2.3.9, §5.3, §5.4): register → verify email → bb_auth.account (mirroring
//! AccountMgr::CreateAccount), password forgot/reset/change (AccountMgr::ChangePassword), email change, rules,
//! sessions & devices, privacy, export, delete. Enumeration-safe answers where the spec asks for them.

use super::{account_by_id, account_by_name, active_ban, ensure_profile, ip_key, limit, no_content, password_ok, profile, verify_captcha, with_cookie};
use crate::auth::{audit, revoke_all, revoke_session, rotate_session_token, session_cookie, AnyAuth, Via};
use crate::db::{is_duplicate, RowExt};
use crate::error::{ApiError, ApiResult, FieldError};
use crate::extract::{ClientIp, JsonBody};
use crate::security::{hash_token, ip_prefix, iso, mask_email, new_token, now};
use crate::validate;
use crate::AppState;
use axum::extract::{Path, State};
use axum::http::{header, HeaderMap, HeaderValue, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::Json;
use bb_srp6::upper_only_latin;
use serde::Deserialize;
use serde_json::{json, Value};
use std::time::Duration;
use zeroize::Zeroizing;

fn accepted() -> Response {
    (StatusCode::ACCEPTED, Json(json!({"status": "pending"}))).into_response()
}

fn rules_str(v: &Option<Value>) -> String {
    match v {
        Some(Value::String(s)) => s.clone(),
        Some(Value::Number(n)) => n.to_string(),
        _ => String::new(),
    }
}

/// Verified address for notices (accounts made by the core's console have none).
async fn notice_address(st: &AppState, account_id: u32) -> ApiResult<Option<String>> {
    let p = profile(st, account_id).await?;
    Ok(p.email.filter(|_| p.email_verified))
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct RegisterBody {
    account: Option<String>,
    email: Option<String>,
    password: Option<Zeroizing<String>>,
    rules_version: Option<Value>,
    captcha: Option<String>,
    locale: Option<String>,
}

/// POST /v1/account/register → 202 {status:"pending"}; nothing is written to bb_auth until the email is verified.
pub async fn register(State(st): State<AppState>, ClientIp(ip): ClientIp, headers: HeaderMap, JsonBody(b): JsonBody<RegisterBody>) -> ApiResult<Response> {
    if !st.cfg.accounts.registration_enabled {
        return Err(ApiError::forbidden("Registration is closed"));
    }
    crate::auth::origin_allowed_or_absent(&st, &headers)?;
    let mut errors: Vec<FieldError> = Vec::new();
    let name = validate::account_name(b.account.as_deref().unwrap_or("")).map_err(|e| errors.push(e)).ok();
    let email = validate::email(b.email.as_deref().unwrap_or(""), "email").map_err(|e| errors.push(e)).ok();
    let pw = b.password.as_deref().map(String::as_str).unwrap_or("");
    if let Err(e) = validate::new_password(pw, name.as_deref().unwrap_or(""), "password") {
        errors.push(e);
    }
    if rules_str(&b.rules_version) != st.cfg.accounts.rules_version {
        errors.push(FieldError {
            field: "rulesVersion",
            code: "invalid_input",
            message: "Accept the current rules.".into(),
        });
    }
    if !errors.is_empty() {
        return Err(ApiError::invalid_fields(errors));
    }
    let (name, email) = (name.unwrap(), email.unwrap());
    verify_captcha(&st, b.captcha.as_deref()).await?;
    let ipk = ip_key(ip);
    st.limiter
        .check_all(&[
            (&format!("reg-h:{ipk}"), st.cfg.limits.register_per_hour, Duration::from_secs(3600)),
            (&format!("reg-d:{ipk}"), st.cfg.limits.register_per_day, Duration::from_secs(86400)),
        ])
        .map_err(ApiError::rate_limited)?;

    let t = now();
    sqlx::query(&st.db.sql("DELETE FROM {web}.registration WHERE expires_at < ?"))
        .bind(t)
        .execute(&st.db.pool)
        .await?;
    let pending = sqlx::query(&st.db.sql("SELECT 1 FROM {web}.registration WHERE username = ?"))
        .bind(&name)
        .fetch_optional(&st.db.pool)
        .await?;
    if pending.is_some() || account_by_name(&st, &name).await?.is_some() {
        return Err(ApiError::conflict("name_taken", "Account name taken").field("account"));
    }
    let email_lc = email.to_lowercase();
    let used = sqlx::query(
        &st.db
            .sql("SELECT 1 FROM {web}.account_profile WHERE email_lc = ? AND email_verified = 1 UNION ALL SELECT 1 FROM {auth}.account WHERE email = ? LIMIT 1"),
    )
    .bind(&email_lc)
    .bind(upper_only_latin(&email))
    .fetch_optional(&st.db.pool)
    .await?;
    if used.is_some() {
        st.mailer.send(
            &email,
            "An account already exists",
            "Someone tried to register an Atherion account with this address, but it already has one.\nForgot your password? Reset it here:",
            Some("/account/forgot/".into()),
        );
        audit(&st, None, "register_existing_email", ip, None).await;
        return Ok(accepted());
    }
    // AccountMgr::CreateAccount: length checks, Utf8ToUpperOnlyLatin, MakeRegistrationData — computed now, kept as
    // salt + verifier only.
    let reg = bb_srp6::create_account_data(&name, pw).map_err(|_| ApiError::invalid("password", "Use 8–16 characters."))?;
    let (token, hash) = new_token("");
    let locale = validate::device_field(b.locale.as_deref(), 16, "en");
    let res = sqlx::query(&st.db.sql(
        "INSERT INTO {web}.registration (token_hash, username, email, email_lc, salt, verifier, rules_version, locale, ip_prefix, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
    ))
    .bind(&hash[..])
    .bind(&reg.username)
    .bind(&email)
    .bind(&email_lc)
    .bind(&reg.salt[..])
    .bind(&reg.verifier[..])
    .bind(&st.cfg.accounts.rules_version)
    .bind(&locale)
    .bind(ip_prefix(ip))
    .bind(t)
    .bind(t + st.cfg.accounts.registration_ttl_hours * 3600)
    .execute(&st.db.pool)
    .await;
    match res {
        Ok(_) => {}
        Err(e) if is_duplicate(&e) => return Err(ApiError::conflict("name_taken", "Account name taken").field("account")),
        Err(e) => return Err(e.into()),
    }
    st.mailer.send(
        &email,
        "Confirm your Atherion account",
        &format!("Open this link within 24 hours to finish creating {}:", reg.username),
        Some(format!("/account/verify/#t={token}")),
    );
    audit(&st, None, "register", ip, Some(&reg.username)).await;
    Ok(accepted())
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct TokenBody {
    token: Option<String>,
}

/// POST /v1/account/verify-email → 201 {account:{id,name}}: creates the bb_auth.account row from the pending
/// salt + verifier exactly like AccountMgr::CreateAccount (LOGIN_INS_ACCOUNT + LOGIN_INS_REALM_CHARACTERS_INIT).
pub async fn verify_email(State(st): State<AppState>, ClientIp(ip): ClientIp, JsonBody(b): JsonBody<TokenBody>) -> ApiResult<Response> {
    let token = b.token.unwrap_or_default();
    if token.is_empty() || token.len() > 128 {
        return Err(ApiError::token_invalid());
    }
    let hash = hash_token(&token);
    let r = sqlx::query(
        &st.db
            .sql("SELECT username, email, email_lc, salt, verifier, rules_version, expires_at FROM {web}.registration WHERE token_hash = ?"),
    )
    .bind(&hash[..])
    .fetch_optional(&st.db.pool)
    .await?
    .ok_or_else(ApiError::token_invalid)?;
    let del = st.db.sql("DELETE FROM {web}.registration WHERE token_hash = ?");
    if r.i("expires_at") < now() {
        sqlx::query(&del).bind(&hash[..]).execute(&st.db.pool).await?;
        return Err(ApiError::token_expired());
    }
    let (username, email) = (r.s("username"), r.s("email"));
    let mut tx = st.db.pool.begin().await?;
    let ins = sqlx::query(
        &st.db
            .sql("INSERT INTO {auth}.account (username, salt, verifier, expansion, reg_mail, email, joindate) VALUES (?, ?, ?, ?, ?, ?, NOW())"),
    )
    .bind(&username)
    .bind(r.bytes("salt").unwrap_or_default())
    .bind(r.bytes("verifier").unwrap_or_default())
    .bind(st.cfg.accounts.expansion)
    .bind(upper_only_latin(&email))
    .bind(upper_only_latin(&email))
    .execute(&mut *tx)
    .await;
    let id = match ins {
        Ok(res) => res.last_insert_id() as u32,
        Err(e) if is_duplicate(&e) => {
            drop(tx);
            sqlx::query(&del).bind(&hash[..]).execute(&st.db.pool).await?;
            return Err(ApiError::conflict("name_taken", "Account name taken").field("account"));
        }
        Err(e) => return Err(e.into()),
    };
    sqlx::query(
        &st.db
            .sql("INSERT IGNORE INTO {auth}.realmcharacters (realmid, acctid, numchars) SELECT id, ?, 0 FROM {auth}.realmlist"),
    )
    .bind(id)
    .execute(&mut *tx)
    .await?;
    let t = now();
    sqlx::query(&st.db.sql(
        "INSERT INTO {web}.account_profile (account_id, email, email_lc, email_verified, rules_accepted_version, created_at, updated_at) VALUES (?, ?, ?, 1, ?, ?, ?) \
         ON DUPLICATE KEY UPDATE email = VALUES(email), email_lc = VALUES(email_lc), email_verified = 1, rules_accepted_version = VALUES(rules_accepted_version), updated_at = VALUES(updated_at)",
    ))
    .bind(id)
    .bind(&email)
    .bind(r.s("email_lc"))
    .bind(r.s("rules_version"))
    .bind(t)
    .bind(t)
    .execute(&mut *tx)
    .await?;
    sqlx::query(&del).bind(&hash[..]).execute(&mut *tx).await?;
    tx.commit().await?;
    audit(&st, Some(id), "account_created", ip, Some(&username)).await;
    Ok((StatusCode::CREATED, Json(json!({"account": {"id": id, "name": username}}))).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct EmailCaptchaBody {
    email: Option<String>,
    captcha: Option<String>,
}

/// Rate limits for mails triggered by an address (3/h per address, 10/h per IP). false = suppress silently.
fn mail_allowed(st: &AppState, ip: std::net::IpAddr, email: &str) -> bool {
    let w = Duration::from_secs(3600);
    st.limiter
        .check_all(&[
            (&st.keys.rl_key("mail", email), st.cfg.limits.mail_per_hour_email, w),
            (&format!("mail:{}", ip_key(ip)), st.cfg.limits.mail_per_hour_ip, w),
        ])
        .is_ok()
}

/// POST /v1/account/verify-email/resend → always 202.
pub async fn resend(State(st): State<AppState>, ClientIp(ip): ClientIp, JsonBody(b): JsonBody<EmailCaptchaBody>) -> ApiResult<Response> {
    let Ok(email) = validate::email(b.email.as_deref().unwrap_or(""), "email") else {
        return Ok(accepted());
    };
    if verify_captcha(&st, b.captcha.as_deref()).await.is_err() || !mail_allowed(&st, ip, &email) {
        return Ok(accepted());
    }
    let r = sqlx::query(
        &st.db
            .sql("SELECT username, email FROM {web}.registration WHERE email_lc = ? AND expires_at > ? ORDER BY created_at DESC LIMIT 1"),
    )
    .bind(email.to_lowercase())
    .bind(now())
    .fetch_optional(&st.db.pool)
    .await?;
    if let Some(r) = r {
        let (token, hash) = new_token("");
        sqlx::query(&st.db.sql("UPDATE {web}.registration SET token_hash = ?, expires_at = ? WHERE username = ?"))
            .bind(&hash[..])
            .bind(now() + st.cfg.accounts.registration_ttl_hours * 3600)
            .bind(r.s("username"))
            .execute(&st.db.pool)
            .await?;
        st.mailer.send(
            &r.s("email"),
            "Confirm your Atherion account",
            &format!("Open this link within 24 hours to finish creating {}:", r.s("username")),
            Some(format!("/account/verify/#t={token}")),
        );
    }
    Ok(accepted())
}

/// POST /v1/account/password/forgot → always 202; a mail only if a verified account has that address.
pub async fn forgot(State(st): State<AppState>, ClientIp(ip): ClientIp, headers: HeaderMap, JsonBody(b): JsonBody<EmailCaptchaBody>) -> ApiResult<Response> {
    crate::auth::origin_allowed_or_absent(&st, &headers)?;
    let Ok(email) = validate::email(b.email.as_deref().unwrap_or(""), "email") else {
        return Ok(accepted());
    };
    let captcha_ok = verify_captcha(&st, b.captcha.as_deref()).await.is_ok();
    let r = sqlx::query(
        &st.db
            .sql("SELECT account_id, email FROM {web}.account_profile WHERE email_lc = ? AND email_verified = 1 LIMIT 1"),
    )
    .bind(email.to_lowercase())
    .fetch_optional(&st.db.pool)
    .await?;
    if let (true, Some(r)) = (captcha_ok, r) {
        if mail_allowed(&st, ip, &email) {
            let (token, hash) = new_token("");
            let t = now();
            sqlx::query(
                &st.db
                    .sql("INSERT INTO {web}.email_token (token_hash, kind, account_id, created_at, expires_at) VALUES (?, 'reset', ?, ?, ?)"),
            )
            .bind(&hash[..])
            .bind(r.i("account_id") as u32)
            .bind(t)
            .bind(t + st.cfg.accounts.reset_ttl_minutes * 60)
            .execute(&st.db.pool)
            .await?;
            st.mailer.send(
                &r.s("email"),
                "Reset your Atherion password",
                "Open this link within one hour to choose a new password:",
                Some(format!("/account/reset/#t={token}")),
            );
            audit(&st, Some(r.i("account_id") as u32), "password_reset_requested", ip, None).await;
        }
    }
    Ok(accepted())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct ResetBody {
    token: Option<String>,
    new_password: Option<Zeroizing<String>>,
}

/// Store a new salt + verifier (AccountMgr::ChangePassword → LOGIN_UPD_LOGON).
async fn set_password(st: &AppState, account_id: u32, username: &str, pw: &str) -> ApiResult<()> {
    let (salt, verifier) = bb_srp6::change_password_data(username, pw).map_err(|_| ApiError::invalid("newPassword", "Use 8–16 characters."))?;
    sqlx::query(&st.db.sql("UPDATE {auth}.account SET salt = ?, verifier = ? WHERE id = ?"))
        .bind(&salt[..])
        .bind(&verifier[..])
        .bind(account_id)
        .execute(&st.db.pool)
        .await?;
    Ok(())
}

/// POST /v1/account/password/reset → 204; revokes every web + launcher session and feed token.
pub async fn reset(State(st): State<AppState>, ClientIp(ip): ClientIp, JsonBody(b): JsonBody<ResetBody>) -> ApiResult<Response> {
    let token = b.token.unwrap_or_default();
    if token.is_empty() || token.len() > 128 {
        return Err(ApiError::token_invalid());
    }
    let hash = hash_token(&token);
    let r = sqlx::query(
        &st.db
            .sql("SELECT account_id, expires_at FROM {web}.email_token WHERE token_hash = ? AND kind = 'reset' AND used_at IS NULL"),
    )
    .bind(&hash[..])
    .fetch_optional(&st.db.pool)
    .await?
    .ok_or_else(ApiError::token_invalid)?;
    let mark_used = st.db.sql("UPDATE {web}.email_token SET used_at = ? WHERE token_hash = ?");
    if r.i("expires_at") < now() {
        sqlx::query(&mark_used).bind(now()).bind(&hash[..]).execute(&st.db.pool).await?;
        return Err(ApiError::token_expired());
    }
    let acc = account_by_id(&st, r.i("account_id") as u32).await?.ok_or_else(ApiError::token_invalid)?;
    let pw = b.new_password.as_deref().map(String::as_str).unwrap_or("");
    validate::new_password(pw, &acc.username, "newPassword").map_err(|e| ApiError::invalid_fields(vec![e]))?;
    limit(&st, &st.keys.rl_key("pw", &acc.username), st.cfg.limits.password_per_hour, 3600)?;
    let used = sqlx::query(&st.db.sql("UPDATE {web}.email_token SET used_at = ? WHERE token_hash = ? AND used_at IS NULL"))
        .bind(now())
        .bind(&hash[..])
        .execute(&st.db.pool)
        .await?;
    if used.rows_affected() != 1 {
        return Err(ApiError::token_invalid());
    }
    set_password(&st, acc.id, &acc.username, pw).await?;
    revoke_all(&st, acc.id, None).await?;
    st.acct_failures.reset(&st.keys.rl_key("acct", &acc.username));
    if let Some(addr) = notice_address(&st, acc.id).await? {
        st.mailer.send(
            &addr,
            "Your password was changed",
            "The password of your Atherion account was reset. If this was not you, reset it again and contact the staff.",
            None,
        );
    }
    audit(&st, Some(acc.id), "password_reset", ip, None).await;
    Ok(no_content())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct ChangeBody {
    current_password: Option<Zeroizing<String>>,
    new_password: Option<Zeroizing<String>>,
}

/// POST /v1/account/password/change → 204; other sessions and all other feed tokens revoked, cookie rotated.
pub async fn change_password(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, JsonBody(b): JsonBody<ChangeBody>) -> ApiResult<Response> {
    limit(&st, &st.keys.rl_key("pw", &s.account), st.cfg.limits.password_per_hour, 3600)?;
    let acc = account_by_id(&st, s.account_id).await?.ok_or_else(ApiError::unauthorized)?;
    let cur = b.current_password.as_deref().map(String::as_str).unwrap_or("");
    if !password_ok(Some(&acc), cur) {
        audit(&st, Some(acc.id), "password_change_failed", ip, None).await;
        return Err(ApiError::invalid_credentials(Some("currentPassword")));
    }
    let pw = b.new_password.as_deref().map(String::as_str).unwrap_or("");
    validate::new_password(pw, &acc.username, "newPassword").map_err(|e| ApiError::invalid_fields(vec![e]))?;
    set_password(&st, acc.id, &acc.username, pw).await?;
    revoke_all(&st, acc.id, Some(&s.id)).await?;
    if let Some(addr) = notice_address(&st, acc.id).await? {
        st.mailer.send(
            &addr,
            "Your password was changed",
            "The password of your Atherion account was changed. If this was not you, reset it now.",
            Some("/account/forgot/".into()),
        );
    }
    audit(&st, Some(acc.id), "password_changed", ip, None).await;
    if s.via == Via::Cookie {
        let token = rotate_session_token(&st, &s.id).await?;
        return Ok(with_cookie(no_content(), &session_cookie(&st, &token, st.cfg.sessions.web_absolute_days * 86400)));
    }
    Ok(no_content())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct EmailChangeBody {
    password: Option<Zeroizing<String>>,
    new_email: Option<String>,
}

/// POST /v1/account/email/change → 202; confirm link to the new address, notice to the old one.
pub async fn change_email(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, JsonBody(b): JsonBody<EmailChangeBody>) -> ApiResult<Response> {
    if active_ban(&st, s.account_id).await?.is_some() {
        return Err(ApiError::locked("Account suspended"));
    }
    limit(&st, &st.keys.rl_key("email", &s.account), st.cfg.limits.password_per_hour, 3600)?;
    let acc = account_by_id(&st, s.account_id).await?.ok_or_else(ApiError::unauthorized)?;
    if !password_ok(Some(&acc), b.password.as_deref().map(String::as_str).unwrap_or("")) {
        return Err(ApiError::invalid_credentials(Some("password")));
    }
    let new_email = validate::email(b.new_email.as_deref().unwrap_or(""), "newEmail").map_err(|e| ApiError::invalid_fields(vec![e]))?;
    let (token, hash) = new_token("");
    let t = now();
    sqlx::query(
        &st.db
            .sql("INSERT INTO {web}.email_token (token_hash, kind, account_id, new_email, created_at, expires_at) VALUES (?, 'email_change', ?, ?, ?, ?)"),
    )
    .bind(&hash[..])
    .bind(acc.id)
    .bind(&new_email)
    .bind(t)
    .bind(t + st.cfg.accounts.email_change_ttl_hours * 3600)
    .execute(&st.db.pool)
    .await?;
    st.mailer.send(
        &new_email,
        "Confirm your new email",
        "Open this link to use this address for your Atherion account:",
        Some(format!("/account/security/#e={token}")),
    );
    if let Some(old) = notice_address(&st, acc.id).await? {
        st.mailer.send(
            &old,
            "Your email is being changed",
            "Someone asked to move your Atherion account to another email address. If this was not you, change your password.",
            None,
        );
    }
    audit(&st, Some(acc.id), "email_change_requested", ip, None).await;
    Ok(accepted())
}

/// POST /v1/account/email/confirm → 204 (AccountMgr::ChangeEmail writes `account.email` upper-cased).
pub async fn confirm_email(State(st): State<AppState>, ClientIp(ip): ClientIp, JsonBody(b): JsonBody<TokenBody>) -> ApiResult<Response> {
    let token = b.token.unwrap_or_default();
    if token.is_empty() || token.len() > 128 {
        return Err(ApiError::token_invalid());
    }
    let hash = hash_token(&token);
    let r = sqlx::query(
        &st.db
            .sql("SELECT account_id, new_email, expires_at FROM {web}.email_token WHERE token_hash = ? AND kind = 'email_change' AND used_at IS NULL"),
    )
    .bind(&hash[..])
    .fetch_optional(&st.db.pool)
    .await?
    .ok_or_else(ApiError::token_invalid)?;
    sqlx::query(&st.db.sql("UPDATE {web}.email_token SET used_at = ? WHERE token_hash = ?"))
        .bind(now())
        .bind(&hash[..])
        .execute(&st.db.pool)
        .await?;
    if r.i("expires_at") < now() {
        return Err(ApiError::token_expired());
    }
    let id = r.i("account_id") as u32;
    let email = r.s("new_email");
    ensure_profile(&st, id).await?;
    sqlx::query(
        &st.db
            .sql("UPDATE {web}.account_profile SET email = ?, email_lc = ?, email_verified = 1, updated_at = ? WHERE account_id = ?"),
    )
    .bind(&email)
    .bind(email.to_lowercase())
    .bind(now())
    .bind(id)
    .execute(&st.db.pool)
    .await?;
    sqlx::query(&st.db.sql("UPDATE {auth}.account SET email = ? WHERE id = ?"))
        .bind(upper_only_latin(&email))
        .bind(id)
        .execute(&st.db.pool)
        .await?;
    audit(&st, Some(id), "email_changed", ip, None).await;
    Ok(no_content())
}

/// GET /v1/account
pub async fn get_account(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    let acc = account_by_id(&st, s.account_id).await?.ok_or_else(ApiError::unauthorized)?;
    let p = profile(&st, acc.id).await?;
    let ban = active_ban(&st, acc.id).await?;
    let email = p.email.clone().unwrap_or_else(|| acc.email.to_lowercase());
    let mut v = json!({
        "id": acc.id,
        "name": acc.username,
        "email": if email.is_empty() { String::new() } else { mask_email(&email) },
        "emailVerified": p.email_verified,
        "createdAt": iso(acc.joindate),
        "lastLogin": acc.last_login.map(iso),
        "locked": ban.is_some_and(|(perm, _)| perm),
        "ipLocked": acc.locked,
        "rulesAcceptedVersion": p.rules_accepted_version.unwrap_or_default(),
        "currentRulesVersion": st.cfg.accounts.rules_version,
        "armoryVisibility": p.armory_visibility,
        "deleteAfter": p.delete_after.map(iso),
    });
    if let Some((false, until)) = ban {
        v["banUntil"] = json!(iso(until));
    }
    Ok(Json(v).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct VersionBody {
    version: Option<Value>,
}

/// POST /v1/account/rules/accept
pub async fn accept_rules(State(st): State<AppState>, AnyAuth(s): AnyAuth, JsonBody(b): JsonBody<VersionBody>) -> ApiResult<Response> {
    if rules_str(&b.version) != st.cfg.accounts.rules_version {
        return Err(ApiError::invalid("version", "Unknown rules version"));
    }
    ensure_profile(&st, s.account_id).await?;
    sqlx::query(
        &st.db
            .sql("UPDATE {web}.account_profile SET rules_accepted_version = ?, updated_at = ? WHERE account_id = ?"),
    )
    .bind(&st.cfg.accounts.rules_version)
    .bind(now())
    .bind(s.account_id)
    .execute(&st.db.pool)
    .await?;
    Ok(no_content())
}

async fn session_rows(st: &AppState, account_id: u32, current: Option<&str>) -> ApiResult<Vec<Value>> {
    let t = now();
    let rows = sqlx::query(&st.db.sql(
        "SELECT id, kind, device_name, created_at, last_seen_at, ip_prefix FROM {web}.session WHERE account_id = ? AND revoked_at IS NULL AND expires_at > ? \
         AND (idle_secs = 0 OR last_seen_at + idle_secs > ?) ORDER BY kind DESC, last_seen_at DESC",
    ))
    .bind(account_id)
    .bind(t)
    .bind(t)
    .fetch_all(&st.db.pool)
    .await?;
    Ok(rows
        .iter()
        .map(|r| {
            let id = r.s("id");
            json!({"id": id, "kind": r.s("kind"), "deviceName": r.s("device_name"), "createdAt": iso(r.i("created_at")), "lastSeenAt": iso(r.i("last_seen_at")), "ipPrefix": r.s("ip_prefix"), "current": current == Some(id.as_str())})
        })
        .collect())
}

/// GET /v1/account/sessions — web sessions and launcher devices (each launcher entry owns its feed token).
pub async fn sessions(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    Ok(Json(session_rows(&st, s.account_id, Some(&s.id)).await?).into_response())
}

/// DELETE /v1/account/sessions/{id}
pub async fn revoke_one(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, Path(id): Path<String>) -> ApiResult<Response> {
    if id.len() > 64 || !revoke_session(&st, s.account_id, &id).await? {
        return Err(ApiError::new(StatusCode::NOT_FOUND, "not_found", "No such session"));
    }
    audit(&st, Some(s.account_id), "session_revoked", ip, None).await;
    Ok(no_content())
}

/// POST /v1/account/sessions/revoke-others
pub async fn revoke_others(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    revoke_all(&st, s.account_id, Some(&s.id)).await?;
    audit(&st, Some(s.account_id), "sessions_revoked_others", ip, None).await;
    Ok(no_content())
}

async fn privacy_json(st: &AppState, account_id: u32) -> ApiResult<Value> {
    let p = profile(st, account_id).await?;
    let hidden: Vec<i64> = sqlx::query(&st.db.sql("SELECT guid FROM {web}.hidden_character WHERE account_id = ? ORDER BY guid"))
        .bind(account_id)
        .fetch_all(&st.db.pool)
        .await?
        .iter()
        .map(|r| r.i("guid"))
        .collect();
    Ok(json!({"armoryVisibility": p.armory_visibility, "hiddenCharacters": hidden}))
}

/// GET /v1/account/privacy
pub async fn get_privacy(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    Ok(Json(privacy_json(&st, s.account_id).await?).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct PrivacyBody {
    armory_visibility: Option<String>,
    hidden_characters: Option<Vec<i64>>,
}

/// PATCH /v1/account/privacy
pub async fn patch_privacy(State(st): State<AppState>, AnyAuth(s): AnyAuth, JsonBody(b): JsonBody<PrivacyBody>) -> ApiResult<Response> {
    ensure_profile(&st, s.account_id).await?;
    if let Some(v) = &b.armory_visibility {
        if v != "public" && v != "hidden" {
            return Err(ApiError::invalid("armoryVisibility", "armoryVisibility must be public or hidden"));
        }
        sqlx::query(&st.db.sql("UPDATE {web}.account_profile SET armory_visibility = ?, updated_at = ? WHERE account_id = ?"))
            .bind(v)
            .bind(now())
            .bind(s.account_id)
            .execute(&st.db.pool)
            .await?;
    }
    if let Some(list) = &b.hidden_characters {
        if list.len() > 64 {
            return Err(ApiError::invalid("hiddenCharacters", "Too many characters"));
        }
        let own: Vec<i64> = sqlx::query(&st.db.sql("SELECT guid FROM {chars}.characters WHERE account = ?"))
            .bind(s.account_id)
            .fetch_all(&st.db.pool)
            .await?
            .iter()
            .map(|r| r.i("guid"))
            .collect();
        if list.iter().any(|g| !own.contains(g)) {
            return Err(ApiError::invalid("hiddenCharacters", "hiddenCharacters must be your own character guids"));
        }
        let mut tx = st.db.pool.begin().await?;
        sqlx::query(&st.db.sql("DELETE FROM {web}.hidden_character WHERE account_id = ?"))
            .bind(s.account_id)
            .execute(&mut *tx)
            .await?;
        for g in list {
            sqlx::query(&st.db.sql("INSERT IGNORE INTO {web}.hidden_character (guid, account_id) VALUES (?, ?)"))
                .bind(*g as u32)
                .bind(s.account_id)
                .execute(&mut *tx)
                .await?;
        }
        tx.commit().await?;
    }
    Ok(Json(privacy_json(&st, s.account_id).await?).into_response())
}

/// GET /v1/account/export — JSON download of what bb-api holds about the account (no password material exists).
pub async fn export(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    let acc = account_by_id(&st, s.account_id).await?.ok_or_else(ApiError::unauthorized)?;
    let p = profile(&st, acc.id).await?;
    let chars = super::characters::character_rows(&st, acc.id).await?;
    let audit_rows = sqlx::query(
        &st.db
            .sql("SELECT at, event, ip_prefix FROM {web}.audit_log WHERE account_id = ? ORDER BY at DESC LIMIT 200"),
    )
    .bind(acc.id)
    .fetch_all(&st.db.pool)
    .await?;
    let data = json!({
        "exportedAt": iso(now()),
        "account": {"id": acc.id, "name": acc.username, "email": p.email.clone().unwrap_or_else(|| acc.email.to_lowercase()), "emailVerified": p.email_verified,
                    "createdAt": iso(acc.joindate), "lastLogin": acc.last_login.map(iso), "rulesAcceptedVersion": p.rules_accepted_version},
        "privacy": privacy_json(&st, acc.id).await?,
        "deleteAfter": p.delete_after.map(iso),
        "twoFactor": super::two_factor::status_json(&st, acc.id).await?,
        "sessions": session_rows(&st, acc.id, Some(&s.id)).await?,
        "characters": chars,
        "securityEvents": audit_rows.iter().map(|r| json!({"at": iso(r.i("at")), "event": r.s("event"), "ipPrefix": r.s("ip_prefix")})).collect::<Vec<_>>(),
        "note": "The password is never stored; only an SRP6 salt and verifier exist, and they are not exported.",
    });
    let body = serde_json::to_vec_pretty(&data).map_err(|e| ApiError::internal("export", e))?;
    let mut res = (StatusCode::OK, body).into_response();
    let h = res.headers_mut();
    h.insert(header::CONTENT_TYPE, HeaderValue::from_static("application/json; charset=utf-8"));
    if let Ok(v) = HeaderValue::from_str(&format!("attachment; filename=\"bronzebeard-{}-export.json\"", acc.username.to_lowercase())) {
        h.insert(header::CONTENT_DISPOSITION, v);
    }
    Ok(res)
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct DeleteBody {
    password: Option<Zeroizing<String>>,
    confirm_name: Option<String>,
}

/// POST /v1/account/delete → 202 {deleteAfter}; a 14-day grace period (the ops job deletes afterwards).
pub async fn delete_account(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, JsonBody(b): JsonBody<DeleteBody>) -> ApiResult<Response> {
    limit(&st, &st.keys.rl_key("pw", &s.account), st.cfg.limits.password_per_hour, 3600)?;
    let acc = account_by_id(&st, s.account_id).await?.ok_or_else(ApiError::unauthorized)?;
    if !password_ok(Some(&acc), b.password.as_deref().map(String::as_str).unwrap_or("")) {
        return Err(ApiError::invalid_credentials(Some("password")));
    }
    if upper_only_latin(b.confirm_name.as_deref().unwrap_or("").trim()) != acc.username {
        return Err(ApiError::invalid("confirmName", "Account name does not match"));
    }
    ensure_profile(&st, acc.id).await?;
    let after = now() + st.cfg.accounts.delete_grace_days * 86400;
    sqlx::query(&st.db.sql("UPDATE {web}.account_profile SET delete_after = ?, updated_at = ? WHERE account_id = ?"))
        .bind(after)
        .bind(now())
        .bind(acc.id)
        .execute(&st.db.pool)
        .await?;
    if let Some(addr) = notice_address(&st, acc.id).await? {
        st.mailer.send(
            &addr,
            "Account deletion scheduled",
            &format!(
                "Your Atherion account {} will be deleted after {}. Log in and cancel it before then if you change your mind.",
                acc.username,
                iso(after)
            ),
            Some("/account/privacy/".into()),
        );
    }
    audit(&st, Some(acc.id), "account_delete_scheduled", ip, None).await;
    Ok((StatusCode::ACCEPTED, Json(json!({"deleteAfter": iso(after)}))).into_response())
}

/// POST /v1/account/delete/cancel
pub async fn cancel_delete(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    sqlx::query(&st.db.sql("UPDATE {web}.account_profile SET delete_after = NULL, updated_at = ? WHERE account_id = ?"))
        .bind(now())
        .bind(s.account_id)
        .execute(&st.db.pool)
        .await?;
    audit(&st, Some(s.account_id), "account_delete_cancelled", ip, None).await;
    Ok(no_content())
}
