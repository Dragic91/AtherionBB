//! Route table (LAUNCHER §2.3.1 + addenda, WEBSITE §5.3) and helpers shared by the handlers.

pub mod account;
pub mod armory;
pub mod bugs;
pub mod characters;
pub mod content;
pub mod dev;
pub mod launch;
pub mod login;
pub mod realm;
pub mod two_factor;
pub mod worlddb;

use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::security::now;
use crate::AppState;
use axum::http::{header, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::routing::{delete, get, post};
use axum::{Json, Router};
use serde_json::json;
use std::net::IpAddr;
use std::time::Duration;

pub fn v1(_st: &AppState) -> Router<AppState> {
    Router::new()
        .route("/v1/health", get(health))
        .route("/v1/captcha/challenge", get(captcha_challenge))
        // launcher (bearer)
        .route("/v1/auth/login", post(login::launcher_login))
        .route("/v1/auth/logout", post(login::launcher_logout))
        .route("/v1/auth/refresh", post(login::launcher_refresh))
        .route("/v1/auth/session", get(login::session))
        .route("/v1/feed/token", post(login::feed_token))
        .route("/v1/feed/authorize", get(login::feed_authorize).post(login::feed_authorize))
        .route("/v1/feed/channels", get(login::channels))
        // P21 automatic game login (one-time launch ticket)
        .route("/v1/launch/ticket", post(launch::issue))
        // website (cookie + CSRF)
        .route("/v1/auth/web/login", post(login::web_login))
        .route("/v1/auth/web/logout", post(login::web_logout))
        // accounts
        .route("/v1/account/register", post(account::register))
        .route("/v1/account/verify-email", post(account::verify_email))
        .route("/v1/account/verify-email/resend", post(account::resend))
        .route("/v1/account/password/forgot", post(account::forgot))
        .route("/v1/account/password/reset", post(account::reset))
        .route("/v1/account/password/change", post(account::change_password))
        .route("/v1/account/email/change", post(account::change_email))
        .route("/v1/account/email/confirm", post(account::confirm_email))
        .route("/v1/account", get(account::get_account))
        .route("/v1/account/rules/accept", post(account::accept_rules))
        .route("/v1/account/sessions", get(account::sessions))
        .route("/v1/account/sessions/revoke-others", post(account::revoke_others))
        .route("/v1/account/sessions/{id}", delete(account::revoke_one))
        .route("/v1/account/privacy", get(account::get_privacy).patch(account::patch_privacy))
        .route("/v1/account/export", get(account::export))
        .route("/v1/account/delete", post(account::delete_account))
        .route("/v1/account/delete/cancel", post(account::cancel_delete))
        // two-factor authentication (website + launcher sign-in only)
        .route("/v1/account/2fa", get(two_factor::status))
        .route("/v1/account/2fa/setup", post(two_factor::setup))
        .route("/v1/account/2fa/confirm", post(two_factor::confirm))
        .route("/v1/account/2fa/disable", post(two_factor::disable))
        // characters, services, stats, social
        .route("/v1/account/characters", get(characters::list))
        .route("/v1/account/characters/deleted", get(characters::deleted))
        .route("/v1/account/characters/{guid}/services", post(characters::service))
        .route("/v1/account/characters/{guid}/delete", post(characters::delete_character))
        .route("/v1/account/characters/{guid}/restore", post(characters::restore_character))
        .route("/v1/account/characters/{guid}/unstuck", post(characters::unstuck))
        .route("/v1/account/stats", get(characters::stats))
        .route("/v1/account/friends", get(characters::friends))
        // realm
        .route("/v1/realm/status", get(realm::status))
        .route("/v1/realm/status/history", get(realm::history))
        // armory + world database (public, read-only)
        .route("/v1/armory/search", get(armory::search))
        .route("/v1/armory/characters/{name}", get(armory::character))
        .route("/v1/armory/guilds/{name}", get(armory::guild))
        .route("/v1/db/search", get(worlddb::search))
        .route("/v1/db/{kind}/{id}", get(worlddb::detail))
        // content (news / patch notes / timeline from the website content build)
        .route("/v1/content/{name}", get(content::get))
        // P20 shop (docs/systems/P20-shop-spec.md §11)
        .merge(crate::shop::router())
}

async fn health(axum::extract::State(st): axum::extract::State<AppState>) -> Response {
    let db_ok = sqlx::query("SELECT 1").execute(&st.db.pool).await.is_ok();
    let body = json!({"ok": db_ok, "version": crate::VERSION, "uptimeSec": st.started.elapsed().as_secs()});
    let code = if db_ok { StatusCode::OK } else { StatusCode::SERVICE_UNAVAILABLE };
    (code, Json(body)).into_response()
}

async fn captcha_challenge(axum::extract::State(st): axum::extract::State<AppState>, crate::extract::ClientIp(ip): crate::extract::ClientIp) -> ApiResult<Response> {
    limit(&st, &format!("captcha:{}", crate::security::ip_prefix(ip)), st.cfg.limits.captcha_per_min, 60)?;
    let c = crate::captcha::new_challenge(&st.keys.captcha, st.cfg.captcha.maxnumber, now() + st.cfg.captcha.expire_secs);
    Ok(Json(c).into_response())
}

/// One sliding-window rule.
pub fn limit(st: &AppState, key: &str, n: u32, window_secs: u64) -> ApiResult<()> {
    st.limiter.check(key, n, Duration::from_secs(window_secs)).map_err(ApiError::rate_limited)
}

pub fn ip_key(ip: IpAddr) -> String {
    format!("ip:{}", crate::security::ip_prefix(ip))
}

/// Verify an ALTCHA payload once (replay store in bb_web.captcha_used).
pub async fn verify_captcha(st: &AppState, payload: Option<&str>) -> ApiResult<()> {
    let fail = || ApiError::new(StatusCode::BAD_REQUEST, "captcha_failed", "Captcha failed").field("captcha");
    let sig = crate::captcha::verify(&st.keys.captcha, payload.unwrap_or(""), now()).ok_or_else(fail)?;
    let res = sqlx::query(&st.db.sql("INSERT INTO {web}.captcha_used (signature, expires_at) VALUES (?, ?)"))
        .bind(&sig)
        .bind(now() + st.cfg.captcha.expire_secs)
        .execute(&st.db.pool)
        .await;
    match res {
        Ok(_) => Ok(()),
        Err(e) if crate::db::is_duplicate(&e) => Err(fail()),
        Err(e) => Err(e.into()),
    }
}

/// Active ban: `Some((permanent, unbandate))` (AuthSession: `unbandate > UNIX_TIMESTAMP() OR unbandate = bandate`).
pub async fn active_ban(st: &AppState, account_id: u32) -> ApiResult<Option<(bool, i64)>> {
    let r = sqlx::query(&st.db.sql(
        "SELECT bandate, unbandate FROM {auth}.account_banned WHERE id = ? AND active = 1 AND (unbandate > UNIX_TIMESTAMP() OR unbandate = bandate) \
         ORDER BY (unbandate = bandate) DESC, unbandate DESC LIMIT 1",
    ))
    .bind(account_id)
    .fetch_optional(&st.db.pool)
    .await?;
    Ok(r.map(|r| (r.i("bandate") == r.i("unbandate"), r.i("unbandate"))))
}

/// The account row fields bb-api reads.
pub struct AccountRow {
    pub id: u32,
    pub username: String,
    pub salt: [u8; 32],
    pub verifier: [u8; 32],
    pub email: String,
    pub locked: bool,
    pub last_ip: String,
    pub online: bool,
    pub joindate: i64,
    pub last_login: Option<i64>,
}

const ACCOUNT_COLS: &str =
    "id, username, salt, verifier, email, locked, last_ip, online, CAST(UNIX_TIMESTAMP(joindate) AS SIGNED) AS joined, CAST(UNIX_TIMESTAMP(last_login) AS SIGNED) AS last_login";

fn account_row(r: &sqlx::mysql::MySqlRow) -> AccountRow {
    let arr = |v: Option<Vec<u8>>| -> [u8; 32] { v.and_then(|b| b.try_into().ok()).unwrap_or([0u8; 32]) };
    AccountRow {
        id: r.i("id") as u32,
        username: r.s("username"),
        salt: arr(r.bytes("salt")),
        verifier: arr(r.bytes("verifier")),
        email: r.s("email"),
        locked: r.i("locked") != 0,
        last_ip: r.s("last_ip"),
        online: r.i("online") != 0,
        joindate: r.i("joined"),
        last_login: r.oi("last_login"),
    }
}

pub async fn account_by_name(st: &AppState, name: &str) -> ApiResult<Option<AccountRow>> {
    let r = sqlx::query(&st.db.sql(&format!("SELECT {ACCOUNT_COLS} FROM {{auth}}.account WHERE username = ?")))
        .bind(name)
        .fetch_optional(&st.db.pool)
        .await?;
    Ok(r.as_ref().map(account_row))
}

pub async fn account_by_id(st: &AppState, id: u32) -> ApiResult<Option<AccountRow>> {
    let r = sqlx::query(&st.db.sql(&format!("SELECT {ACCOUNT_COLS} FROM {{auth}}.account WHERE id = ?")))
        .bind(id)
        .fetch_optional(&st.db.pool)
        .await?;
    Ok(r.as_ref().map(account_row))
}

/// Check a password against the account's stored salt + verifier (constant time). Unknown accounts still cost one
/// verifier computation.
pub fn password_ok(acc: Option<&AccountRow>, password: &str) -> bool {
    match acc {
        Some(a) => bb_srp6::verify_password(&a.username, password, &a.salt, &a.verifier),
        None => {
            let _ = bb_srp6::verify_password("X", password, &[0u8; 32], &[0u8; 32]);
            false
        }
    }
}

pub struct Profile {
    /// Some when the bb_web row exists.
    pub created_at: Option<i64>,
    pub email: Option<String>,
    pub email_verified: bool,
    pub rules_accepted_version: Option<String>,
    pub armory_visibility: String,
    pub delete_after: Option<i64>,
}

pub async fn profile(st: &AppState, account_id: u32) -> ApiResult<Profile> {
    let r = sqlx::query(
        &st.db
            .sql("SELECT email, email_verified, rules_accepted_version, armory_visibility, delete_after, created_at FROM {web}.account_profile WHERE account_id = ?"),
    )
    .bind(account_id)
    .fetch_optional(&st.db.pool)
    .await?;
    Ok(match r {
        Some(r) => Profile {
            created_at: r.oi("created_at"),
            email: r.os("email"),
            email_verified: r.i("email_verified") != 0,
            rules_accepted_version: r.os("rules_accepted_version"),
            armory_visibility: r.os("armory_visibility").unwrap_or_else(|| "public".into()),
            delete_after: r.oi("delete_after"),
        },
        None => Profile {
            created_at: None,
            email: None,
            email_verified: false,
            rules_accepted_version: None,
            armory_visibility: "public".into(),
            delete_after: None,
        },
    })
}

/// Make sure a bb_web profile row exists (accounts made by the core's console have none).
pub async fn ensure_profile(st: &AppState, account_id: u32) -> ApiResult<()> {
    let t = now();
    sqlx::query(&st.db.sql("INSERT IGNORE INTO {web}.account_profile (account_id, created_at, updated_at) VALUES (?, ?, ?)"))
        .bind(account_id)
        .bind(t)
        .bind(t)
        .execute(&st.db.pool)
        .await?;
    Ok(())
}

pub fn no_content() -> Response {
    StatusCode::NO_CONTENT.into_response()
}

pub fn with_cookie(mut res: Response, cookie: &str) -> Response {
    if let Ok(v) = axum::http::HeaderValue::from_str(cookie) {
        res.headers_mut().append(header::SET_COOKIE, v);
    }
    res
}

/// Expired rows: registrations, email tokens, captcha signatures, sessions/feed tokens revoked or expired > 30 days,
/// status samples older than realm.history_keep_days, audit entries older than 365 days.
pub async fn housekeeping(st: &AppState) -> ApiResult<()> {
    let t = now();
    let p = &st.db.pool;
    sqlx::query(&st.db.sql("DELETE FROM {web}.registration WHERE expires_at < ?")).bind(t).execute(p).await?;
    sqlx::query(&st.db.sql("DELETE FROM {web}.email_token WHERE expires_at < ?"))
        .bind(t - 86400)
        .execute(p)
        .await?;
    sqlx::query(&st.db.sql("DELETE FROM {web}.captcha_used WHERE expires_at < ?")).bind(t).execute(p).await?;
    sqlx::query(&st.db.sql("DELETE FROM {web}.session WHERE COALESCE(revoked_at, expires_at) < ?"))
        .bind(t - 30 * 86400)
        .execute(p)
        .await?;
    sqlx::query(&st.db.sql("DELETE FROM {web}.feed_token WHERE COALESCE(revoked_at, expires_at) < ?"))
        .bind(t - 30 * 86400)
        .execute(p)
        .await?;
    sqlx::query(&st.db.sql("DELETE FROM {web}.status_sample WHERE t < ?"))
        .bind(t - st.cfg.realm.history_keep_days * 86400)
        .execute(p)
        .await?;
    sqlx::query(&st.db.sql("DELETE FROM {web}.launch_ticket WHERE expires_at < ?"))
        .bind(t - 30 * 86400)
        .execute(p)
        .await?;
    sqlx::query(&st.db.sql("DELETE FROM {web}.audit_log WHERE at < ?")).bind(t - 365 * 86400).execute(p).await?;
    // P20 mock checkout sessions and checkout idempotency keys (bb_web helpers; money rows live in auth and stay)
    sqlx::query(&st.db.sql("DELETE FROM {web}.shop_mock_session WHERE expires_at < ?"))
        .bind(t - 90 * 86400)
        .execute(p)
        .await?;
    sqlx::query(&st.db.sql("DELETE FROM {web}.shop_checkout_key WHERE created_at < ?"))
        .bind(t - 7 * 86400)
        .execute(p)
        .await?;
    Ok(())
}
