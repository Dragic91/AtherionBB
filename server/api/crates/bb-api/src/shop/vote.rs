//! Vote points (P20 spec Â§5.3, plan row P20.17). Optional extra, every site disabled until the owner decides on public
//! operation (P17.6). Flow: `POST /v1/shop/vote/{site}/start` issues a signed one-time per-account token and returns the
//! site's URL with it; the player votes; the site calls `GET|POST /v1/shop/vote/callback/{site}` and only that verified
//! callback credits VP (ledger reason `vote`). Verification per site: HMAC-SHA256 with the site's shared secret over
//! `"{site}\n{token}\n{ts}"` (query `token`, `ts`, `sig`; Â±5 min) and/or the source-IP allow-list. Replays are harmless
//! (the token is credited at most once, in the ledger transaction) and the per-site cooldown is enforced again at credit
//! time under the wallet row lock.

use super::admin::StaffAuth;
use super::wallet::{credit_vp, lock_wallet, notice_tx};
use super::{audit_tx, require_enabled};
use crate::auth::AnyAuth;
use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::extract::{ClientIp, JsonBody};
use crate::security::{ct_eq, hash_token, hmac, iso, normalize_ip, now};
use crate::AppState;
use axum::extract::{Path, Query, State};
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use axum::Json;
use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use base64::Engine;
use rand::RngCore;
use serde::Deserialize;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::net::IpAddr;

/// A started vote's token is valid this long (the player has to finish the site's vote form).
pub const TOKEN_TTL: i64 = 3600;
/// Accepted clock skew of a signed postback.
pub const SIG_WINDOW: i64 = 300;

fn unavailable() -> ApiError {
    ApiError::new(StatusCode::NOT_FOUND, "vote_site_unavailable", "No such vote site, or it is disabled")
}

fn valid_id(id: &str) -> bool {
    (2..=32).contains(&id.len()) && id.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'-')
}

fn token_mac(st: &AppState, body: &str) -> String {
    URL_SAFE_NO_PAD.encode(&hmac(&st.keys.vote, body.as_bytes())[..16])
}

/// `v1.{account}.{site}.{expires}.{nonce}.{mac}` â€” public so the integration tests can forge tokens for unknown accounts.
pub fn sign_token(st: &AppState, account_id: u32, site: &str, expires: i64) -> String {
    let mut n = [0u8; 12];
    rand::rngs::OsRng.fill_bytes(&mut n);
    let body = format!("v1.{account_id}.{site}.{expires}.{}", hex::encode(n));
    let mac = token_mac(st, &body);
    format!("{body}.{mac}")
}

/// Signature a site sends: hex HMAC-SHA256(secret, "{site}\n{token}\n{ts}").
pub fn postback_sig(secret: &str, site: &str, token: &str, ts: i64) -> String {
    hex::encode(hmac(secret.as_bytes(), format!("{site}\n{token}\n{ts}").as_bytes()))
}

/// (account, site, expires) of a token whose MAC is ours.
fn parse_token(st: &AppState, t: &str) -> Option<(u32, String, i64)> {
    let (body, mac) = t.rsplit_once('.')?;
    if !ct_eq(mac.as_bytes(), token_mac(st, body).as_bytes()) {
        return None;
    }
    let p: Vec<&str> = body.split('.').collect();
    if p.len() != 5 || p[0] != "v1" {
        return None;
    }
    Some((p[1].parse().ok()?, p[2].to_string(), p[3].parse().ok()?))
}

struct Site {
    id: String,
    name: String,
    url_template: String,
    cooldown_h: i64,
    vp_reward: i64,
    verify: String,
    secret: Option<String>,
    ip_allow: Vec<IpAddr>,
    enabled: bool,
    sort: i64,
}

fn ips(s: &str) -> Vec<IpAddr> {
    s.split(',').filter_map(|x| x.trim().parse::<IpAddr>().ok()).map(normalize_ip).collect()
}

fn row_site(r: &sqlx::mysql::MySqlRow) -> Site {
    Site {
        id: r.s("id"),
        name: r.s("name"),
        url_template: r.s("url_template"),
        cooldown_h: r.i("cooldown_h"),
        vp_reward: r.i("vp_reward"),
        verify: r.s("verify"),
        secret: r.os("secret").filter(|s| !s.is_empty()),
        ip_allow: ips(&r.os("ip_allow").unwrap_or_default()),
        enabled: r.i("enabled") != 0,
        sort: r.i("sort"),
    }
}

const SITE_COLS: &str = "id, name, url_template, cooldown_h, vp_reward, verify, secret, ip_allow, enabled, sort";

async fn site(st: &AppState, id: &str) -> ApiResult<Option<Site>> {
    Ok(sqlx::query(&st.db.sql(&format!("SELECT {SITE_COLS} FROM {{web}}.shop_vote_site WHERE id = ?")))
        .bind(id)
        .fetch_optional(&st.db.pool)
        .await?
        .map(|r| row_site(&r)))
}

async fn sites(st: &AppState, only_enabled: bool) -> ApiResult<Vec<Site>> {
    let w = if only_enabled { "WHERE enabled = 1" } else { "" };
    Ok(sqlx::query(&st.db.sql(&format!("SELECT {SITE_COLS} FROM {{web}}.shop_vote_site {w} ORDER BY sort, id")))
        .fetch_all(&st.db.pool)
        .await?
        .iter()
        .map(row_site)
        .collect())
}

/// Unix time of this account's last credited vote on the site (0 = never).
async fn last_credit<'e, E: sqlx::Executor<'e, Database = sqlx::MySql>>(st: &AppState, ex: E, account_id: u32, site: &str) -> ApiResult<i64> {
    let r = sqlx::query(
        &st.db
            .sql("SELECT COALESCE(MAX(credited_at), 0) AS t FROM {web}.shop_vote WHERE account_id = ? AND site_id = ? AND credited_at IS NOT NULL"),
    )
    .bind(account_id)
    .bind(site)
    .fetch_one(ex)
    .await?;
    Ok(r.i("t"))
}

fn next_at(last: i64, cooldown_h: i64) -> i64 {
    if last == 0 {
        0
    } else {
        last + cooldown_h * 3600
    }
}

/// GET /v1/shop/vote â€” enabled sites with this account's cooldown, plus the VP balance (UI status).
pub async fn status(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    require_enabled(&st)?;
    let t = now();
    let mut out = Vec::new();
    for site in sites(&st, true).await? {
        let n = next_at(last_credit(&st, &st.db.pool, s.account_id, &site.id).await?, site.cooldown_h);
        out.push(json!({
            "id": site.id, "name": site.name, "vpReward": site.vp_reward, "cooldownHours": site.cooldown_h,
            "ready": n <= t, "nextAt": (n > t).then(|| iso(n)), "secondsLeft": (n - t).max(0),
        }));
    }
    let vp = sqlx::query(&st.db.sql("SELECT vp FROM {auth}.shop_wallet WHERE account_id = ?"))
        .bind(s.account_id)
        .fetch_optional(&st.db.pool)
        .await?
        .map(|r| r.i("vp"))
        .unwrap_or(0);
    Ok(Json(json!({"sites": out, "vp": vp, "now": iso(t)})).into_response())
}

/// POST /v1/shop/vote/{site}/start â€” the site URL with a fresh signed one-time token (per-site cooldown applies).
pub async fn start(State(st): State<AppState>, AnyAuth(s): AnyAuth, Path(id): Path<String>) -> ApiResult<Response> {
    require_enabled(&st)?;
    super::limit(&st, &format!("vote-start:{}", s.account_id), 20, 3600)?;
    let site = site(&st, &id).await?.filter(|x| x.enabled).ok_or_else(unavailable)?;
    super::require_not_banned(&st, s.account_id).await?;
    let t = now();
    let n = next_at(last_credit(&st, &st.db.pool, s.account_id, &site.id).await?, site.cooldown_h);
    if n > t {
        return Err(ApiError::new(
            StatusCode::CONFLICT,
            "vote_cooldown",
            format!("You can vote on {} again at {}", site.name, iso(n)),
        ));
    }
    let exp = t + TOKEN_TTL;
    let token = sign_token(&st, s.account_id, &site.id, exp);
    sqlx::query(
        &st.db
            .sql("INSERT INTO {web}.shop_vote (token_hash, account_id, site_id, started_at, expires_at) VALUES (?, ?, ?, ?, ?)"),
    )
    .bind(&hash_token(&token)[..])
    .bind(s.account_id)
    .bind(&site.id)
    .bind(t)
    .bind(exp)
    .execute(&st.db.pool)
    .await?;
    let url = site.url_template.replace("{token}", &token);
    Ok(Json(json!({"site": site.id, "url": url, "expiresAt": iso(exp)})).into_response())
}

/// GET|POST /v1/shop/vote/callback/{site}?token=â€¦&ts=â€¦&sig=â€¦ â€” the site's postback. No session, no CSRF: only the site's
/// own credential (HMAC and/or IP) and our token MAC + one-time DB row make a credit.
pub async fn callback(State(st): State<AppState>, ClientIp(ip): ClientIp, Path(id): Path<String>, Query(q): Query<HashMap<String, String>>) -> ApiResult<Response> {
    require_enabled(&st)?;
    super::limit(&st, &format!("vote-cb:{}", crate::security::ip_prefix(ip)), 600, 60)?;
    let site = site(&st, &id).await?.filter(|x| x.enabled).ok_or_else(unavailable)?;
    let bad_sig = || super::err("invalid_signature", "Vote postback not verified");
    let token = q.get("token").map(String::as_str).unwrap_or("");
    // 1. the site's credential
    if site.verify.contains("ip") && !site.ip_allow.contains(&normalize_ip(ip)) {
        tracing::warn!(site = %site.id, client = %crate::security::ip_prefix(ip), "vote postback from a non-allowed IP");
        return Err(ApiError::new(StatusCode::FORBIDDEN, "ip_not_allowed", "Vote postback from a non-allowed address"));
    }
    if site.verify.contains("hmac") {
        let secret = site.secret.as_deref().ok_or_else(bad_sig)?;
        let ts: i64 = q.get("ts").and_then(|v| v.parse().ok()).ok_or_else(bad_sig)?;
        let sig = q.get("sig").map(|s| s.to_ascii_lowercase()).unwrap_or_default();
        if (now() - ts).abs() > SIG_WINDOW || !ct_eq(sig.as_bytes(), postback_sig(secret, &site.id, token, ts).as_bytes()) {
            tracing::warn!(site = %site.id, "vote postback with a bad signature");
            return Err(bad_sig());
        }
    }
    // 2. our token: MAC, site, one-time row
    let (account_id, tsite, exp) = parse_token(&st, token).ok_or_else(bad_sig)?;
    if tsite != site.id {
        return Err(bad_sig());
    }
    let unknown = || ApiError::new(StatusCode::NOT_FOUND, "unknown_vote", "No vote was started with this token");
    let th = hash_token(token);
    let row = sqlx::query(&st.db.sql("SELECT account_id, credited_at FROM {web}.shop_vote WHERE token_hash = ? AND site_id = ?"))
        .bind(&th[..])
        .bind(&site.id)
        .fetch_optional(&st.db.pool)
        .await?
        .ok_or_else(unknown)?;
    if row.i("account_id") as u32 != account_id {
        return Err(unknown());
    }
    if row.oi("credited_at").is_some() {
        return Ok(Json(json!({"ok": true, "credited": false, "duplicate": true})).into_response());
    }
    if exp < now() {
        return Err(ApiError::new(StatusCode::GONE, "vote_expired", "This vote token has expired"));
    }
    let exists = sqlx::query(&st.db.sql("SELECT 1 AS x FROM {auth}.account WHERE id = ?"))
        .bind(account_id)
        .fetch_optional(&st.db.pool)
        .await?
        .is_some();
    if !exists {
        return Err(unknown());
    }
    // 3. credit once, cooldown re-checked under the wallet lock
    let mut tx = st.db.pool.begin().await?;
    let mut w = lock_wallet(&mut tx, &st, account_id).await?;
    let t = now();
    if next_at(last_credit(&st, &mut *tx, account_id, &site.id).await?, site.cooldown_h) > t {
        return Err(ApiError::new(StatusCode::CONFLICT, "vote_cooldown", "This account already voted on this site recently"));
    }
    let done = sqlx::query(&st.db.sql("UPDATE {web}.shop_vote SET credited_at = ?, vp = ? WHERE token_hash = ? AND credited_at IS NULL"))
        .bind(t)
        .bind(site.vp_reward)
        .bind(&th[..])
        .execute(&mut *tx)
        .await?
        .rows_affected();
    if done == 0 {
        return Ok(Json(json!({"ok": true, "credited": false, "duplicate": true})).into_response());
    }
    let actor = format!("vote:{}", site.id);
    credit_vp(&mut tx, &st, account_id, &mut w, site.vp_reward, "vote", None, &actor, Some(&site.name)).await?;
    notice_tx(&mut tx, &st, account_id, "balance", None, None).await?;
    audit_tx(
        &mut tx,
        &st,
        None,
        "provider",
        "vote.credit",
        None,
        json!({"accountId": account_id, "site": site.id, "vp": site.vp_reward}),
    )
    .await?;
    tx.commit().await?;
    Ok(Json(json!({"ok": true, "credited": true, "vp": site.vp_reward})).into_response())
}

// ------------------------------------------------------------------ staff

fn admin_json(s: &Site) -> Value {
    json!({
        "id": s.id, "name": s.name, "urlTemplate": s.url_template, "cooldownHours": s.cooldown_h, "vpReward": s.vp_reward,
        "verify": s.verify, "hasSecret": s.secret.is_some(),
        "ipAllow": s.ip_allow.iter().map(|i| i.to_string()).collect::<Vec<_>>(), "enabled": s.enabled, "sort": s.sort,
    })
}

/// GET /v1/shop/admin/vote/sites
pub async fn admin_list(State(st): State<AppState>, StaffAuth(_s): StaffAuth) -> ApiResult<Response> {
    let all = sites(&st, false).await?;
    Ok(Json(json!({"sites": all.iter().map(admin_json).collect::<Vec<_>>()})).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase", deny_unknown_fields)]
pub struct SiteBody {
    id: Option<String>,
    name: Option<String>,
    url_template: Option<String>,
    cooldown_hours: Option<i64>,
    vp_reward: Option<i64>,
    verify: Option<String>,
    secret: Option<String>,
    ip_allow: Option<Vec<String>>,
    enabled: Option<bool>,
    sort: Option<i64>,
}

fn apply(s: &mut Site, b: SiteBody) -> ApiResult<()> {
    if let Some(v) = b.name {
        let v = v.trim().to_string();
        if !(2..=64).contains(&v.chars().count()) {
            return Err(ApiError::invalid("name", "2-64 characters"));
        }
        s.name = v;
    }
    if let Some(v) = b.url_template {
        if !(v.starts_with("https://") || v.starts_with("http://")) || !v.contains("{token}") || v.len() > 512 {
            return Err(ApiError::invalid("urlTemplate", "An http(s) URL containing {token}"));
        }
        s.url_template = v;
    }
    if let Some(v) = b.cooldown_hours {
        if !(1..=168).contains(&v) {
            return Err(ApiError::invalid("cooldownHours", "1-168 hours"));
        }
        s.cooldown_h = v;
    }
    if let Some(v) = b.vp_reward {
        if !(1..=100).contains(&v) {
            return Err(ApiError::invalid("vpReward", "1-100 VP"));
        }
        s.vp_reward = v;
    }
    if let Some(v) = b.verify {
        if !matches!(v.as_str(), "hmac" | "ip" | "hmac_ip") {
            return Err(ApiError::invalid("verify", "hmac, ip or hmac_ip"));
        }
        s.verify = v;
    }
    if let Some(v) = b.secret {
        if !v.is_empty() && !(16..=128).contains(&v.len()) {
            return Err(ApiError::invalid("secret", "16-128 characters (empty clears it)"));
        }
        s.secret = Some(v).filter(|x| !x.is_empty());
    }
    if let Some(v) = b.ip_allow {
        let mut out = Vec::new();
        for x in v {
            out.push(normalize_ip(x.trim().parse::<IpAddr>().map_err(|_| ApiError::invalid("ipAllow", "IP addresses only"))?));
        }
        s.ip_allow = out;
    }
    if let Some(v) = b.sort {
        s.sort = v.clamp(-1000, 1000);
    }
    if let Some(v) = b.enabled {
        s.enabled = v;
    }
    // no honour-system credit: an enabled site must have the credential its verify mode needs
    if s.enabled && ((s.verify.contains("hmac") && s.secret.is_none()) || (s.verify.contains("ip") && s.ip_allow.is_empty())) {
        return Err(ApiError::invalid(
            "enabled",
            "Set the postback secret / IP allow-list this verify mode needs before enabling",
        ));
    }
    Ok(())
}

async fn save(st: &AppState, staff: u32, s: &Site, action: &str) -> ApiResult<()> {
    let t = now();
    let ipl = s.ip_allow.iter().map(|i| i.to_string()).collect::<Vec<_>>().join(",");
    let mut tx = st.db.pool.begin().await?;
    sqlx::query(&st.db.sql(
        "INSERT INTO {web}.shop_vote_site (id, name, url_template, cooldown_h, vp_reward, verify, secret, ip_allow, enabled, sort, created_at, updated_at) \
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON DUPLICATE KEY UPDATE name = VALUES(name), url_template = VALUES(url_template), \
         cooldown_h = VALUES(cooldown_h), vp_reward = VALUES(vp_reward), verify = VALUES(verify), secret = VALUES(secret), \
         ip_allow = VALUES(ip_allow), enabled = VALUES(enabled), sort = VALUES(sort), updated_at = VALUES(updated_at)",
    ))
    .bind(&s.id)
    .bind(&s.name)
    .bind(&s.url_template)
    .bind(s.cooldown_h)
    .bind(s.vp_reward)
    .bind(&s.verify)
    .bind(&s.secret)
    .bind(Some(ipl).filter(|x| !x.is_empty()))
    .bind(s.enabled)
    .bind(s.sort)
    .bind(t)
    .bind(t)
    .execute(&mut *tx)
    .await?;
    let mut d = admin_json(s);
    d["urlTemplate"] = Value::Null;
    audit_tx(&mut tx, st, Some(staff), "gm", action, None, d).await?;
    tx.commit().await?;
    Ok(())
}

/// POST /v1/shop/admin/vote/sites â€” add a site (always created disabled).
pub async fn admin_create(State(st): State<AppState>, StaffAuth(s): StaffAuth, JsonBody(mut b): JsonBody<SiteBody>) -> ApiResult<Response> {
    let id = b.id.take().unwrap_or_default();
    if !valid_id(&id) {
        return Err(ApiError::invalid("id", "2-32 characters of a-z, 0-9, -"));
    }
    if site(&st, &id).await?.is_some() {
        return Err(ApiError::new(StatusCode::CONFLICT, "exists", "A vote site with this id exists"));
    }
    if b.name.is_none() || b.url_template.is_none() {
        return Err(ApiError::invalid("name", "name and urlTemplate are required"));
    }
    b.enabled = Some(false);
    let mut x = Site {
        id,
        name: String::new(),
        url_template: String::new(),
        cooldown_h: 12,
        vp_reward: 1,
        verify: "hmac".into(),
        secret: None,
        ip_allow: Vec::new(),
        enabled: false,
        sort: 0,
    };
    apply(&mut x, b)?;
    save(&st, s.account_id, &x, "vote.site.create").await?;
    Ok((StatusCode::CREATED, Json(admin_json(&x))).into_response())
}

/// PATCH /v1/shop/admin/vote/sites/{id} â€” edit, enable or disable.
pub async fn admin_patch(State(st): State<AppState>, StaffAuth(s): StaffAuth, Path(id): Path<String>, JsonBody(b): JsonBody<SiteBody>) -> ApiResult<Response> {
    if b.id.is_some() {
        return Err(ApiError::invalid("id", "The id cannot change"));
    }
    let mut x = site(&st, &id).await?.ok_or_else(ApiError::not_found)?;
    let was = x.enabled;
    apply(&mut x, b)?;
    let action = match (was, x.enabled) {
        (false, true) => "vote.site.enable",
        (true, false) => "vote.site.disable",
        _ => "vote.site.update",
    };
    save(&st, s.account_id, &x, action).await?;
    Ok(Json(admin_json(&x)).into_response())
}
