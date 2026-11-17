//! World Database (LAUNCHER addendum): search and detail of items / quests / NPCs (bb_world, read-only) and
//! spells / zones (server DataDir DBCs). Paginated (worlddb.page_size, max worlddb.max_page pages), rate-limited.

use super::{ip_key, limit};
use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::extract::ClientIp;
use crate::validate;
use crate::AppState;
use axum::extract::{Path, Query, State};
use axum::http::{header, HeaderValue};
use axum::response::{IntoResponse, Response};
use axum::Json;
use serde::Deserialize;
use serde_json::{json, Value};

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct DbQuery {
    #[serde(rename = "type")]
    kind: Option<String>,
    q: Option<String>,
    page: Option<u32>,
}

fn cached(v: Value) -> Response {
    let mut r = Json(v).into_response();
    r.headers_mut().insert(header::CACHE_CONTROL, HeaderValue::from_static("public, max-age=300"));
    r
}

/// GET /v1/db/search?type=item|quest|npc|spell|zone&q=&page=1 → {type, q, page, pageSize, hasMore, results}
pub async fn search(State(st): State<AppState>, ClientIp(ip): ClientIp, Query(q): Query<DbQuery>) -> ApiResult<Response> {
    let kind = q.kind.as_deref().unwrap_or("item");
    let text = validate::search_text(q.q.as_deref().unwrap_or(""), 2).ok_or_else(|| ApiError::invalid("q", "q must be at least 2 characters"))?;
    let page = q.page.unwrap_or(1);
    if page == 0 || page > st.cfg.worlddb.max_page {
        return Err(ApiError::invalid("page", format!("page must be 1..={}", st.cfg.worlddb.max_page)));
    }
    limit(&st, &format!("armory:{}", ip_key(ip)), st.cfg.limits.armory_search_per_min, 60)?;
    let size = st.cfg.worlddb.page_size;
    let offset = (page - 1) * size;
    let id: i64 = text.parse().unwrap_or(-1);
    let like = format!("%{}%", validate::like_escape(&text));
    let (mut results, more): (Vec<Value>, bool) = match kind {
        "item" | "quest" | "npc" => {
            let sql = match kind {
                "item" => {
                    "SELECT entry AS id, name, Quality, ItemLevel, RequiredLevel, class, subclass, InventoryType, displayid FROM {world}.item_template \
                           WHERE name LIKE ? ESCAPE '\\\\' OR entry = ? ORDER BY (entry = ?) DESC, ItemLevel DESC, entry LIMIT ? OFFSET ?"
                }
                "quest" => {
                    "SELECT ID AS id, LogTitle AS name, QuestLevel, MinLevel FROM {world}.quest_template \
                            WHERE LogTitle LIKE ? ESCAPE '\\\\' OR ID = ? ORDER BY (ID = ?) DESC, QuestLevel, ID LIMIT ? OFFSET ?"
                }
                _ => {
                    "SELECT entry AS id, name, subname, minlevel, maxlevel, `rank` FROM {world}.creature_template \
                      WHERE name LIKE ? ESCAPE '\\\\' OR entry = ? ORDER BY (entry = ?) DESC, maxlevel DESC, entry LIMIT ? OFFSET ?"
                }
            };
            let rows = sqlx::query(&st.db.sql(sql))
                .bind(&like)
                .bind(id)
                .bind(id)
                .bind(size + 1)
                .bind(offset)
                .fetch_all(&st.db.pool)
                .await?;
            let more = rows.len() as u32 > size;
            let v = rows
                .iter()
                .take(size as usize)
                .map(|r| match kind {
                    "item" => json!({"id": r.i("id"), "name": r.s("name"), "quality": r.i("Quality"), "itemLevel": r.i("ItemLevel"), "requiredLevel": r.i("RequiredLevel"), "class": r.i("class"), "subclass": r.i("subclass"), "inventoryType": r.i("InventoryType"), "displayId": r.i("displayid")}),
                    "quest" => json!({"id": r.i("id"), "name": r.s("name"), "level": r.i("QuestLevel"), "minLevel": r.i("MinLevel")}),
                    _ => json!({"id": r.i("id"), "name": r.s("name"), "subname": r.os("subname").filter(|s| !s.is_empty()), "minLevel": r.i("minlevel"), "maxLevel": r.i("maxlevel"), "rank": r.i("rank")}),
                })
                .collect();
            (v, more)
        }
        "spell" => {
            let dbc = st.dbc();
            let needle = text.to_lowercase();
            let mut it = dbc
                .spells
                .iter()
                .filter(|s| s.id as i64 == id || s.name.to_lowercase().contains(&needle))
                .skip(offset as usize);
            let v: Vec<Value> = it
                .by_ref()
                .take(size as usize)
                .map(|s| json!({"id": s.id, "name": s.name, "rank": (!s.rank.is_empty()).then_some(&s.rank)}))
                .collect();
            (v, it.next().is_some())
        }
        "zone" => {
            let dbc = st.dbc();
            let needle = text.to_lowercase();
            let mut zones: Vec<_> = dbc
                .zones
                .values()
                .filter(|a| !a.name.is_empty() && (a.id as i64 == id || a.name.to_lowercase().contains(&needle)))
                .collect();
            zones.sort_by_key(|a| (a.parent != 0, a.id));
            let more = zones.len() > (offset + size) as usize;
            let v = zones
                .iter()
                .skip(offset as usize)
                .take(size as usize)
                .map(|a| json!({"id": a.id, "name": a.name, "map": a.map, "parentId": (a.parent != 0).then_some(a.parent), "parent": dbc.zone(a.parent as i64)}))
                .collect();
            (v, more)
        }
        _ => return Err(ApiError::invalid("type", "type must be item, quest, npc, spell or zone")),
    };
    results.truncate(size as usize);
    Ok(cached(
        json!({"type": kind, "q": text, "page": page, "pageSize": size, "hasMore": more, "results": results}),
    ))
}

/// GET /v1/db/{items|quests|npcs|spells|zones}/{id}
pub async fn detail(State(st): State<AppState>, ClientIp(ip): ClientIp, Path((kind, id)): Path<(String, u32)>) -> ApiResult<Response> {
    limit(&st, &format!("read:{}", ip_key(ip)), st.cfg.limits.reads_per_min, 60)?;
    let v = match kind.as_str() {
        "items" => item(&st, id).await?,
        "quests" => quest(&st, id).await?,
        "npcs" => npc(&st, id).await?,
        "spells" => {
            let dbc = st.dbc();
            let s = dbc.spell_index.get(&id).map(|&i| &dbc.spells[i]).ok_or_else(ApiError::not_found)?;
            json!({"id": s.id, "name": s.name, "rank": s.rank, "description": s.description})
        }
        "zones" => {
            let dbc = st.dbc();
            let a = dbc.zones.get(&id).ok_or_else(ApiError::not_found)?;
            json!({"id": a.id, "name": a.name, "map": a.map, "parentId": (a.parent != 0).then_some(a.parent), "parent": dbc.zone(a.parent as i64)})
        }
        _ => return Err(ApiError::not_found()),
    };
    Ok(cached(v))
}

async fn item(st: &AppState, id: u32) -> ApiResult<Value> {
    let mut cols = vec![
        "entry",
        "displayid",
        "name",
        "description",
        "Quality",
        "ItemLevel",
        "RequiredLevel",
        "class",
        "subclass",
        "InventoryType",
        "bonding",
        "armor",
        "dmg_min1",
        "dmg_max1",
        "dmg_type1",
        "delay",
        "SellPrice",
        "BuyPrice",
        "MaxDurability",
        "AllowableClass",
        "AllowableRace",
        "itemset",
        "stackable",
    ]
    .into_iter()
    .map(String::from)
    .collect::<Vec<_>>();
    for i in 1..=10 {
        cols.push(format!("stat_type{i}"));
        cols.push(format!("stat_value{i}"));
    }
    for i in 1..=5 {
        cols.push(format!("spellid_{i}"));
        cols.push(format!("spelltrigger_{i}"));
    }
    let sql = st.db.sql(&format!("SELECT {} FROM {{world}}.item_template WHERE entry = ?", cols.join(", ")));
    let r = sqlx::query(&sql).bind(id).fetch_optional(&st.db.pool).await?.ok_or_else(ApiError::not_found)?;
    let stats: Vec<Value> = (1..=10)
        .filter_map(|i| {
            let t = r.i(&format!("stat_type{i}"));
            let v = r.i(&format!("stat_value{i}"));
            (v != 0).then(|| json!({"type": t, "value": v}))
        })
        .collect();
    let dbc = st.dbc();
    let spells: Vec<Value> = (1..=5)
        .filter_map(|i| {
            let sid = r.i(&format!("spellid_{i}"));
            (sid > 0).then(|| {
                let name = dbc.spell_index.get(&(sid as u32)).map(|&x| dbc.spells[x].name.clone());
                json!({"id": sid, "trigger": r.i(&format!("spelltrigger_{i}")), "name": name})
            })
        })
        .collect();
    Ok(json!({
        "id": r.i("entry"), "name": r.s("name"), "description": r.os("description").filter(|d| !d.is_empty()),
        "quality": r.i("Quality"), "itemLevel": r.i("ItemLevel"), "requiredLevel": r.i("RequiredLevel"),
        "class": r.i("class"), "subclass": r.i("subclass"), "inventoryType": r.i("InventoryType"), "bonding": r.i("bonding"),
        "armor": r.i("armor"), "damage": {"min": r.of("dmg_min1"), "max": r.of("dmg_max1"), "type": r.i("dmg_type1"), "delayMs": r.i("delay")},
        "sellPrice": r.i("SellPrice"), "buyPrice": r.i("BuyPrice"), "maxDurability": r.i("MaxDurability"),
        "allowableClass": r.i("AllowableClass"), "allowableRace": r.i("AllowableRace"), "itemSet": r.i("itemset"), "stackable": r.i("stackable"),
        "stats": stats, "spells": spells, "displayId": r.i("displayid"),
    }))
}

async fn quest(st: &AppState, id: u32) -> ApiResult<Value> {
    let mut cols: Vec<String> = [
        "ID",
        "LogTitle",
        "LogDescription",
        "QuestDescription",
        "QuestLevel",
        "MinLevel",
        "QuestSortID",
        "RewardMoney",
        "AllowableRaces",
        "RewardNextQuest",
        "Flags",
    ]
    .into_iter()
    .map(String::from)
    .collect();
    for i in 1..=4 {
        cols.push(format!("RewardItem{i}"));
        cols.push(format!("RewardAmount{i}"));
    }
    for i in 1..=6 {
        cols.push(format!("RewardChoiceItemID{i}"));
        cols.push(format!("RewardChoiceItemQuantity{i}"));
    }
    let sql = st.db.sql(&format!("SELECT {} FROM {{world}}.quest_template WHERE ID = ?", cols.join(", ")));
    let r = sqlx::query(&sql).bind(id).fetch_optional(&st.db.pool).await?.ok_or_else(ApiError::not_found)?;
    let rewards: Vec<(i64, i64)> = (1..=4)
        .map(|i| (r.i(&format!("RewardItem{i}")), r.i(&format!("RewardAmount{i}"))))
        .filter(|(e, _)| *e > 0)
        .collect();
    let choices: Vec<(i64, i64)> = (1..=6)
        .map(|i| (r.i(&format!("RewardChoiceItemID{i}")), r.i(&format!("RewardChoiceItemQuantity{i}"))))
        .filter(|(e, _)| *e > 0)
        .collect();
    let ids: Vec<i64> = rewards.iter().chain(choices.iter()).map(|(e, _)| *e).collect();
    let mut names = std::collections::HashMap::new();
    if !ids.is_empty() {
        let ph = vec!["?"; ids.len()].join(",");
        let sql = st.db.sql(&format!("SELECT entry, name, Quality FROM {{world}}.item_template WHERE entry IN ({ph})"));
        let mut qy = sqlx::query(&sql);
        for i in &ids {
            qy = qy.bind(*i);
        }
        for row in qy.fetch_all(&st.db.pool).await? {
            names.insert(row.i("entry"), (row.s("name"), row.i("Quality")));
        }
    }
    let item = |(e, n): &(i64, i64)| {
        let (name, q) = names.get(e).cloned().unwrap_or_default();
        json!({"id": e, "count": n, "name": name, "quality": q})
    };
    Ok(json!({
        "id": r.i("ID"), "name": r.s("LogTitle"), "objectives": r.os("LogDescription"), "description": r.os("QuestDescription"),
        "level": r.i("QuestLevel"), "minLevel": r.i("MinLevel"), "zoneOrSort": r.i("QuestSortID"), "rewardMoney": r.i("RewardMoney"),
        "allowableRaces": r.i("AllowableRaces"), "nextQuest": r.i("RewardNextQuest"), "flags": r.i("Flags"),
        "rewardItems": rewards.iter().map(item).collect::<Vec<_>>(), "rewardChoices": choices.iter().map(item).collect::<Vec<_>>(),
    }))
}

async fn npc(st: &AppState, id: u32) -> ApiResult<Value> {
    let r = sqlx::query(
        &st.db
            .sql("SELECT entry, name, subname, minlevel, maxlevel, `rank`, type, family, faction, npcflag FROM {world}.creature_template WHERE entry = ?"),
    )
    .bind(id)
    .fetch_optional(&st.db.pool)
    .await?
    .ok_or_else(ApiError::not_found)?;
    Ok(json!({
        "id": r.i("entry"), "name": r.s("name"), "subname": r.os("subname").filter(|s| !s.is_empty()), "minLevel": r.i("minlevel"), "maxLevel": r.i("maxlevel"),
        "rank": r.i("rank"), "type": r.i("type"), "family": r.i("family"), "faction": r.i("faction"), "npcFlags": r.i("npcflag"),
    }))
}
