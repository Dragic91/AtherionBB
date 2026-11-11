//! Public Armory (WEBSITE §2.3.8): character / guild search, character and guild pages. Read-only, parameterised,
//! capped. Never listed: GM/staff accounts (account_access gmlevel > 0), accounts matching
//! armory.hidden_account_patterns (bots, BBTEST*), accounts set to hidden or scheduled for deletion, hidden
//! characters, deleted characters. Hidden = 404 exactly like unknown (no existence oracle).

use super::{ip_key, limit};
use crate::db::RowExt;
use crate::dbc::{slot_name, PROFESSIONS};
use crate::error::{ApiError, ApiResult};
use crate::extract::ClientIp;
use crate::security::{iso, now};
use crate::validate;
use crate::AppState;
use axum::extract::{Path, Query, State};
use axum::response::{IntoResponse, Response};
use axum::Json;
use serde::Deserialize;
use serde_json::{json, Value};
use sqlx::mysql::MySqlArguments;
use sqlx::query::Query as SqlQuery;
use sqlx::MySql;

/// `WHERE` fragment that keeps only publicly visible characters of alias `c`. Bind [`bind_patterns`] at the place
/// the fragment appears in the statement.
pub fn visible(st: &AppState, c: &str) -> String {
    let mut s = format!(
        "{c}.account <> 0 AND {c}.deleteDate IS NULL \
         AND NOT EXISTS (SELECT 1 FROM {{auth}}.account_access aa WHERE aa.id = {c}.account AND aa.gmlevel > 0) \
         AND NOT EXISTS (SELECT 1 FROM {{web}}.account_profile ap WHERE ap.account_id = {c}.account AND (ap.armory_visibility = 'hidden' OR ap.delete_after IS NOT NULL)) \
         AND NOT EXISTS (SELECT 1 FROM {{web}}.hidden_character hc WHERE hc.guid = {c}.guid)"
    );
    let n = st.cfg.armory.hidden_account_patterns.len();
    if n > 0 {
        let likes = vec!["ba.username LIKE ?"; n].join(" OR ");
        s.push_str(&format!(" AND NOT EXISTS (SELECT 1 FROM {{auth}}.account ba WHERE ba.id = {c}.account AND ({likes}))"));
    }
    s
}

pub fn bind_patterns<'q>(st: &'q AppState, mut q: SqlQuery<'q, MySql, MySqlArguments>) -> SqlQuery<'q, MySql, MySqlArguments> {
    for p in &st.cfg.armory.hidden_account_patterns {
        q = q.bind(p.as_str());
    }
    q
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct SearchQuery {
    q: Option<String>,
    #[serde(rename = "type")]
    kind: Option<String>,
}

/// GET /v1/armory/search?q=&type=character|guild → max 25 results, q ≥ 3 characters.
pub async fn search(State(st): State<AppState>, ClientIp(ip): ClientIp, Query(q): Query<SearchQuery>) -> ApiResult<Response> {
    let text = validate::search_text(q.q.as_deref().unwrap_or(""), 3).ok_or_else(|| ApiError::invalid("q", "q must be at least 3 characters"))?;
    limit(&st, &format!("armory:{}", ip_key(ip)), st.cfg.limits.armory_search_per_min, 60)?;
    let like = format!("%{}%", validate::like_escape(&text));
    let max = st.cfg.armory.max_results;
    if q.kind.as_deref() == Some("guild") {
        let sql = st.db.sql(&format!(
            "SELECT g.name, (SELECT COUNT(*) FROM {{chars}}.guild_member gm JOIN {{chars}}.characters c ON c.guid = gm.guid WHERE gm.guildid = g.guildid AND {}) AS members \
             FROM {{chars}}.guild g WHERE g.name LIKE ? ESCAPE '\\\\' ORDER BY members DESC, g.name LIMIT ?",
            visible(&st, "c")
        ));
        let rows = bind_patterns(&st, sqlx::query(&sql)).bind(&like).bind(max).fetch_all(&st.db.pool).await?;
        let out: Vec<Value> = rows.iter().map(|r| json!({"name": r.s("name"), "memberCount": r.i("members")})).collect();
        return Ok(Json(out).into_response());
    }
    let sql = st.db.sql(&format!(
        "SELECT c.name, c.level, c.race, c.class, g.name AS guild FROM {{chars}}.characters c \
         LEFT JOIN {{chars}}.guild_member gm ON gm.guid = c.guid LEFT JOIN {{chars}}.guild g ON g.guildid = gm.guildid \
         WHERE c.name COLLATE utf8mb4_unicode_ci LIKE ? ESCAPE '\\\\' AND {} ORDER BY c.level DESC, c.name LIMIT ?",
        visible(&st, "c")
    ));
    let rows = bind_patterns(&st, sqlx::query(&sql).bind(&like)).bind(max).fetch_all(&st.db.pool).await?;
    let dbc = st.dbc();
    let out: Vec<Value> = rows
        .iter()
        .map(|r| {
            let mut v = json!({"name": r.s("name"), "level": r.i("level"), "race": dbc.race(r.i("race")), "class": dbc.class(r.i("class"))});
            if let Some(g) = r.os("guild") {
                v["guild"] = json!(g);
            }
            v
        })
        .collect();
    Ok(Json(out).into_response())
}

fn last_seen(online: bool, logout: i64) -> &'static str {
    let age = now() - logout;
    if online || age < 86_400 {
        "today"
    } else if age < 7 * 86_400 {
        "week"
    } else {
        "earlier"
    }
}

/// GET /v1/armory/characters/{name}
pub async fn character(State(st): State<AppState>, ClientIp(ip): ClientIp, Path(name): Path<String>) -> ApiResult<Response> {
    limit(&st, &format!("read:{}", ip_key(ip)), st.cfg.limits.reads_per_min, 60)?;
    let name = validate::entity_name(&name).ok_or_else(ApiError::not_found)?;
    let sql = st.db.sql(&format!(
        "SELECT c.guid, c.name, c.level, c.race, c.class, c.gender, c.online, c.logout_time, c.totalKills, g.name AS guild FROM {{chars}}.characters c \
         LEFT JOIN {{chars}}.guild_member gm ON gm.guid = c.guid LEFT JOIN {{chars}}.guild g ON g.guildid = gm.guildid \
         WHERE c.name = ? AND {} LIMIT 1",
        visible(&st, "c")
    ));
    let r = bind_patterns(&st, sqlx::query(&sql).bind(validate::player_name_case(&name)))
        .fetch_optional(&st.db.pool)
        .await?
        .ok_or_else(ApiError::not_found)?;
    let guid = r.i("guid");
    let equipment = sqlx::query(&st.db.sql(
        "SELECT ci.slot, ii.itemEntry, it.name, it.Quality, it.ItemLevel FROM {chars}.character_inventory ci JOIN {chars}.item_instance ii ON ii.guid = ci.item \
         LEFT JOIN {world}.item_template it ON it.entry = ii.itemEntry WHERE ci.guid = ? AND ci.bag = 0 AND ci.slot < 19 ORDER BY ci.slot",
    ))
    .bind(guid)
    .fetch_all(&st.db.pool)
    .await?;
    let prof_ids = PROFESSIONS.iter().map(|(i, _)| i.to_string()).collect::<Vec<_>>().join(",");
    let skills = sqlx::query(&st.db.sql(&format!(
        "SELECT skill, value, max FROM {{chars}}.character_skills WHERE guid = ? AND skill IN ({prof_ids}) ORDER BY value DESC"
    )))
    .bind(guid)
    .fetch_all(&st.db.pool)
    .await?;
    let achievements = sqlx::query(&st.db.sql("SELECT achievement FROM {chars}.character_achievement WHERE guid = ?"))
        .bind(guid)
        .fetch_all(&st.db.pool)
        .await?;
    let dbc = st.dbc();
    let points: u32 = achievements
        .iter()
        .map(|a| dbc.achievement_points.get(&(a.i("achievement") as u32)).copied().unwrap_or(0))
        .sum();
    let mut v = json!({
        "name": r.s("name"),
        "level": r.i("level"),
        "race": dbc.race(r.i("race")),
        "class": dbc.class(r.i("class")),
        "gender": if r.i("gender") == 1 { "Female" } else { "Male" },
        "lastSeen": last_seen(r.i("online") != 0, r.i("logout_time")),
        "equipment": equipment.iter().map(|e| json!({
            "slot": slot_name(e.i("slot")), "itemId": e.i("itemEntry"),
            "name": e.os("name").unwrap_or_else(|| format!("Item #{}", e.i("itemEntry"))),
            "quality": e.i("Quality"), "itemLevel": e.i("ItemLevel")})).collect::<Vec<_>>(),
        "professions": skills.iter().map(|s| json!({"name": dbc.skill_name(s.i("skill")).unwrap_or_default(), "skill": s.i("value"), "max": s.i("max")})).collect::<Vec<_>>(),
        "achievementPoints": points,
        "achievements": achievements.len(),
        "honorKills": r.i("totalKills"),
        "badges": Vec::<String>::new(),
    });
    if let Some(g) = r.os("guild") {
        v["guild"] = json!(g);
    }
    Ok(Json(v).into_response())
}

/// GET /v1/armory/guilds/{name} — roster of visible members only.
pub async fn guild(State(st): State<AppState>, ClientIp(ip): ClientIp, Path(name): Path<String>) -> ApiResult<Response> {
    limit(&st, &format!("read:{}", ip_key(ip)), st.cfg.limits.reads_per_min, 60)?;
    let name = validate::entity_name(&name).ok_or_else(ApiError::not_found)?;
    let g = sqlx::query(&st.db.sql("SELECT guildid, name, createdate FROM {chars}.guild WHERE name = ? LIMIT 1"))
        .bind(&name)
        .fetch_optional(&st.db.pool)
        .await?
        .ok_or_else(ApiError::not_found)?;
    let sql = st.db.sql(&format!(
        "SELECT c.name, c.level, c.class, gr.rname FROM {{chars}}.guild_member gm JOIN {{chars}}.characters c ON c.guid = gm.guid \
         LEFT JOIN {{chars}}.guild_rank gr ON gr.guildid = gm.guildid AND gr.rid = gm.rank WHERE gm.guildid = ? AND {} ORDER BY gm.rank, c.level DESC, c.name LIMIT 1000",
        visible(&st, "c")
    ));
    let rows = bind_patterns(&st, sqlx::query(&sql).bind(g.i("guildid"))).fetch_all(&st.db.pool).await?;
    let dbc = st.dbc();
    let roster: Vec<Value> = rows
        .iter()
        .map(|r| json!({"name": r.s("name"), "level": r.i("level"), "class": dbc.class(r.i("class")), "rank": r.s("rname")}))
        .collect();
    Ok(Json(json!({"name": g.s("name"), "createdAt": iso(g.i("createdate")), "memberCount": roster.len(), "roster": roster})).into_response())
}
