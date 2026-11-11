//! Realm status (LAUNCHER §2.3.1 / §2.4, WEBSITE §2.3.7) from bb_auth.realmlist + uptime and
//! bb_characters.characters.online, plus a TCP probe of the authserver; history from bb_web.status_sample.
//!
//! `online` = the realm row is not flagged offline (REALM_FLAG_OFFLINE = 0x02) **and** the worldserver refreshed its
//! `uptime` row recently (it does so every UpdateUptimeInterval; a crashed worldserver stops refreshing it).
//! `authOnline` = the authserver accepts TCP on its port. Website/launcher: online → "Online",
//! !online && authOnline → "Login server only", neither → "Offline".

use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::security::{iso, now};
use crate::AppState;
use axum::extract::{Query, State};
use axum::http::{header, HeaderValue};
use axum::response::{IntoResponse, Response};
use axum::Json;
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::time::{Duration, Instant};

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct RealmStatus {
    pub name: String,
    pub online: bool,
    pub auth_online: bool,
    pub flags: i64,
    pub population: f64,
    pub uptime_sec: i64,
    pub players_online: i64,
    pub build: i64,
    pub dbc_set: String,
    pub checked_at: String,
}

async fn auth_probe(st: &AppState) -> bool {
    let addr = format!("{}:{}", st.cfg.realm.auth_host, st.cfg.realm.auth_port);
    matches!(tokio::time::timeout(Duration::from_millis(1500), tokio::net::TcpStream::connect(addr)).await, Ok(Ok(_)))
}

pub async fn compute(st: &AppState) -> ApiResult<RealmStatus> {
    let realm = sqlx::query(&st.db.sql("SELECT name, flag, population, gamebuild FROM {auth}.realmlist WHERE id = ?"))
        .bind(st.cfg.realm.id)
        .fetch_optional(&st.db.pool)
        .await?;
    let up = sqlx::query(&st.db.sql("SELECT starttime, uptime FROM {auth}.uptime WHERE realmid = ? ORDER BY starttime DESC LIMIT 1"))
        .bind(st.cfg.realm.id)
        .fetch_optional(&st.db.pool)
        .await?;
    let players = sqlx::query(&st.db.sql(
        "SELECT COUNT(*) AS n FROM {chars}.characters c WHERE c.online > 0 AND NOT EXISTS (SELECT 1 FROM {auth}.account_access aa WHERE aa.id = c.account AND aa.gmlevel > 0)",
    ))
    .fetch_one(&st.db.pool)
    .await?
    .i("n");
    let auth_online = auth_probe(st).await;
    let t = now();
    let (start, uptime) = up.as_ref().map(|r| (r.i("starttime"), r.i("uptime"))).unwrap_or((0, 0));
    let fresh = start > 0 && t - (start + uptime) <= 3 * st.cfg.realm.uptime_interval_secs.max(1) + 30;
    let flags = realm.as_ref().map(|r| r.i("flag")).unwrap_or(2);
    let online = realm.is_some() && flags & 0x02 == 0 && fresh;
    Ok(RealmStatus {
        name: realm.as_ref().map(|r| r.s("name")).unwrap_or_default(),
        online,
        auth_online,
        flags,
        population: realm.as_ref().and_then(|r| r.of("population")).unwrap_or(0.0),
        uptime_sec: if online { (t - start).max(0) } else { 0 },
        players_online: if online { players } else { 0 },
        build: realm.as_ref().map(|r| r.i("gamebuild")).unwrap_or(12340),
        dbc_set: st.cfg.realm.dbc_set.clone(),
        checked_at: iso(t),
    })
}

/// GET /v1/realm/status — cached for realm.status_cache_secs (15 s), `Cache-Control: public, max-age=15`.
pub async fn status(State(st): State<AppState>, crate::extract::ClientIp(ip): crate::extract::ClientIp) -> ApiResult<Response> {
    super::limit(&st, &format!("read:{}", super::ip_key(ip)), st.cfg.limits.reads_per_min, 60)?;
    let ttl = Duration::from_secs(st.cfg.realm.status_cache_secs);
    let mut cache = st.status_cache.lock().await;
    let s = match cache.as_ref() {
        Some((at, s)) if at.elapsed() < ttl => s.clone(),
        _ => {
            let s = compute(&st).await.map_err(|_| ApiError::unavailable("Status service unavailable"))?;
            *cache = Some((Instant::now(), s.clone()));
            s
        }
    };
    drop(cache);
    let mut res = Json(s).into_response();
    res.headers_mut().insert(
        header::CACHE_CONTROL,
        HeaderValue::from_str(&format!("public, max-age={}", st.cfg.realm.status_cache_secs)).unwrap(),
    );
    Ok(res)
}

/// Store one sample (called by the background sampler).
pub async fn sample(st: &AppState) -> ApiResult<()> {
    let s = compute(st).await?;
    let step = st.cfg.realm.sample_interval_secs.max(10) as i64;
    let t = now() / step * step;
    sqlx::query(
        &st.db
            .sql("INSERT IGNORE INTO {web}.status_sample (t, online, auth_online, players_online) VALUES (?, ?, ?, ?)"),
    )
    .bind(t)
    .bind(s.online as i8)
    .bind(s.auth_online as i8)
    .bind(s.players_online.max(0) as u32)
    .execute(&st.db.pool)
    .await?;
    *st.status_cache.lock().await = Some((Instant::now(), s));
    Ok(())
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct HistoryQuery {
    range: Option<String>,
}

/// GET /v1/realm/status/history?range=24h|7d → {range, step, points:[{t, online, playersOnline, samples}]}.
/// A bucket is online when at least half of its samples were; `samples: 0` marks a gap (API not running).
pub async fn history(State(st): State<AppState>, crate::extract::ClientIp(ip): crate::extract::ClientIp, Query(q): Query<HistoryQuery>) -> ApiResult<Response> {
    super::limit(&st, &format!("read:{}", super::ip_key(ip)), st.cfg.limits.reads_per_min, 60)?;
    let range = if q.range.as_deref() == Some("7d") { "7d" } else { "24h" };
    let (step, n): (i64, i64) = if range == "7d" { (3600, 168) } else { (600, 144) };
    let end = now() / step * step + step;
    let start = end - n * step;
    let rows = sqlx::query(&st.db.sql(
        "SELECT CAST(FLOOR((t - ?) / ?) AS SIGNED) AS b, CAST(COUNT(*) AS SIGNED) AS n, CAST(SUM(online) AS SIGNED) AS up, CAST(MAX(players_online) AS SIGNED) AS p \
         FROM {web}.status_sample WHERE t >= ? AND t < ? GROUP BY b",
    ))
    .bind(start)
    .bind(step)
    .bind(start)
    .bind(end)
    .fetch_all(&st.db.pool)
    .await?;
    let mut buckets = vec![(0i64, 0i64, 0i64); n as usize];
    for r in &rows {
        let b = r.i("b");
        if (0..n).contains(&b) {
            buckets[b as usize] = (r.i("n"), r.i("up"), r.i("p"));
        }
    }
    let points: Vec<_> = buckets
        .iter()
        .enumerate()
        .map(|(i, (cnt, up, p))| {
            let online = *cnt > 0 && up * 2 >= *cnt;
            json!({"t": iso(start + i as i64 * step), "online": online, "playersOnline": if online { *p } else { 0 }, "samples": cnt})
        })
        .collect();
    Ok(Json(json!({"range": range, "step": step, "points": points})).into_response())
}
