//! Sessions (LAUNCHER §2.3, WEBSITE §5.6): launcher bearer sessions + feed tokens, web cookie sessions + CSRF.
//! Only SHA-256 hashes of tokens are stored. A request with `Authorization: Bearer` ignores cookies.

use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::extract::{ip_of, is_json};
use crate::security::{ct_eq, hash_token, ip_prefix, new_token, now};
use crate::AppState;
use axum::extract::FromRequestParts;
use axum::http::request::Parts;
use axum::http::{header, HeaderMap, Method};
use std::net::IpAddr;

pub const SESSION_PREFIX: &str = "bbs_";
pub const FEED_PREFIX: &str = "bbf_";
pub const WEB_PREFIX: &str = "bbw_";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Via {
    Bearer,
    Cookie,
}

#[derive(Debug, Clone)]
pub struct Session {
    pub id: String,
    pub account_id: u32,
    pub account: String,
    pub expires_at: i64,
    pub via: Via,
}

pub struct NewSession {
    pub token: String,
    pub id: String,
    pub expires_at: i64,
}

pub async fn create_session(st: &AppState, account_id: u32, kind: &str, device_id: Option<&str>, device_name: &str, ip: IpAddr) -> ApiResult<NewSession> {
    let t = now();
    let (absolute, idle) = if kind == "web" {
        (st.cfg.sessions.web_absolute_days * 86400, st.cfg.sessions.web_idle_days * 86400)
    } else {
        (st.cfg.sessions.launcher_days * 86400, 0)
    };
    let (token, hash) = new_token(if kind == "web" { WEB_PREFIX } else { SESSION_PREFIX });
    let id = uuid::Uuid::new_v4().to_string();
    sqlx::query(&st.db.sql(
        "INSERT INTO {web}.session (id, token_hash, account_id, kind, device_id, device_name, ip_prefix, created_at, last_seen_at, expires_at, idle_secs) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
    ))
    .bind(&id)
    .bind(&hash[..])
    .bind(account_id)
    .bind(kind)
    .bind(device_id)
    .bind(device_name)
    .bind(ip_prefix(ip))
    .bind(t)
    .bind(t)
    .bind(t + absolute)
    .bind(idle as u32)
    .execute(&st.db.pool)
    .await?;
    let expires_at = if idle > 0 { (t + idle).min(t + absolute) } else { t + absolute };
    Ok(NewSession { token, id, expires_at })
}

/// Replace a session's token (cookie rotation on privilege change); the id — and so the CSRF token — stays.
pub async fn rotate_session_token(st: &AppState, session_id: &str) -> ApiResult<String> {
    let (token, hash) = new_token(WEB_PREFIX);
    sqlx::query(&st.db.sql("UPDATE {web}.session SET token_hash = ?, last_seen_at = ? WHERE id = ? AND revoked_at IS NULL"))
        .bind(&hash[..])
        .bind(now())
        .bind(session_id)
        .execute(&st.db.pool)
        .await?;
    Ok(token)
}

pub async fn lookup_session(st: &AppState, token: &str, kind: &str, via: Via) -> ApiResult<Option<Session>> {
    if token.len() > 128 {
        return Ok(None);
    }
    let row = sqlx::query(&st.db.sql(
        "SELECT s.id, s.account_id, s.expires_at, s.idle_secs, s.last_seen_at, a.username FROM {web}.session s \
         JOIN {auth}.account a ON a.id = s.account_id WHERE s.token_hash = ? AND s.kind = ? AND s.revoked_at IS NULL",
    ))
    .bind(&hash_token(token)[..])
    .bind(kind)
    .fetch_optional(&st.db.pool)
    .await?;
    let Some(r) = row else { return Ok(None) };
    let t = now();
    let (exp, idle, seen) = (r.i("expires_at"), r.i("idle_secs"), r.i("last_seen_at"));
    let effective = if idle > 0 { exp.min(seen + idle) } else { exp };
    if t >= effective {
        return Ok(None);
    }
    let id = r.s("id");
    if t - seen >= 60 {
        sqlx::query(&st.db.sql("UPDATE {web}.session SET last_seen_at = ? WHERE id = ?"))
            .bind(t)
            .bind(&id)
            .execute(&st.db.pool)
            .await?;
    }
    let effective = if idle > 0 { exp.min(t + idle) } else { exp };
    Ok(Some(Session {
        id,
        account_id: r.i("account_id") as u32,
        account: r.s("username"),
        expires_at: effective,
        via,
    }))
}

pub async fn revoke_session(st: &AppState, account_id: u32, session_id: &str) -> ApiResult<bool> {
    let t = now();
    let r = sqlx::query(&st.db.sql("UPDATE {web}.session SET revoked_at = ? WHERE id = ? AND account_id = ? AND revoked_at IS NULL"))
        .bind(t)
        .bind(session_id)
        .bind(account_id)
        .execute(&st.db.pool)
        .await?;
    sqlx::query(
        &st.db
            .sql("UPDATE {web}.feed_token SET revoked_at = ? WHERE session_id = ? AND account_id = ? AND revoked_at IS NULL"),
    )
    .bind(t)
    .bind(session_id)
    .bind(account_id)
    .execute(&st.db.pool)
    .await?;
    Ok(r.rows_affected() > 0)
}

/// Revoke every session of the account (optionally keeping one) and every feed token not owned by the kept session.
pub async fn revoke_all(st: &AppState, account_id: u32, keep: Option<&str>) -> ApiResult<()> {
    let t = now();
    let keep = keep.unwrap_or("");
    sqlx::query(&st.db.sql("UPDATE {web}.session SET revoked_at = ? WHERE account_id = ? AND revoked_at IS NULL AND id <> ?"))
        .bind(t)
        .bind(account_id)
        .bind(keep)
        .execute(&st.db.pool)
        .await?;
    sqlx::query(
        &st.db
            .sql("UPDATE {web}.feed_token SET revoked_at = ? WHERE account_id = ? AND revoked_at IS NULL AND (session_id IS NULL OR session_id <> ?)"),
    )
    .bind(t)
    .bind(account_id)
    .bind(keep)
    .execute(&st.db.pool)
    .await?;
    Ok(())
}

pub struct NewFeedToken {
    pub token: String,
    pub expires_at: i64,
    pub channels: Vec<String>,
}

pub async fn issue_feed_token(st: &AppState, account_id: u32, session_id: &str, device_id: Option<&str>, channels: Vec<String>) -> ApiResult<NewFeedToken> {
    let t = now();
    sqlx::query(&st.db.sql("UPDATE {web}.feed_token SET revoked_at = ? WHERE session_id = ? AND revoked_at IS NULL"))
        .bind(t)
        .bind(session_id)
        .execute(&st.db.pool)
        .await?;
    let (token, hash) = new_token(FEED_PREFIX);
    let expires_at = t + st.cfg.sessions.feed_token_days * 86400;
    sqlx::query(&st.db.sql(
        "INSERT INTO {web}.feed_token (id, token_hash, account_id, session_id, device_id, channels, created_at, last_seen_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
    ))
    .bind(uuid::Uuid::new_v4().to_string())
    .bind(&hash[..])
    .bind(account_id)
    .bind(session_id)
    .bind(device_id)
    .bind(channels.join(","))
    .bind(t)
    .bind(t)
    .bind(expires_at)
    .execute(&st.db.pool)
    .await?;
    Ok(NewFeedToken { token, expires_at, channels })
}

/// Channels an account may read: `feed.default_channels`, plus `test` for staff (gmlevel ≥ test_min_gmlevel) and
/// `feed.test_accounts`.
pub async fn channels_for(st: &AppState, account_id: u32, account: &str) -> ApiResult<Vec<String>> {
    let mut ch = st.cfg.feed.default_channels.clone();
    let gm = gm_level(st, account_id).await?;
    let test_ok =
        st.cfg.feed.test_accounts.iter().any(|a| a.eq_ignore_ascii_case(account)) || (gm > 0 && gm >= i64::from(st.cfg.feed.test_min_gmlevel)) || st.cfg.feed.test_min_gmlevel == 0;
    if test_ok && st.cfg.feed.channels.iter().any(|c| c == "test") && !ch.iter().any(|c| c == "test") {
        ch.push("test".into());
    }
    Ok(ch)
}

pub async fn gm_level(st: &AppState, account_id: u32) -> ApiResult<i64> {
    let r = sqlx::query(
        &st.db
            .sql("SELECT CAST(COALESCE(MAX(gmlevel), 0) AS SIGNED) AS g FROM {auth}.account_access WHERE id = ? AND (RealmID = -1 OR RealmID = ?)"),
    )
    .bind(account_id)
    .bind(st.cfg.realm.id)
    .fetch_one(&st.db.pool)
    .await?;
    Ok(r.i("g"))
}

/// Record a security event. The row is written by a background task so the response is not held up by a commit.
pub async fn audit(st: &AppState, account_id: Option<u32>, event: &str, ip: IpAddr, detail: Option<&str>) {
    tracing::info!(event, account_id, "audit");
    let sql = st.db.sql("INSERT INTO {web}.audit_log (at, account_id, event, ip_prefix, detail) VALUES (?, ?, ?, ?, ?)");
    let pool = st.db.pool.clone();
    let (event, prefix, detail, at) = (event.to_string(), ip_prefix(ip), detail.map(|d| d.chars().take(255).collect::<String>()), now());
    tokio::spawn(async move {
        let res = sqlx::query(&sql).bind(at).bind(account_id).bind(&event).bind(prefix).bind(detail).execute(&pool).await;
        if let Err(e) = res {
            tracing::warn!(event, error = %e, "audit write failed");
        }
    });
}

pub fn cookie_value<'a>(headers: &'a HeaderMap, name: &str) -> Option<&'a str> {
    headers
        .get_all(header::COOKIE)
        .iter()
        .filter_map(|v| v.to_str().ok())
        .flat_map(|v| v.split(';'))
        .filter_map(|kv| kv.trim().split_once('='))
        .find(|(k, _)| *k == name)
        .map(|(_, v)| v.trim())
}

fn origin_of_referer(r: &str) -> Option<String> {
    let (scheme, rest) = r.split_once("://")?;
    let host = rest.split(['/', '?', '#']).next()?;
    Some(format!("{scheme}://{host}"))
}

/// The request's Origin (or Referer origin), if any.
pub fn request_origin(headers: &HeaderMap) -> Option<String> {
    if let Some(o) = headers.get(header::ORIGIN).and_then(|v| v.to_str().ok()) {
        return Some(o.to_string());
    }
    headers.get(header::REFERER).and_then(|v| v.to_str().ok()).and_then(origin_of_referer)
}

/// Pre-session endpoints (register, login, forgot): a present Origin must be one of ours; absence is allowed
/// (non-browser clients, WEBSITE §5.6).
pub fn origin_allowed_or_absent(st: &AppState, headers: &HeaderMap) -> ApiResult<()> {
    match request_origin(headers) {
        Some(o) if !st.cfg.web.origins.iter().any(|a| a == &o) => Err(ApiError::forbidden("Bad origin")),
        _ => Ok(()),
    }
}

/// Cookie-authenticated non-GET: Origin/Referer must be ours, body JSON, `X-CSRF-Token` = HMAC(session id).
fn csrf_ok(st: &AppState, parts: &Parts, session_id: &str) -> bool {
    if matches!(parts.method, Method::GET | Method::HEAD | Method::OPTIONS) {
        return true;
    }
    let origin_ok = request_origin(&parts.headers).is_some_and(|o| st.cfg.web.origins.iter().any(|a| a == &o));
    let token = parts.headers.get("x-csrf-token").and_then(|v| v.to_str().ok()).unwrap_or("");
    origin_ok && is_json(&parts.headers) && ct_eq(token.as_bytes(), st.keys.csrf_token(session_id).as_bytes())
}

async fn from_bearer(st: &AppState, parts: &Parts) -> ApiResult<Option<Session>> {
    let Some(h) = parts.headers.get(header::AUTHORIZATION) else { return Ok(None) };
    let v = h.to_str().map_err(|_| ApiError::unauthorized())?;
    let token = v.strip_prefix("Bearer ").or_else(|| v.strip_prefix("bearer ")).ok_or_else(ApiError::unauthorized)?.trim();
    match lookup_session(st, token, "launcher", Via::Bearer).await? {
        Some(s) => Ok(Some(s)),
        None => Err(ApiError::unauthorized()),
    }
}

async fn from_cookie(st: &AppState, parts: &Parts) -> ApiResult<Session> {
    let token = cookie_value(&parts.headers, st.cfg.cookie_name()).ok_or_else(ApiError::unauthorized)?;
    let s = lookup_session(st, token, "web", Via::Cookie).await?.ok_or_else(ApiError::unauthorized)?;
    if !csrf_ok(st, parts, &s.id) {
        tracing::info!(client = %crate::security::ip_prefix(ip_of(parts, st)), "csrf check failed");
        return Err(ApiError::forbidden("CSRF check failed"));
    }
    Ok(s)
}

/// Launcher bearer session or web cookie session.
pub struct AnyAuth(pub Session);
/// Web cookie session only (CSRF-checked).
pub struct WebAuth(pub Session);
/// Launcher bearer session only.
pub struct BearerAuth(pub Session);

impl FromRequestParts<AppState> for AnyAuth {
    type Rejection = ApiError;
    async fn from_request_parts(parts: &mut Parts, st: &AppState) -> Result<Self, Self::Rejection> {
        if let Some(s) = from_bearer(st, parts).await? {
            return Ok(AnyAuth(s));
        }
        Ok(AnyAuth(from_cookie(st, parts).await?))
    }
}

impl FromRequestParts<AppState> for WebAuth {
    type Rejection = ApiError;
    async fn from_request_parts(parts: &mut Parts, st: &AppState) -> Result<Self, Self::Rejection> {
        if parts.headers.contains_key(header::AUTHORIZATION) {
            return Err(ApiError::unauthorized());
        }
        Ok(WebAuth(from_cookie(st, parts).await?))
    }
}

impl FromRequestParts<AppState> for BearerAuth {
    type Rejection = ApiError;
    async fn from_request_parts(parts: &mut Parts, st: &AppState) -> Result<Self, Self::Rejection> {
        from_bearer(st, parts).await?.map(BearerAuth).ok_or_else(ApiError::unauthorized)
    }
}

/// `Set-Cookie` for a web session (WEBSITE §5.6): HttpOnly, SameSite=Lax, Path=/, Secure + `__Host-` on HTTPS.
pub fn session_cookie(st: &AppState, token: &str, max_age: i64) -> String {
    let secure = if st.cfg.sessions.cookie_secure { "; Secure" } else { "" };
    format!("{}={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age={max_age}{secure}", st.cfg.cookie_name())
}

pub fn clear_cookie(st: &AppState) -> String {
    session_cookie(st, "", 0)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::http::HeaderValue;

    #[test]
    fn cookie_and_origin_parsing() {
        let mut h = HeaderMap::new();
        h.append(header::COOKIE, HeaderValue::from_static("a=1; __Host-bb_session=bbw_x; c=3"));
        assert_eq!(cookie_value(&h, "__Host-bb_session"), Some("bbw_x"));
        assert_eq!(cookie_value(&h, "bb_session"), None);
        h.insert(header::REFERER, HeaderValue::from_static("https://site.example/account/?x=1"));
        assert_eq!(request_origin(&h).as_deref(), Some("https://site.example"));
        h.insert(header::ORIGIN, HeaderValue::from_static("https://other.example"));
        assert_eq!(request_origin(&h).as_deref(), Some("https://other.example"));
    }
}
