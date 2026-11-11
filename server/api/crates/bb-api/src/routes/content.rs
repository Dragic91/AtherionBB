//! News / patch notes / timeline / development feed for the launcher, served from the website content build
//! (`website/dist-feed`, written by `website/scripts/export-news.ts`) or any folder set as content.dir. Only fixed
//! file names are read; the JSON is parsed before it is served.

use super::{ip_key, limit};
use crate::error::{ApiError, ApiResult};
use crate::extract::ClientIp;
use crate::AppState;
use axum::extract::{Path, State};
use axum::http::{header, HeaderValue};
use axum::response::{IntoResponse, Response};
use axum::Json;
use serde_json::{json, Value};

fn read_json(st: &AppState, file: &str) -> Option<Value> {
    if st.cfg.content.dir.is_empty() {
        return None;
    }
    let p = std::path::Path::new(&st.cfg.content.dir).join(file);
    let text = std::fs::read_to_string(p).ok()?;
    serde_json::from_str(&text).ok()
}

fn filtered_news(st: &AppState, categories: &[&str]) -> Option<Value> {
    let news = read_json(st, "news.json")?;
    let items: Vec<Value> = news["items"]
        .as_array()?
        .iter()
        .filter(|i| i["category"].as_str().is_some_and(|c| categories.contains(&c)))
        .cloned()
        .collect();
    Some(json!({"schema": 1, "items": items}))
}

/// GET /v1/content/{news|patch-notes|timeline|dev-feed}
pub async fn get(State(st): State<AppState>, ClientIp(ip): ClientIp, Path(name): Path<String>) -> ApiResult<Response> {
    limit(&st, &format!("read:{}", ip_key(ip)), st.cfg.limits.reads_per_min, 60)?;
    let v = match name.as_str() {
        "news" => read_json(&st, "news.json"),
        "patch-notes" => read_json(&st, "patch-notes.json").or_else(|| filtered_news(&st, &["release"])),
        "timeline" => read_json(&st, "timeline.json"),
        "dev-feed" => read_json(&st, "dev-feed.json").or_else(|| filtered_news(&st, &["news", "maintenance"])),
        _ => return Err(ApiError::not_found()),
    }
    .ok_or_else(ApiError::not_found)?;
    let mut r = Json(v).into_response();
    r.headers_mut().insert(header::CACHE_CONTROL, HeaderValue::from_static("public, max-age=60"));
    Ok(r)
}
