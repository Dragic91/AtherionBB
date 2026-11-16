//! The signed-in account's characters (LAUNCHER addendum): list, character services via `at_login` flags, soft
//! delete / restore (CharDelete.Method = 1, the core's CHAR_UPD_DELETE_INFO / CHAR_UDP_RESTORE_DELETE_INFO), account
//! stats and friends/presence. Every write requires the character to be offline; delete/restore also require the
//! account to be out of the world (worldserver in-memory state — guilds, groups, the character cache — must not hold
//! the character), see README "Character services".

use super::{account_by_id, limit};
use crate::auth::{audit, AnyAuth};
use crate::db::RowExt;
use crate::dbc::{is_alliance, Dbc};
use crate::error::{ApiError, ApiResult};
use crate::extract::{ClientIp, JsonBody};
use crate::security::{iso, now};
use crate::AppState;
use axum::extract::{Path, State};
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use axum::Json;
use serde::Deserialize;
use serde_json::{json, Value};
use sqlx::Row;
use std::collections::BTreeMap;

/// AtLoginFlags (Player.h)
pub const AT_LOGIN_RENAME: i64 = 0x01;
pub const AT_LOGIN_CUSTOMIZE: i64 = 0x08;
pub const AT_LOGIN_CHANGE_FACTION: i64 = 0x40;
pub const AT_LOGIN_CHANGE_RACE: i64 = 0x80;

fn service_flag(s: &str) -> Option<i64> {
    match s {
        "rename" => Some(AT_LOGIN_RENAME),
        "customize" => Some(AT_LOGIN_CUSTOMIZE),
        "faction" => Some(AT_LOGIN_CHANGE_FACTION),
        "race" => Some(AT_LOGIN_CHANGE_RACE),
        _ => None,
    }
}

fn pending_services(at_login: i64) -> Vec<&'static str> {
    [
        ("rename", AT_LOGIN_RENAME),
        ("customize", AT_LOGIN_CUSTOMIZE),
        ("faction", AT_LOGIN_CHANGE_FACTION),
        ("race", AT_LOGIN_CHANGE_RACE),
    ]
    .into_iter()
    .filter(|(_, f)| at_login & f != 0)
    .map(|(n, _)| n)
    .collect()
}

fn char_json(r: &sqlx::mysql::MySqlRow, dbc: &Dbc, hidden: &[i64]) -> Value {
    let (race, class, zone) = (r.i("race"), r.i("class"), r.i("zone"));
    let guid = r.i("guid");
    json!({
        "guid": guid,
        "name": r.s("name"),
        "level": r.i("level"),
        "race": dbc.race(race),
        "raceId": race,
        "class": dbc.class(class),
        "classId": class,
        "gender": if r.i("gender") == 1 { "Female" } else { "Male" },
        "faction": if is_alliance(race) { "Alliance" } else { "Horde" },
        "zoneId": zone,
        "zone": dbc.zone(zone),
        "guild": r.os("guild"),
        "guildRank": r.os("guild_rank"),
        "online": r.i("online") != 0,
        "playedSec": r.i("totaltime"),
        "money": r.i("money"),
        "honorKills": r.i("totalKills"),
        "lastLogout": (r.i("logout_time") > 0).then(|| iso(r.i("logout_time"))),
        "pendingServices": pending_services(r.i("at_login")),
        "hidden": hidden.contains(&guid),
    })
}

const CHAR_SELECT: &str = "SELECT c.guid, c.name, c.race, c.class, c.gender, c.level, c.zone, c.online, c.totaltime, c.money, c.totalKills, c.logout_time, c.at_login, \
     g.name AS guild, gr.rname AS guild_rank FROM {chars}.characters c \
     LEFT JOIN {chars}.guild_member gm ON gm.guid = c.guid LEFT JOIN {chars}.guild g ON g.guildid = gm.guildid \
     LEFT JOIN {chars}.guild_rank gr ON gr.guildid = gm.guildid AND gr.rid = gm.rank";

pub async fn character_rows(st: &AppState, account_id: u32) -> ApiResult<Vec<Value>> {
    let rows = sqlx::query(&st.db.sql(&format!("{CHAR_SELECT} WHERE c.account = ? ORDER BY c.level DESC, c.name")))
        .bind(account_id)
        .fetch_all(&st.db.pool)
        .await?;
    let hidden: Vec<i64> = sqlx::query(&st.db.sql("SELECT guid FROM {web}.hidden_character WHERE account_id = ?"))
        .bind(account_id)
        .fetch_all(&st.db.pool)
        .await?
        .iter()
        .map(|r| r.i("guid"))
        .collect();
    let dbc = st.dbc();
    Ok(rows.iter().map(|r| char_json(r, &dbc, &hidden)).collect())
}

/// GET /v1/account/characters
pub async fn list(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    Ok(Json(character_rows(&st, s.account_id).await?).into_response())
}

fn keep_secs(st: &AppState) -> Option<i64> {
    (st.cfg.accounts.char_delete_keep_days > 0).then(|| st.cfg.accounts.char_delete_keep_days * 86400)
}

/// GET /v1/account/characters/deleted — restorable within CharDelete.KeepDays.
pub async fn deleted(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    let rows = sqlx::query(&st.db.sql(
        "SELECT guid, deleteInfos_Name AS name, race, class, gender, level, deleteDate FROM {chars}.characters WHERE deleteInfos_Account = ? AND account = 0 AND deleteDate IS NOT NULL ORDER BY deleteDate DESC LIMIT 50",
    ))
    .bind(s.account_id)
    .fetch_all(&st.db.pool)
    .await?;
    let dbc = st.dbc();
    let keep = keep_secs(&st);
    let t = now();
    let out: Vec<Value> = rows
        .iter()
        .filter(|r| keep.is_none_or(|k| r.i("deleteDate") + k > t))
        .map(|r| {
            json!({"guid": r.i("guid"), "name": r.s("name"), "level": r.i("level"), "race": dbc.race(r.i("race")), "class": dbc.class(r.i("class")),
                   "deletedAt": iso(r.i("deleteDate")), "restorableUntil": keep.map(|k| iso(r.i("deleteDate") + k))})
        })
        .collect();
    Ok(Json(out).into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct ServiceBody {
    service: Option<String>,
}

struct Owned {
    online: bool,
    at_login: i64,
    name: String,
    level: i64,
}

async fn owned(st: &AppState, account_id: u32, guid: u32) -> ApiResult<Owned> {
    let r = sqlx::query(&st.db.sql("SELECT online, at_login, name, level FROM {chars}.characters WHERE guid = ? AND account = ?"))
        .bind(guid)
        .bind(account_id)
        .fetch_optional(&st.db.pool)
        .await?
        .ok_or_else(ApiError::not_found)?;
    Ok(Owned {
        online: r.i("online") != 0,
        at_login: r.i("at_login"),
        name: r.s("name"),
        level: r.i("level"),
    })
}

/// POST /v1/account/characters/{guid}/services {service: rename|customize|faction|race} — sets the matching
/// `at_login` flag (CHAR_UPD_ADD_AT_LOGIN_FLAG); the client offers the change at the next character-select.
pub async fn service(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, Path(guid): Path<u32>, JsonBody(b): JsonBody<ServiceBody>) -> ApiResult<Response> {
    let name = b.service.unwrap_or_default();
    let flag = service_flag(&name)
        .filter(|_| st.cfg.accounts.character_services.contains(&name))
        .ok_or_else(|| ApiError::invalid("service", "Unknown or disabled service"))?;
    limit(&st, &format!("svc:{}", s.account_id), st.cfg.limits.services_per_hour, 3600)?;
    let c = owned(&st, s.account_id, guid).await?;
    if c.online {
        return Err(ApiError::conflict("character_online", "Log the character out first"));
    }
    if c.at_login & flag != 0 {
        return Err(ApiError::conflict("already_pending", "This service is already pending for the character"));
    }
    if flag & (AT_LOGIN_CHANGE_FACTION | AT_LOGIN_CHANGE_RACE) != 0 && c.at_login & (AT_LOGIN_CHANGE_FACTION | AT_LOGIN_CHANGE_RACE) != 0 {
        return Err(ApiError::conflict("already_pending", "A faction or race change is already pending"));
    }
    let r = sqlx::query(
        &st.db
            .sql("UPDATE {chars}.characters SET at_login = at_login | ? WHERE guid = ? AND account = ? AND online = 0"),
    )
    .bind(flag)
    .bind(guid)
    .bind(s.account_id)
    .execute(&st.db.pool)
    .await?;
    if r.rows_affected() != 1 {
        return Err(ApiError::conflict("character_online", "Log the character out first"));
    }
    audit(&st, Some(s.account_id), "character_service", ip, Some(&format!("{name} guid={guid}"))).await;
    Ok((
        StatusCode::ACCEPTED,
        Json(json!({"guid": guid, "service": name, "pendingServices": pending_services(c.at_login | flag)})),
    )
        .into_response())
}

/// POST /v1/account/characters/{guid}/unstuck — moves an offline character to its hearthstone bind point, exactly like
/// the core's `.unstuck` for an offline player (cs_misc HandleUnstuckCommand): CHAR_SEL_CHARACTER_HOMEBIND, then
/// CHAR_UPD_CHARACTER_POSITION with orientation 0. The account must be out of the world (a logged-in session would
/// save its own position over ours). One use per character per `accounts.unstuck_cooldown_secs`.
pub async fn unstuck(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, Path(guid): Path<u32>) -> ApiResult<Response> {
    if !st.cfg.accounts.unstuck_enabled {
        return Err(ApiError::forbidden("Unstuck is disabled on this realm"));
    }
    limit(&st, &format!("svc:{}", s.account_id), st.cfg.limits.services_per_hour, 3600)?;
    let c = owned(&st, s.account_id, guid).await?;
    if c.online || account_in_world(&st, s.account_id).await? {
        return Err(ApiError::conflict("character_online", "Leave the game (log out to the login screen) first"));
    }
    let cd = st.cfg.accounts.unstuck_cooldown_secs;
    let t = now();
    let last = sqlx::query(&st.db.sql("SELECT used_at FROM {web}.character_unstuck WHERE guid = ?"))
        .bind(guid)
        .fetch_optional(&st.db.pool)
        .await?
        .map(|r| r.i("used_at"));
    if let Some(wait) = last.map(|u| u + cd - t).filter(|w| *w > 0) {
        let mut e = ApiError::new(
            StatusCode::TOO_MANY_REQUESTS,
            "cooldown",
            format!("Unstuck was used for this character recently; try again in {} min", (wait + 59) / 60),
        );
        e.retry_after = Some(wait as u64);
        return Err(e);
    }
    let hb = sqlx::query(&st.db.sql("SELECT mapId, zoneId, posX, posY, posZ FROM {chars}.character_homebind WHERE guid = ?"))
        .bind(guid)
        .fetch_optional(&st.db.pool)
        .await?
        .ok_or_else(|| ApiError::conflict("no_homebind", "This character has no hearthstone bind point yet; log in once first"))?;
    let (map, zone): (u16, u16) = (hb.try_get("mapId")?, hb.try_get("zoneId")?);
    let (x, y, z): (f32, f32, f32) = (hb.try_get("posX")?, hb.try_get("posY")?, hb.try_get("posZ")?);
    let u = sqlx::query(&st.db.sql(
        "UPDATE {chars}.characters SET position_x = ?, position_y = ?, position_z = ?, orientation = 0, map = ?, zone = ?, trans_x = 0, trans_y = 0, trans_z = 0, transguid = 0, taxi_path = '', cinematic = 1 WHERE guid = ? AND account = ? AND online = 0",
    ))
    .bind(x)
    .bind(y)
    .bind(z)
    .bind(map)
    .bind(zone)
    .bind(guid)
    .bind(s.account_id)
    .execute(&st.db.pool)
    .await?;
    if u.rows_affected() != 1 {
        return Err(ApiError::conflict("character_online", "Log the character out first"));
    }
    sqlx::query(&st.db.sql(
        "INSERT INTO {web}.character_unstuck (guid, account_id, used_at) VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE account_id = VALUES(account_id), used_at = VALUES(used_at)",
    ))
    .bind(guid)
    .bind(s.account_id)
    .bind(t)
    .execute(&st.db.pool)
    .await?;
    audit(
        &st,
        Some(s.account_id),
        "character_unstuck",
        ip,
        Some(&format!("{} guid={guid} map={map} zone={zone}", c.name)),
    )
    .await;
    let dbc = st.dbc();
    Ok(Json(json!({
        "guid": guid,
        "mapId": map,
        "zoneId": zone,
        "zone": dbc.zone(i64::from(zone)),
        "nextAvailableAt": iso(t + cd),
    }))
    .into_response())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct DeleteCharBody {
    confirm_name: Option<String>,
}

async fn update_realm_count(st: &AppState, account_id: u32) -> ApiResult<()> {
    let n = sqlx::query(&st.db.sql("SELECT COUNT(*) AS n FROM {chars}.characters WHERE account = ?"))
        .bind(account_id)
        .fetch_one(&st.db.pool)
        .await?
        .i("n");
    sqlx::query(&st.db.sql("UPDATE {auth}.realmcharacters SET numchars = ? WHERE acctid = ? AND realmid = ?"))
        .bind(n.clamp(0, 255) as u8)
        .bind(account_id)
        .bind(st.cfg.realm.id)
        .execute(&st.db.pool)
        .await?;
    Ok(())
}

async fn account_in_world(st: &AppState, account_id: u32) -> ApiResult<bool> {
    Ok(account_by_id(st, account_id).await?.is_some_and(|a| a.online))
}

/// POST /v1/account/characters/{guid}/delete {confirmName} — soft delete (CHAR_UPD_DELETE_INFO).
pub async fn delete_character(
    State(st): State<AppState>,
    ClientIp(ip): ClientIp,
    AnyAuth(s): AnyAuth,
    Path(guid): Path<u32>,
    JsonBody(b): JsonBody<DeleteCharBody>,
) -> ApiResult<Response> {
    if !st.cfg.accounts.character_delete_enabled {
        return Err(ApiError::forbidden("Character deletion from the launcher is disabled"));
    }
    limit(&st, &format!("svc:{}", s.account_id), st.cfg.limits.services_per_hour, 3600)?;
    let c = owned(&st, s.account_id, guid).await?;
    if !b.confirm_name.as_deref().unwrap_or("").trim().eq_ignore_ascii_case(&c.name) {
        return Err(ApiError::invalid("confirmName", "Character name does not match"));
    }
    if c.online || account_in_world(&st, s.account_id).await? {
        return Err(ApiError::conflict("character_online", "Leave the game (log out to the login screen) first"));
    }
    if c.level < i64::from(st.cfg.accounts.char_delete_min_level) {
        return Err(ApiError::conflict(
            "delete_in_game",
            "Characters below CharDelete.MinLevel are erased permanently; delete them in game",
        ));
    }
    let blocked = sqlx::query(&st.db.sql(
        "SELECT (SELECT COUNT(*) FROM {chars}.guild_member WHERE guid = ?) AS g, (SELECT COUNT(*) FROM {chars}.group_member WHERE memberGuid = ?) AS p, \
         (SELECT COUNT(*) FROM {chars}.arena_team_member WHERE guid = ?) AS a",
    ))
    .bind(guid)
    .bind(guid)
    .bind(guid)
    .fetch_one(&st.db.pool)
    .await?;
    if blocked.i("g") > 0 || blocked.i("p") > 0 || blocked.i("a") > 0 {
        return Err(ApiError::conflict(
            "character_busy",
            "Leave your guild, group and arena teams in game first (or delete the character in game)",
        ));
    }
    let r = sqlx::query(&st.db.sql(
        "UPDATE {chars}.characters SET deleteInfos_Name = name, deleteInfos_Account = account, deleteDate = UNIX_TIMESTAMP(), name = '', account = 0 WHERE guid = ? AND account = ? AND online = 0",
    ))
    .bind(guid)
    .bind(s.account_id)
    .execute(&st.db.pool)
    .await?;
    if r.rows_affected() != 1 {
        return Err(ApiError::conflict("character_online", "Log the character out first"));
    }
    update_realm_count(&st, s.account_id).await?;
    audit(&st, Some(s.account_id), "character_deleted", ip, Some(&format!("{} guid={guid}", c.name))).await;
    let keep = keep_secs(&st);
    Ok((StatusCode::ACCEPTED, Json(json!({"guid": guid, "restorableUntil": keep.map(|k| iso(now() + k))}))).into_response())
}

/// POST /v1/account/characters/{guid}/restore — mirrors the core's HandleCharacterDeletedRestoreHelper:
/// account must have < 10 characters, the name must be free.
pub async fn restore_character(State(st): State<AppState>, ClientIp(ip): ClientIp, AnyAuth(s): AnyAuth, Path(guid): Path<u32>) -> ApiResult<Response> {
    limit(&st, &format!("svc:{}", s.account_id), st.cfg.limits.services_per_hour, 3600)?;
    let r = sqlx::query(
        &st.db
            .sql("SELECT deleteInfos_Name AS name, deleteDate FROM {chars}.characters WHERE guid = ? AND deleteInfos_Account = ? AND account = 0 AND deleteDate IS NOT NULL"),
    )
    .bind(guid)
    .bind(s.account_id)
    .fetch_optional(&st.db.pool)
    .await?
    .ok_or_else(ApiError::not_found)?;
    if keep_secs(&st).is_some_and(|k| r.i("deleteDate") + k <= now()) {
        return Err(ApiError::conflict("restore_expired", "This character can no longer be restored"));
    }
    if account_in_world(&st, s.account_id).await? {
        return Err(ApiError::conflict("character_online", "Leave the game (log out to the login screen) first"));
    }
    let n = sqlx::query(&st.db.sql("SELECT COUNT(*) AS n FROM {chars}.characters WHERE account = ?"))
        .bind(s.account_id)
        .fetch_one(&st.db.pool)
        .await?
        .i("n");
    if n >= i64::from(st.cfg.accounts.max_characters) {
        return Err(ApiError::conflict("account_full", "The account already has the maximum number of characters"));
    }
    let name = r.s("name");
    let taken = sqlx::query(&st.db.sql("SELECT 1 FROM {chars}.characters WHERE name = ? LIMIT 1"))
        .bind(&name)
        .fetch_optional(&st.db.pool)
        .await?;
    if taken.is_some() || name.is_empty() {
        return Err(ApiError::conflict("name_taken", "The character's name is taken; ask a GM to restore it with a rename"));
    }
    let u = sqlx::query(&st.db.sql(
        "UPDATE {chars}.characters SET name = ?, account = ?, deleteDate = NULL, deleteInfos_Name = NULL, deleteInfos_Account = NULL WHERE deleteDate IS NOT NULL AND guid = ?",
    ))
    .bind(&name)
    .bind(s.account_id)
    .bind(guid)
    .execute(&st.db.pool)
    .await?;
    if u.rows_affected() != 1 {
        return Err(ApiError::not_found());
    }
    update_realm_count(&st, s.account_id).await?;
    audit(&st, Some(s.account_id), "character_restored", ip, Some(&format!("{name} guid={guid}"))).await;
    Ok(Json(json!({"guid": guid, "name": name})).into_response())
}

/// GET /v1/account/stats — totals plus distributions for the launcher's stats page.
pub async fn stats(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    let chars = character_rows(&st, s.account_id).await?;
    let ach = sqlx::query(
        &st.db
            .sql("SELECT COUNT(DISTINCT a.achievement) AS n FROM {chars}.character_achievement a JOIN {chars}.characters c ON c.guid = a.guid WHERE c.account = ?"),
    )
    .bind(s.account_id)
    .fetch_one(&st.db.pool)
    .await?
    .i("n");
    let max_level = i64::from(st.cfg.accounts.max_level);
    let num = |c: &Value, k: &str| c[k].as_i64().unwrap_or(0);
    let mut by_class: BTreeMap<String, i64> = BTreeMap::new();
    let mut by_race: BTreeMap<String, i64> = BTreeMap::new();
    let mut bands: BTreeMap<i64, i64> = BTreeMap::new();
    for c in &chars {
        *by_class.entry(c["class"].as_str().unwrap_or("").to_string()).or_default() += 1;
        *by_race.entry(c["race"].as_str().unwrap_or("").to_string()).or_default() += 1;
        *bands.entry((num(c, "level").max(1) - 1) / 10).or_default() += 1;
    }
    let dist = |m: BTreeMap<String, i64>| m.into_iter().map(|(k, v)| json!({"name": k, "count": v})).collect::<Vec<_>>();
    Ok(Json(json!({
        "characters": chars.len(),
        "maxLevel": max_level,
        "maxLevelCount": chars.iter().filter(|c| num(c, "level") >= max_level).count(),
        "playedSec": chars.iter().map(|c| num(c, "playedSec")).sum::<i64>(),
        "money": chars.iter().map(|c| num(c, "money")).sum::<i64>(),
        "honorKills": chars.iter().map(|c| num(c, "honorKills")).sum::<i64>(),
        "achievements": ach,
        "byClass": dist(by_class),
        "byRace": dist(by_race),
        "byLevelBand": bands.into_iter().map(|(b, n)| json!({"band": format!("{}-{}", b * 10 + 1, b * 10 + 10), "count": n})).collect::<Vec<_>>(),
        "table": chars,
    }))
    .into_response())
}

/// GET /v1/account/friends — in-game friend lists of the account's characters with presence
/// (character_social flags & 1). GM characters always show as offline.
pub async fn friends(State(st): State<AppState>, AnyAuth(s): AnyAuth) -> ApiResult<Response> {
    let rows = sqlx::query(&st.db.sql(
        "SELECT o.name AS owner, f.name, f.level, f.class, f.race, f.online, cs.note, \
         EXISTS (SELECT 1 FROM {auth}.account_access aa WHERE aa.id = f.account AND aa.gmlevel > 0) AS gm \
         FROM {chars}.characters o JOIN {chars}.character_social cs ON cs.guid = o.guid AND (cs.flags & 1) = 1 \
         JOIN {chars}.characters f ON f.guid = cs.friend AND f.account <> 0 WHERE o.account = ? ORDER BY o.name, f.online DESC, f.name LIMIT 500",
    ))
    .bind(s.account_id)
    .fetch_all(&st.db.pool)
    .await?;
    let dbc = st.dbc();
    let mut by_owner: BTreeMap<String, Vec<Value>> = BTreeMap::new();
    for r in &rows {
        let online = r.i("online") != 0 && r.i("gm") == 0;
        by_owner.entry(r.s("owner")).or_default().push(json!({"name": r.s("name"), "level": r.i("level"), "class": dbc.class(r.i("class")), "race": dbc.race(r.i("race")), "online": online, "note": r.os("note").filter(|n| !n.is_empty())}));
    }
    Ok(Json(by_owner.into_iter().map(|(k, v)| json!({"character": k, "friends": v})).collect::<Vec<_>>()).into_response())
}
