//! Dev-only endpoints, mounted only when `dev.endpoints = true` (config validation: loopback bind + email.mode
//! "outbox"). They mirror the website mock's control endpoints so the website's Playwright account suite can run
//! against the real API:
//!   GET  /__dev/outbox?to=   (alias /__mock/outbox)   the dev mail outbox
//!   POST /__mock/reset       clear limiters + outbox; with dev.allow_fixture_reset (all schemas *_test) also wipe
//!                            the test schemas and seed the website's synthetic fixtures (BBPLAYER, OLDRULES, …)
//!   POST /__mock/launcher-device {account, deviceName}   add a launcher session row for an account
//!   POST /__mock/realm       not supported by the real API (realm state comes from the real tables) → 501

use super::no_content;
use crate::auth::create_session;
use crate::db::RowExt;
use crate::error::{ApiError, ApiResult};
use crate::extract::JsonBody;
use crate::security::now;
use crate::AppState;
use axum::extract::{Query, State};
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use axum::{Json, Router};
use serde::Deserialize;

pub fn router() -> Router<AppState> {
    Router::new()
        .route("/__dev/outbox", get(outbox))
        .route("/__mock/outbox", get(outbox))
        .route("/__mock/reset", post(reset))
        .route("/__mock/launcher-device", post(launcher_device))
        .route(
            "/__mock/realm",
            post(|| async {
                ApiError::new(
                    StatusCode::NOT_IMPLEMENTED,
                    "unavailable",
                    "bb-api reads the real realm state; stop/start the worldserver instead",
                )
            }),
        )
}

#[derive(Deserialize, Default)]
#[serde(default)]
pub struct OutboxQuery {
    to: Option<String>,
}

async fn outbox(State(st): State<AppState>, Query(q): Query<OutboxQuery>) -> Response {
    Json(st.mailer.outbox(q.to.as_deref().filter(|t| !t.is_empty()))).into_response()
}

async fn reset(State(st): State<AppState>) -> ApiResult<Response> {
    st.limiter.clear();
    st.acct_failures.clear();
    st.ip_failures.clear();
    st.mailer.clear_outbox();
    *st.status_cache.lock().await = None;
    if st.cfg.dev.allow_fixture_reset && st.cfg.all_test_schemas() {
        seed_fixtures(&st).await?;
    }
    Ok(no_content())
}

#[derive(Deserialize, Default)]
#[serde(default, rename_all = "camelCase")]
pub struct DeviceBody {
    account: Option<String>,
    device_name: Option<String>,
}

async fn launcher_device(State(st): State<AppState>, JsonBody(b): JsonBody<DeviceBody>) -> ApiResult<Response> {
    let name = bb_srp6::upper_only_latin(b.account.as_deref().unwrap_or(""));
    let acc = super::account_by_name(&st, &name).await?.ok_or_else(ApiError::not_found)?;
    let dev = b.device_name.unwrap_or_else(|| "Gaming PC".into());
    create_session(&st, acc.id, "launcher", Some(&uuid::Uuid::new_v4().to_string()), &dev, "192.168.1.10".parse().unwrap()).await?;
    Ok(no_content())
}

/// Password of every fixture account (synthetic, test schemas only).
pub const FIXTURE_PASSWORD: &str = "Forge-Lit-42";

/// Wipe the *_test schemas and seed the website mock's fixtures (website/dev/mock-api/fixtures.mjs), with real
/// SRP6 verifiers for FIXTURE_PASSWORD.
#[allow(clippy::type_complexity)]
pub async fn seed_fixtures(st: &AppState) -> ApiResult<()> {
    if !st.cfg.all_test_schemas() {
        return Err(ApiError::forbidden("fixtures only on *_test schemas"));
    }
    let p = &st.db.pool;
    for t in [
        "{web}.registration",
        "{web}.account_profile",
        "{web}.hidden_character",
        "{web}.session",
        "{web}.feed_token",
        "{web}.email_token",
        "{web}.captcha_used",
        "{web}.audit_log",
        "{web}.status_sample",
        "{web}.launch_ticket",
        "{web}.character_unstuck",
        "{web}.bug_report",
        "{web}.account_totp",
        "{web}.account_recovery_code",
        "{auth}.account_launch_ticket",
        "{auth}.account",
        "{auth}.account_access",
        "{auth}.account_banned",
        "{auth}.realmcharacters",
        "{chars}.characters",
        "{chars}.guild",
        "{chars}.guild_member",
        "{chars}.guild_rank",
        "{chars}.character_inventory",
        "{chars}.item_instance",
        "{chars}.character_skills",
        "{chars}.character_achievement",
        "{chars}.character_social",
        "{chars}.group_member",
        "{chars}.arena_team_member",
    ] {
        sqlx::query(&st.db.sql(&format!("DELETE FROM {t}"))).execute(p).await?;
    }
    let t = now();
    let day = 86_400;
    // (id, name, email, gm, rules, visibility, ban_until)
    let accounts: [(u32, &str, &str, u8, &str, &str, Option<i64>); 5] = [
        (1, "BBADMIN", "admin@example.test", 3, "1", "public", None),
        (2, "BBPLAYER", "player@example.test", 0, "1", "public", None),
        (3, "OLDRULES", "oldrules@example.test", 0, "0", "public", None),
        (4, "SUSPENDED", "suspended@example.test", 0, "1", "public", Some(1_798_675_200)), // 2026-12-31T00:00:00Z
        (5, "SHYPLAYER", "shy@example.test", 0, "1", "hidden", None),
    ];
    for (id, name, email, gm, rules, vis, ban) in accounts {
        let reg = bb_srp6::create_account_data(name, FIXTURE_PASSWORD).map_err(|_| ApiError::unavailable("fixture"))?;
        sqlx::query(&st.db.sql("INSERT INTO {auth}.account (id, username, salt, verifier, expansion, reg_mail, email, joindate, last_login) VALUES (?, ?, ?, ?, 2, ?, ?, FROM_UNIXTIME(?), FROM_UNIXTIME(?))"))
            .bind(id)
            .bind(name)
            .bind(&reg.salt[..])
            .bind(&reg.verifier[..])
            .bind(bb_srp6::upper_only_latin(email))
            .bind(bb_srp6::upper_only_latin(email))
            .bind(t - 40 * day)
            .bind(t - day)
            .execute(p)
            .await?;
        sqlx::query(&st.db.sql("INSERT INTO {auth}.realmcharacters (realmid, acctid, numchars) VALUES (1, ?, 0)"))
            .bind(id)
            .execute(p)
            .await?;
        sqlx::query(&st.db.sql(
            "INSERT INTO {web}.account_profile (account_id, email, email_lc, email_verified, rules_accepted_version, armory_visibility, created_at, updated_at) VALUES (?, ?, ?, 1, ?, ?, ?, ?)",
        ))
        .bind(id)
        .bind(email)
        .bind(email)
        .bind(rules)
        .bind(vis)
        .bind(t)
        .bind(t)
        .execute(p)
        .await?;
        if gm > 0 {
            sqlx::query(&st.db.sql("INSERT INTO {auth}.account_access (id, gmlevel, RealmID) VALUES (?, ?, -1)"))
                .bind(id)
                .bind(gm)
                .execute(p)
                .await?;
        }
        if let Some(until) = ban {
            sqlx::query(
                &st.db
                    .sql("INSERT INTO {auth}.account_banned (id, bandate, unbandate, bannedby, banreason, active) VALUES (?, ?, ?, 'fixture', 'fixture', 1)"),
            )
            .bind(id)
            .bind(t - day)
            .bind(until)
            .execute(p)
            .await?;
        }
    }
    let realm = sqlx::query(&st.db.sql("SELECT COUNT(*) AS n FROM {auth}.realmlist WHERE id = 1"))
        .fetch_one(p)
        .await?
        .i("n");
    if realm == 0 {
        sqlx::query(
            &st.db
                .sql("INSERT INTO {auth}.realmlist (id, name, address, port, flag, gamebuild) VALUES (1, 'Bronzebeard - Warcraft Reborn', '127.0.0.1', 8085, 0, 12340)"),
        )
        .execute(p)
        .await?;
    }
    // guilds: 1 Ironhold Vanguard (leader Thorgrim), 2 Emberforge Tinkers
    for (gid, name, leader) in [(1u32, "Ironhold Vanguard", 101u32), (2, "Emberforge Tinkers", 201)] {
        sqlx::query(
            &st.db
                .sql("INSERT INTO {chars}.guild (guildid, name, leaderguid, info, motd, createdate, BankMoney) VALUES (?, ?, ?, '', '', ?, 0)"),
        )
        .bind(gid)
        .bind(name)
        .bind(leader)
        .bind(1_794_355_200i64) // 2026-11-11T00:00:00Z
        .execute(p)
        .await?;
        for (rid, rname) in [(0u8, "Guild Master"), (1, "Officer"), (2, "Veteran"), (3, "Member"), (4, "Initiate")] {
            sqlx::query(
                &st.db
                    .sql("INSERT INTO {chars}.guild_rank (guildid, rid, rname, rights, BankMoneyPerDay) VALUES (?, ?, ?, 0, 0)"),
            )
            .bind(gid)
            .bind(rid)
            .bind(rname)
            .execute(p)
            .await?;
        }
    }
    // (guid, account, name, race, class, gender, level, guild, rank, online, logout age days)
    let chars: [(u32, u32, &str, u8, u8, u8, u8, u32, u8, u8, i64); 6] = [
        (101, 2, "Thorgrim", 3, 1, 0, 60, 1, 0, 1, 0),
        (102, 2, "Elyndra", 4, 5, 1, 42, 1, 1, 0, 3),
        (103, 2, "Secretalt", 7, 8, 1, 12, 1, 3, 0, 30),
        (201, 3, "Kaltrok", 2, 7, 0, 25, 2, 3, 0, 30),
        (301, 5, "Shadowmoss", 5, 4, 0, 33, 1, 3, 0, 0),
        (401, 1, "Gamemaster", 1, 2, 0, 80, 1, 3, 1, 0),
    ];
    for (guid, acc, name, race, class, gender, level, gid, rank, online, age) in chars {
        sqlx::query(&st.db.sql(
            "INSERT INTO {chars}.characters (guid, account, name, race, class, gender, level, zone, map, online, totaltime, money, totalKills, logout_time, taximask, innTriggerId) \
             VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0, ?, ?, ?, ?, ?, '', 0)",
        ))
        .bind(guid)
        .bind(acc)
        .bind(name)
        .bind(race)
        .bind(class)
        .bind(gender)
        .bind(level)
        .bind(online)
        .bind(u32::from(level) * 3600)
        .bind(u32::from(level) * 10_000)
        .bind(if guid == 101 { 412u32 } else { 0 })
        .bind(t - age * day)
        .execute(p)
        .await?;
        if guid == 101 {
            // Thorgrim's look, for the armory's 3D-viewer data (skin, face, hairStyle, hairColor, facialStyle)
            sqlx::query(
                &st.db
                    .sql("UPDATE {chars}.characters SET skin = 3, face = 5, hairStyle = 7, hairColor = 2, facialStyle = 4 WHERE guid = 101"),
            )
            .execute(p)
            .await?;
        }
        sqlx::query(
            &st.db
                .sql("INSERT INTO {chars}.guild_member (guildid, guid, `rank`, pnote, offnote) VALUES (?, ?, ?, '', '')"),
        )
        .bind(gid)
        .bind(guid)
        .bind(rank)
        .execute(p)
        .await?;
    }
    sqlx::query(&st.db.sql("INSERT INTO {web}.hidden_character (guid, account_id) VALUES (103, 2)"))
        .execute(p)
        .await?;
    // Thorgrim's equipment and professions (item names live in the test schema's item_template)
    // (item guid, entry, slot, name, quality, item level, display id, enchantments). Display ids are fixture values;
    // the helm carries a permanent enchant (first enchantments field = 3819), the weapon none.
    let gear: [(u32, u32, u8, &str, u8, u16, u32, &str); 2] = [
        (
            1001,
            900001,
            0,
            "Helm of the Deep Forge",
            4,
            66,
            41250,
            "3819 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 ",
        ),
        (1002, 900003, 15, "Anvilbreaker", 5, 75, 41262, ""),
    ];
    for (item_guid, entry, slot, name, q, ilvl, display, ench) in gear {
        sqlx::query(&st.db.sql(
            "INSERT INTO {world}.item_template (entry, name, Quality, ItemLevel, displayid) VALUES (?, ?, ?, ?, ?) \
             ON DUPLICATE KEY UPDATE name = VALUES(name), Quality = VALUES(Quality), ItemLevel = VALUES(ItemLevel), displayid = VALUES(displayid)",
        ))
        .bind(entry)
        .bind(name)
        .bind(q)
        .bind(ilvl)
        .bind(display)
        .execute(p)
        .await?;
        sqlx::query(
            &st.db
                .sql("INSERT INTO {chars}.item_instance (guid, itemEntry, owner_guid, enchantments) VALUES (?, ?, 101, ?)"),
        )
        .bind(item_guid)
        .bind(entry)
        .bind(ench)
        .execute(p)
        .await?;
        sqlx::query(&st.db.sql("INSERT INTO {chars}.character_inventory (guid, bag, slot, item) VALUES (101, 0, ?, ?)"))
            .bind(slot)
            .bind(item_guid)
            .execute(p)
            .await?;
    }
    for (skill, value, max) in [(186u16, 300u16, 300u16), (164, 285, 300)] {
        sqlx::query(&st.db.sql("INSERT INTO {chars}.character_skills (guid, skill, value, max) VALUES (101, ?, ?, ?)"))
            .bind(skill)
            .bind(value)
            .bind(max)
            .execute(p)
            .await?;
    }
    // BBPLAYER's launcher device "Gaming PC"
    create_session(st, 2, "launcher", Some("dev-launcher-1"), "Gaming PC", "192.168.1.10".parse().unwrap()).await?;
    // P20 shop catalog, packs, promos, BBPLAYER's wallet (skipped when the test schema has no shop tables)
    crate::shop::fixtures::seed(st).await?;
    Ok(())
}
