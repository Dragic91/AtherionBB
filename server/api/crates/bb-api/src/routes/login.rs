//! Logins: launcher (bearer + feed token, LAUNCHER §2.3.1) and website (cookie + CSRF, WEBSITE §5.3/§5.6).
//! Both check the password server-side against bb_auth.account salt + verifier with the core's SRP6 (constant-time),
//! share the per-IP / per-account rate limit (5/min) and the per-account exponential lockout (after 10 failures).

use super::two_factor::{self, LoginCode};
use super::{account_by_name, active_ban, ip_key, no_content, password_ok, verify_captcha, with_cookie, AccountRow};
use crate::auth::{audit, channels_for, clear_cookie, create_session, issue_feed_token, revoke_session, session_cookie, AnyAuth, BearerAuth, Via, WebAuth, FEED_PREFIX};
use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::extract::{ClientIp, JsonBody};
use crate::security::{hash_token, iso, now};
use crate::validate;
use crate::AppState;
use axum::extract::State;
use axum::http::{header, HeaderMap, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::Json;
use serde::Deserialize;
use serde_json::json;
use std::net::IpAddr;
use std::time::Duration;
use zeroize::Zeroizing;

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct LoginBody {
    account: Option<String>,
    password: Option<Zeroizing<String>>,
    device_id: Option<String>,
    device_name: Option<String>,
    captcha: Option<String>,
    otp: Option<String>,
    recovery_code: Option<String>,
}

/// Rate limits, lockout, optional captcha, SRP6 check, then the second factor when the account has 2FA (a wrong code
/// counts as a failed login). Returns the account on success.
async fn check_credentials(st: &AppState, ip: IpAddr, b: &LoginBody, web: bool) -> ApiResult<AccountRow> {
    let password = b.password.as_deref().map(String::as_str).unwrap_or("");
    let (account, captcha) = (b.account.as_deref(), b.captcha.as_deref());
    let name = account.and_then(validate::login_name).unwrap_or_default();
    let ipk = ip_key(ip);
    let acck = st.keys.rl_key("acct", &name);
    let via = if web { "web" } else { "launcher" };
    if let Some(left) = st.acct_failures.locked_for(&acck) {
        return Err(ApiError::rate_limited(left));
    }
    let n = st.cfg.limits.login_per_min;
    let w = Duration::from_secs(60);
    st.limiter
        .check_all(&[(&format!("login:{ipk}"), n, w), (&format!("login:{acck}"), n, w)])
        .map_err(ApiError::rate_limited)?;
    if web {
        let need = st.cfg.captcha.required_after_failures;
        if need > 0 && (st.acct_failures.count(&acck) >= need || st.ip_failures.count(&ipk) >= need) {
            match captcha.filter(|c| !c.is_empty()) {
                None => return Err(ApiError::new(StatusCode::UNAUTHORIZED, "captcha_required", "Captcha required").field("captcha")),
                Some(c) => verify_captcha(st, Some(c)).await?,
            }
        }
    }
    let acc = if name.is_empty() { None } else { account_by_name(st, &name).await? };
    if !password_ok(acc.as_ref(), password) {
        st.acct_failures.record(&acck);
        st.ip_failures.record(&ipk);
        audit(st, acc.as_ref().map(|a| a.id), "login_failed", ip, Some(via)).await;
        return Err(ApiError::invalid_credentials(None));
    }
    let acc = acc.expect("password_ok implies account");
    match two_factor::login_check(st, acc.id, ip, b.otp.as_deref(), b.recovery_code.as_deref(), via).await? {
        LoginCode::Pass => {}
        LoginCode::Missing => return Err(two_factor::otp_required(None)),
        LoginCode::Wrong(field) => {
            st.acct_failures.record(&acck);
            st.ip_failures.record(&ipk);
            audit(st, Some(acc.id), "login_otp_failed", ip, Some(via)).await;
            return Err(two_factor::otp_required(Some(field)));
        }
    }
    st.acct_failures.reset(&acck);
    Ok(acc)
}

/// POST /v1/auth/login — launcher.
pub async fn launcher_login(State(st): State<AppState>, ClientIp(ip): ClientIp, JsonBody(b): JsonBody<LoginBody>) -> ApiResult<Response> {
    let acc = check_credentials(&st, ip, &b, false).await?;
    if let Some((permanent, until)) = active_ban(&st, acc.id).await? {
        let msg = if permanent {
            "Account suspended".to_string()
        } else {
            format!("Account suspended until {}", iso(until))
        };
        return Err(ApiError::locked(msg));
    }
    // account.locked = the core's "locked to IP" flag (AuthSession: IsLockedToIP → LastIP must match).
    if acc.locked && acc.last_ip != crate::security::normalize_ip(ip).to_string() {
        return Err(ApiError::locked("Account is locked to another IP address"));
    }
    let device_id = validate::device_field(b.device_id.as_deref(), 64, "");
    let device_name = validate::device_field(b.device_name.as_deref(), 64, "Launcher");
    let device_opt = (!device_id.is_empty()).then_some(device_id.as_str());
    // One launcher session per device: a new login on the same device replaces the old one.
    if let Some(d) = device_opt {
        let rows = sqlx::query(
            &st.db
                .sql("SELECT id FROM {web}.session WHERE account_id = ? AND kind = 'launcher' AND device_id = ? AND revoked_at IS NULL"),
        )
        .bind(acc.id)
        .bind(d)
        .fetch_all(&st.db.pool)
        .await?;
        for r in rows {
            revoke_session(&st, acc.id, &r.s("id")).await?;
        }
    }
    let s = create_session(&st, acc.id, "launcher", device_opt, &device_name, ip).await?;
    let channels = channels_for(&st, acc.id, &acc.username).await?;
    let f = issue_feed_token(&st, acc.id, &s.id, device_opt, channels).await?;
    audit(&st, Some(acc.id), "login", ip, Some("launcher")).await;
    Ok(Json(json!({
        "session": {"token": s.token, "expiresAt": iso(s.expires_at)},
        "feedToken": {"token": f.token, "expiresAt": iso(f.expires_at), "channels": f.channels},
        "account": {"id": acc.id, "name": acc.username},
    }))
    .into_response())
}

/// POST /v1/auth/logout — revokes the session and that device's feed token.
pub async fn launcher_logout(State(st): State<AppState>, ClientIp(ip): ClientIp, BearerAuth(s): BearerAuth) -> ApiResult<Response> {
    revoke_session(&st, s.account_id, &s.id).await?;
    audit(&st, Some(s.account_id), "logout", ip, Some("launcher")).await;
    Ok(no_content())
}

/// POST /v1/auth/refresh — session rotation: new token, old one revoked, feed token moved to the new session.
pub async fn launcher_refresh(State(st): State<AppState>, ClientIp(ip): ClientIp, BearerAuth(s): BearerAuth) -> ApiResult<Response> {
    let row = sqlx::query(&st.db.sql("SELECT device_id, device_name FROM {web}.session WHERE id = ?"))
        .bind(&s.id)
        .fetch_one(&st.db.pool)
        .await?;
    let device_id = row.os("device_id");
    let ns = create_session(&st, s.account_id, "launcher", device_id.as_deref(), &row.s("device_name"), ip).await?;
    sqlx::query(&st.db.sql("UPDATE {web}.feed_token SET session_id = ? WHERE session_id = ? AND revoked_at IS NULL"))
        .bind(&ns.id)
        .bind(&s.id)
        .execute(&st.db.pool)
        .await?;
    sqlx::query(&st.db.sql("UPDATE {web}.session SET revoked_at = ? WHERE id = ?"))
        .bind(now())
        .bind(&s.id)
        .execute(&st.db.pool)
        .await?;
    Ok(Json(json!({"session": {"token": ns.token, "expiresAt": iso(ns.expires_at)}, "account": {"id": s.account_id, "name": s.account}})).into_response())
}

/// GET /v1/auth/session — bearer or cookie; csrfToken only for cookie sessions.
pub async fn session(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    let mut v = json!({"account": {"id": s.account_id, "name": s.account}, "expiresAt": iso(s.expires_at)});
    if s.via == Via::Cookie {
        v["csrfToken"] = json!(st.keys.csrf_token(&s.id));
    }
    Ok(Json(v).into_response())
}

/// POST /v1/feed/token — rotate this device's feed token (before its 30-day expiry).
pub async fn feed_token(State(st): State<AppState>, BearerAuth(s): BearerAuth) -> ApiResult<Response> {
    if active_ban(&st, s.account_id).await?.is_some() {
        return Err(ApiError::locked("Account suspended"));
    }
    let row = sqlx::query(&st.db.sql("SELECT device_id FROM {web}.session WHERE id = ?"))
        .bind(&s.id)
        .fetch_one(&st.db.pool)
        .await?;
    let channels = channels_for(&st, s.account_id, &s.account).await?;
    let f = issue_feed_token(&st, s.account_id, &s.id, row.os("device_id").as_deref(), channels).await?;
    Ok(Json(json!({"token": f.token, "expiresAt": iso(f.expires_at), "channels": f.channels})).into_response())
}

/// GET|POST /v1/feed/authorize — Caddy `forward_auth` (LAUNCHER §5). 204 = allow, 401 = no/invalid token,
/// 403 = token valid but channel not granted. `channels/<c>.json` and `launcher/<c>/…` are channel-scoped.
pub async fn feed_authorize(State(st): State<AppState>, headers: HeaderMap) -> ApiResult<Response> {
    let token = headers
        .get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.strip_prefix("Bearer "))
        .map(str::trim)
        .filter(|t| t.starts_with(FEED_PREFIX) && t.len() <= 128)
        .ok_or_else(ApiError::unauthorized)?;
    let r = sqlx::query(
        &st.db
            .sql("SELECT id, account_id, channels, expires_at, last_seen_at FROM {web}.feed_token WHERE token_hash = ? AND revoked_at IS NULL"),
    )
    .bind(&hash_token(token)[..])
    .fetch_optional(&st.db.pool)
    .await?
    .ok_or_else(ApiError::unauthorized)?;
    let t = now();
    if r.i("expires_at") <= t {
        return Err(ApiError::unauthorized());
    }
    let account_id = r.i("account_id") as u32;
    if active_ban(&st, account_id).await?.is_some() {
        return Err(ApiError::unauthorized());
    }
    let channels: Vec<String> = r.s("channels").split(',').map(String::from).collect();
    let uri = headers.get("x-forwarded-uri").and_then(|v| v.to_str().ok()).unwrap_or("/");
    if let Some(ch) = channel_of(uri) {
        if !channels.iter().any(|c| c == ch) {
            return Err(ApiError::forbidden("Channel not granted"));
        }
    }
    if t - r.i("last_seen_at") >= 300 {
        sqlx::query(&st.db.sql("UPDATE {web}.feed_token SET last_seen_at = ? WHERE id = ?"))
            .bind(t)
            .bind(r.s("id"))
            .execute(&st.db.pool)
            .await?;
    }
    let mut res = no_content();
    if let Ok(v) = axum::http::HeaderValue::from_str(&account_id.to_string()) {
        res.headers_mut().insert("x-bb-account", v);
    }
    Ok(res)
}

/// Channel named by a feed path: `/channels/<c>.json[.sig]` or `/launcher/<c>/…`.
pub fn channel_of(uri: &str) -> Option<&str> {
    let path = uri.split(['?', '#']).next().unwrap_or("");
    let mut parts = path.trim_start_matches('/').split('/');
    match parts.next()? {
        "channels" => parts.next()?.split('.').next(),
        _ => None,
    }
}

/// GET /v1/feed/channels — the Live/PTR picker (Live = stable, PTR = test).
pub async fn channels(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    let granted = channels_for(&st, s.account_id, &s.account).await?;
    let list: Vec<_> = st
        .cfg
        .feed
        .channels
        .iter()
        .map(|c| json!({"id": c, "name": if c == "stable" { "Live" } else if c == "test" { "PTR" } else { c.as_str() }, "allowed": granted.contains(c)}))
        .collect();
    Ok(Json(json!({ "channels": list })).into_response())
}

/// POST /v1/auth/web/login — cookie session; captcha from the 3rd failure (per IP or account).
pub async fn web_login(State(st): State<AppState>, ClientIp(ip): ClientIp, headers: HeaderMap, JsonBody(b): JsonBody<LoginBody>) -> ApiResult<Response> {
    crate::auth::origin_allowed_or_absent(&st, &headers)?;
    let acc = check_credentials(&st, ip, &b, true).await?;
    let ua = headers.get(header::USER_AGENT).and_then(|v| v.to_str().ok()).map(browser_name).unwrap_or("Browser");
    let s = create_session(&st, acc.id, "web", None, ua, ip).await?;
    let prof = super::profile(&st, acc.id).await?;
    if prof.created_at.is_none() {
        super::ensure_profile(&st, acc.id).await?;
    }
    audit(&st, Some(acc.id), "login", ip, Some("web")).await;
    let body = json!({
        "account": {"id": acc.id, "name": acc.username},
        "csrfToken": st.keys.csrf_token(&s.id),
        "rulesAccepted": prof.rules_accepted_version.as_deref() == Some(st.cfg.accounts.rules_version.as_str()),
    });
    let max_age = st.cfg.sessions.web_absolute_days * 86400;
    Ok(with_cookie(Json(body).into_response(), &session_cookie(&st, &s.token, max_age)))
}

/// POST /v1/auth/web/logout
pub async fn web_logout(State(st): State<AppState>, ClientIp(ip): ClientIp, WebAuth(s): WebAuth) -> ApiResult<Response> {
    revoke_session(&st, s.account_id, &s.id).await?;
    audit(&st, Some(s.account_id), "logout", ip, Some("web")).await;
    Ok(with_cookie(no_content(), &clear_cookie(&st)))
}

/// A coarse device label for the sessions list (never the full user agent).
fn browser_name(ua: &str) -> &'static str {
    let os = if ua.contains("Windows") {
        "Windows"
    } else if ua.contains("Android") {
        "Android"
    } else if ua.contains("iPhone") || ua.contains("iPad") {
        "iOS"
    } else if ua.contains("Mac OS") {
        "macOS"
    } else if ua.contains("Linux") {
        "Linux"
    } else {
        ""
    };
    let br = if ua.contains("Firefox/") {
        "Firefox"
    } else if ua.contains("Edg/") {
        "Edge"
    } else if ua.contains("Chrome/") {
        "Chrome"
    } else if ua.contains("Safari/") {
        "Safari"
    } else {
        "Browser"
    };
    match (br, os) {
        ("Firefox", "Windows") => "Firefox on Windows",
        ("Chrome", "Windows") => "Chrome on Windows",
        ("Edge", "Windows") => "Edge on Windows",
        ("Chrome", "Linux") => "Chrome on Linux",
        ("Firefox", "Linux") => "Firefox on Linux",
        ("Chrome", "macOS") => "Chrome on macOS",
        ("Safari", "macOS") => "Safari on macOS",
        ("Safari", "iOS") => "Safari on iOS",
        ("Chrome", "Android") => "Chrome on Android",
        ("Firefox", _) => "Firefox",
        ("Chrome", _) => "Chrome",
        ("Edge", _) => "Edge",
        ("Safari", _) => "Safari",
        _ => "Browser",
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn feed_paths_map_to_channels() {
        assert_eq!(super::channel_of("/channels/stable.json"), Some("stable"));
        assert_eq!(super::channel_of("/channels/test.json.sig?x=1"), Some("test"));
        assert_eq!(super::channel_of("/objects/abc"), None);
        assert_eq!(super::channel_of("/releases/1.0.0/manifest.json"), None);
    }

    /// Audit L6: the launcher-art sub-feed (D-036, `<feed>/launcher-art/`, always its own `stable`) names no
    /// game channel, so any valid session feed token may read all of it (Live and PTR players get the same
    /// art); the token itself is still checked first (401 for none / expired / revoked).
    #[test]
    fn launcher_art_paths_need_a_token_but_no_channel_grant() {
        for p in [
            "/launcher-art/channels/stable.json",
            "/launcher-art/channels/stable.json.sig",
            "/launcher-art/releases/1.0.0/manifest.json",
            "/launcher-art/history/stable/00000001.json",
            "/launcher-art/objects/0f1e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796a5b4c3d2e1f0",
            "/launcher-art/channels/test.json?x=1",
        ] {
            assert_eq!(super::channel_of(p), None, "{p}");
        }
        // the game feed's pointers keep their channel check
        assert_eq!(super::channel_of("/channels/test.json"), Some("test"));
    }
}
