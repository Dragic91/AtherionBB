//! Shop fixtures for the *_test schemas only (dev endpoints, integration tests, the website's shop e2e suite).
//! Items are real Bronzebeard `item_template` rows (names/quality/display id copied from bb_world on 2026-11-12, chosen
//! from the 1,060 VanityCollection rows whose description says "Webstore", spec §1.3); prices are TEST values
//! (`evidence = 'test-fixture'`), because live per-item DP prices are UNKNOWN (§1.7). The real catalog comes from the
//! core generator (P20.4). Packs and promotions are the evidence rows of server/conf/shop-packs.tsv / shop-promos.tsv.

use crate::error::{ApiError, ApiResult};
use crate::AppState;

/// (item, name, class, subclass, quality, displayid)
const ITEMS: &[(u32, &str, u8, u8, u8, u32)] = &[
    (99484, "Reins of the Valorous Charger", 15, 5, 6, 62037),
    (199667, "Bound Blizzard", 15, 5, 6, 137083),
    (393449, "Ash'adar, Harbinger of Dusk", 15, 5, 6, 106053),
    (400047, "Reins of the Risen Nightmarish Steed", 15, 5, 6, 71379),
    (499391, "Reins of the Heavenly Onyx Cloud Serpent", 15, 5, 6, 68015),
    (546725, "Pearlescent Butterfly's Saddle", 15, 5, 6, 136542),
    (1777367, "Armored Irontusk", 15, 5, 6, 138616),
    (8200044, "Farseer's Raging Tempest (Arcane)", 15, 5, 6, 167230),
    (196728, "Keys to the Explorer's Jungle Hopper", 15, 5, 6, 138525),
    (10732, "Wonderous Wavewhisker", 15, 5, 6, 81529),
    (23713, "Hippogryph Hatchling", 15, 2, 6, 14122),
    (97331, "Lil' Chromaggus Whistle", 15, 2, 6, 56317),
    (499577, "Zao, Calfling of Niuzao", 15, 2, 6, 67846),
    (176142, "Rikki's Pith Helmet", 15, 2, 6, 139479),
    (90207, "Frenzied Wind Shear", 15, 4, 6, 10573),
    (901840, "Glacial Blink", 15, 4, 6, 17455),
    (1903515, "Fel-Infused Gateway", 15, 4, 6, 61310),
    (218761, "Incarnation: Snow Primal Dog", 15, 4, 6, 141864),
    (106562, "Astral Authority", 2, 7, 6, 71513),
    (103805, "Grand Mage's Crystalline Spire", 2, 10, 6, 106430),
    (100922, "Manaforged Runeblade (Fire)", 2, 7, 6, 71395),
    (210732, "Lamplighter's Torch", 2, 4, 6, 72445),
    (405754, "Fabulous Feline Tufts", 4, 1, 6, 67075),
    (8210067, "Emperor's Violet Cloak", 4, 1, 6, 167403),
    (168915, "Tabard of Brew", 4, 0, 6, 130032),
    (499718, "Plate of the Lost Catacomb", 15, 0, 6, 61898),
    (1004007, "Engineer's Goggles", 4, 0, 6, 15166),
    (98457, "Book of Ascension", 15, 2, 6, 59960),
    (106949, "Flaming Rune of Retreat", 0, 8, 6, 61908),
    (1777070, "Mobile Stable Master", 15, 2, 6, 138272),
    (8210198, "Altar of the Silver Hand", 15, 4, 6, 167955),
    (397318, "Original 9 Classes - Bronzebeard Travel Guide", 15, 4, 6, 137574),
    (98485, "Guild Rename Scroll", 0, 8, 6, 61921),
    (200001, "Race Change Potion", 0, 8, 6, 49600),
    (910200, "Faction Change Potion", 0, 8, 6, 49603),
    (910201, "Customization Potion", 0, 8, 6, 47770),
    (778025, "25 Bazaar Tokens", 15, 0, 6, 61898),
    (778024, "50 Bazaar Tokens", 15, 0, 6, 61898),
    (777800, "100 Bazaar Tokens", 15, 0, 6, 61898),
    (777801, "321 Bazaar Tokens", 15, 0, 6, 61898),
];

/// (id, parent, slug, name, icon, sort)
#[allow(clippy::type_complexity)]
const CATEGORIES: &[(u32, Option<u32>, &str, &str, &str, i32)] = &[
    (1, None, "mounts", "Mounts", "mounts", 10),
    (2, None, "pets", "Pets", "pets", 20),
    (3, None, "toys", "Toys", "toys", 30),
    (4, None, "appearances", "Appearances", "clothes", 40),
    (5, Some(4), "weapons", "Weapon appearances", "weapon", 41),
    (6, Some(4), "armor", "Armor & sets", "armor", 42),
    (7, None, "convenience", "Convenience", "misc", 50),
    (8, None, "services", "Character services", "services", 60),
    (9, None, "guild", "Guild services", "scroll", 70),
    (10, None, "bundles", "Bundles", "featured", 80),
    (11, None, "bazaar-tokens", "Bazaar Tokens", "ticket", 90),
];

/// (sku, kind, category, item, count, service, power, origin, dp, vp, flags, sort, name override)
#[allow(clippy::type_complexity)]
const OFFERS: &[(
    &str,
    &str,
    u32,
    Option<u32>,
    i32,
    Option<&str>,
    &str,
    &str,
    Option<i32>,
    Option<i32>,
    &str,
    i32,
    Option<&str>,
)] = &[
    (
        "v-99484",
        "vanity",
        1,
        Some(99484),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(1200),
        None,
        "gift_ok,refund_ok,account_unlock,featured",
        1,
        None,
    ),
    (
        "v-199667",
        "vanity",
        1,
        Some(199667),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(1500),
        None,
        "gift_ok,refund_ok,account_unlock,featured",
        2,
        None,
    ),
    (
        "v-393449",
        "vanity",
        1,
        Some(393449),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(1800),
        None,
        "gift_ok,refund_ok,account_unlock,new",
        3,
        None,
    ),
    (
        "v-400047",
        "vanity",
        1,
        Some(400047),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(2000),
        None,
        "gift_ok,refund_ok,account_unlock",
        4,
        None,
    ),
    (
        "v-499391",
        "vanity",
        1,
        Some(499391),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(2500),
        None,
        "gift_ok,refund_ok,account_unlock,featured,limited",
        5,
        None,
    ),
    (
        "v-546725",
        "vanity",
        1,
        Some(546725),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(1500),
        None,
        "gift_ok,refund_ok,account_unlock",
        6,
        None,
    ),
    (
        "v-1777367",
        "vanity",
        1,
        Some(1777367),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(1500),
        None,
        "gift_ok,refund_ok,account_unlock",
        7,
        None,
    ),
    (
        "v-8200044",
        "vanity",
        1,
        Some(8200044),
        1,
        None,
        "cosmetic",
        "ascension-custom",
        Some(2000),
        None,
        "gift_ok,refund_ok,account_unlock,new",
        8,
        None,
    ),
    (
        "v-196728",
        "vanity",
        1,
        Some(196728),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(1000),
        None,
        "gift_ok,refund_ok,account_unlock",
        9,
        None,
    ),
    (
        "v-10732",
        "vanity",
        1,
        Some(10732),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(1200),
        None,
        "gift_ok,refund_ok,account_unlock",
        10,
        None,
    ),
    (
        "v-23713",
        "vanity",
        2,
        Some(23713),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(500),
        None,
        "gift_ok,refund_ok,account_unlock",
        1,
        None,
    ),
    (
        "v-97331",
        "vanity",
        2,
        Some(97331),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(600),
        None,
        "gift_ok,refund_ok,account_unlock,new",
        2,
        None,
    ),
    (
        "v-499577",
        "vanity",
        2,
        Some(499577),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(700),
        None,
        "gift_ok,refund_ok,account_unlock",
        3,
        None,
    ),
    (
        "v-176142",
        "vanity",
        2,
        Some(176142),
        1,
        None,
        "cosmetic",
        "bronzebeard",
        Some(500),
        None,
        "gift_ok,refund_ok,account_unlock",
        4,
        None,
    ),
    (
        "v-90207",
        "vanity",
        3,
        Some(90207),
        1,
        None,
        "cosmetic",
        "ascension-custom",
        Some(400),
        None,
        "gift_ok,refund_ok,account_unlock",
        1,
        None,
    ),
    (
        "v-901840",
        "vanity",
        3,
        Some(901840),
        1,
        None,
        "cosmetic",
        "ascension-custom",
        Some(400),
        Some(120),
        "gift_ok,refund_ok,account_unlock",
        2,
        None,
    ),
    (
        "v-1903515",
        "vanity",
        3,
        Some(1903515),
        1,
        None,
        "cosmetic",
        "ascension-custom",
        Some(600),
        None,
        "gift_ok,refund_ok,account_unlock",
        3,
        None,
    ),
    (
        "v-218761",
        "vanity",
        3,
        Some(218761),
        1,
        None,
        "cosmetic",
        "ascension-custom",
        Some(800),
        None,
        "gift_ok,refund_ok,account_unlock",
        4,
        None,
    ),
    (
        "v-106562",
        "vanity",
        5,
        Some(106562),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(900),
        None,
        "gift_ok,refund_ok,account_unlock",
        1,
        None,
    ),
    (
        "v-103805",
        "vanity",
        5,
        Some(103805),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(900),
        None,
        "gift_ok,refund_ok,account_unlock",
        2,
        None,
    ),
    (
        "v-100922",
        "vanity",
        5,
        Some(100922),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(700),
        None,
        "gift_ok,refund_ok,account_unlock",
        3,
        None,
    ),
    (
        "v-210732",
        "vanity",
        5,
        Some(210732),
        1,
        None,
        "cosmetic",
        "bronzebeard",
        Some(500),
        None,
        "gift_ok,refund_ok,account_unlock",
        4,
        None,
    ),
    (
        "v-405754",
        "vanity",
        6,
        Some(405754),
        1,
        None,
        "cosmetic",
        "ascension-custom",
        Some(400),
        None,
        "gift_ok,refund_ok,account_unlock",
        1,
        None,
    ),
    (
        "v-8210067",
        "vanity",
        6,
        Some(8210067),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(500),
        None,
        "gift_ok,refund_ok,account_unlock",
        2,
        None,
    ),
    (
        "v-168915",
        "vanity",
        6,
        Some(168915),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(300),
        None,
        "gift_ok,refund_ok,account_unlock",
        3,
        None,
    ),
    (
        "v-499718",
        "vanity",
        6,
        Some(499718),
        1,
        None,
        "cosmetic",
        "ascension-custom",
        Some(1500),
        None,
        "gift_ok,refund_ok,account_unlock,new",
        4,
        None,
    ),
    (
        "v-1004007",
        "vanity",
        6,
        Some(1004007),
        1,
        None,
        "cosmetic",
        "blizzard-model",
        Some(300),
        None,
        "gift_ok,refund_ok,account_unlock",
        5,
        None,
    ),
    (
        "i-98457",
        "item",
        7,
        Some(98457),
        1,
        None,
        "convenience",
        "ascension-custom",
        Some(1000),
        None,
        "gift_ok,refund_ok,deliver_to_bags",
        1,
        None,
    ),
    (
        "v-106949",
        "vanity",
        7,
        Some(106949),
        1,
        None,
        "convenience",
        "ascension-custom",
        Some(600),
        None,
        "gift_ok,refund_ok,account_unlock",
        2,
        None,
    ),
    (
        "v-1777070",
        "vanity",
        7,
        Some(1777070),
        1,
        None,
        "convenience",
        "ascension-custom",
        Some(1200),
        None,
        "gift_ok,refund_ok,account_unlock",
        3,
        None,
    ),
    (
        "v-8210198",
        "vanity",
        7,
        Some(8210198),
        1,
        None,
        "convenience",
        "ascension-custom",
        Some(800),
        None,
        "gift_ok,refund_ok,account_unlock",
        4,
        None,
    ),
    (
        "svc-rename",
        "service",
        8,
        None,
        1,
        Some("rename"),
        "service",
        "bronzebeard",
        Some(1000),
        None,
        "refund_ok",
        1,
        Some("Character Rename"),
    ),
    (
        "svc-customize",
        "service",
        8,
        Some(910201),
        1,
        Some("customize"),
        "service",
        "bronzebeard",
        Some(1000),
        None,
        "refund_ok",
        2,
        Some("Character Customization"),
    ),
    (
        "svc-race",
        "service",
        8,
        Some(200001),
        1,
        Some("race"),
        "service",
        "bronzebeard",
        Some(2000),
        None,
        "refund_ok",
        3,
        Some("Race Change"),
    ),
    (
        "svc-faction",
        "service",
        8,
        Some(910200),
        1,
        Some("faction"),
        "service",
        "bronzebeard",
        Some(2500),
        None,
        "refund_ok",
        4,
        Some("Faction Change"),
    ),
    (
        "i-98485",
        "item",
        9,
        Some(98485),
        1,
        None,
        "service",
        "ascension-custom",
        Some(1000),
        None,
        "refund_ok,deliver_to_bags",
        1,
        None,
    ),
    (
        "bt-25",
        "item",
        11,
        Some(778025),
        1,
        None,
        "currency",
        "ascension-custom",
        Some(250),
        None,
        "gift_ok,deliver_to_bags",
        1,
        None,
    ),
    (
        "bt-50",
        "item",
        11,
        Some(778024),
        1,
        None,
        "currency",
        "ascension-custom",
        Some(500),
        None,
        "gift_ok,deliver_to_bags",
        2,
        None,
    ),
    (
        "bt-100",
        "item",
        11,
        Some(777800),
        1,
        None,
        "currency",
        "ascension-custom",
        Some(1000),
        None,
        "gift_ok,deliver_to_bags",
        3,
        None,
    ),
    (
        "bt-321",
        "item",
        11,
        Some(777801),
        1,
        None,
        "currency",
        "ascension-custom",
        Some(3000),
        None,
        "gift_ok,deliver_to_bags",
        4,
        None,
    ),
    (
        "v-397318",
        "vanity",
        10,
        Some(397318),
        1,
        None,
        "cosmetic",
        "bronzebeard",
        None,
        None,
        "account_unlock,hidden",
        99,
        None,
    ),
    (
        "b-original-9",
        "bundle",
        10,
        Some(397318),
        1,
        None,
        "cosmetic",
        "bronzebeard",
        Some(2400),
        None,
        "gift_ok,refund_ok,featured",
        1,
        Some("Bronzebeard: Original 9 Class Realm Bundle"),
    ),
];

const BUNDLE_LINES: &[(&str, &str)] = &[
    ("b-original-9", "v-176142"),
    ("b-original-9", "v-196728"),
    ("b-original-9", "v-210732"),
    ("b-original-9", "v-397318"),
];

pub const SHOP_TABLES: &[&str] = &[
    "{auth}.shop_wallet",
    "{auth}.shop_ledger",
    "{auth}.shop_order",
    "{auth}.shop_order_line",
    "{auth}.shop_payment",
    "{auth}.shop_payment_event",
    "{auth}.shop_wishlist",
    "{auth}.shop_notice",
    "{auth}.shop_audit",
    "{world}.shop_category",
    "{world}.shop_offer",
    "{world}.shop_bundle_line",
    "{world}.shop_price_rule",
    "{world}.shop_pack",
    "{world}.shop_promo",
    "{chars}.account_vanity_collection",
    "{web}.shop_mock_session",
    "{web}.shop_checkout_key",
    "{web}.shop_pref",
    "{web}.shop_vote",
    "{web}.shop_vote_site",
];

fn tsv_rows(text: &str) -> impl Iterator<Item = Vec<&str>> {
    text.lines().filter(|l| !l.starts_with('#') && !l.trim().is_empty()).map(|l| l.split('\t').collect())
}

pub const PACKS_TSV: &str = include_str!("../../../../../conf/shop-packs.tsv");
pub const PROMOS_TSV: &str = include_str!("../../../../../conf/shop-promos.tsv");

/// Wipe and seed the shop tables of a *_test schema. Skipped (Ok) when the shop tables are absent.
pub async fn seed(st: &AppState) -> ApiResult<()> {
    if !st.cfg.all_test_schemas() {
        return Err(ApiError::forbidden("fixtures only on *_test schemas"));
    }
    let p = &st.db.pool;
    let present = sqlx::query("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = ? AND table_name = 'shop_offer'")
        .bind(&st.cfg.db.world)
        .fetch_one(p)
        .await
        .map(|r| sqlx::Row::get::<i64, _>(&r, 0))
        .unwrap_or(0);
    if present == 0 {
        tracing::info!("shop fixtures skipped: no shop tables in the test schema (85-api.sh test-db)");
        return Ok(());
    }
    for t in SHOP_TABLES {
        sqlx::query(&st.db.sql(&format!("DELETE FROM {t}"))).execute(p).await?;
    }
    for (entry, name, class, sub, q, display) in ITEMS {
        sqlx::query(&st.db.sql(
            "INSERT INTO {world}.item_template (entry, class, subclass, name, displayid, Quality, ItemLevel, RequiredLevel, AllowableClass) VALUES (?, ?, ?, ?, ?, ?, 1, 0, -1) \
             ON DUPLICATE KEY UPDATE name = VALUES(name), class = VALUES(class), subclass = VALUES(subclass), displayid = VALUES(displayid), Quality = VALUES(Quality)",
        ))
        .bind(entry)
        .bind(class)
        .bind(sub)
        .bind(name)
        .bind(display)
        .bind(q)
        .execute(p)
        .await?;
    }
    for (id, parent, slug, name, icon, sort) in CATEGORIES {
        sqlx::query(
            &st.db
                .sql("INSERT INTO {world}.shop_category (id, parent_id, slug, name, icon_path, sort, visible) VALUES (?, ?, ?, ?, ?, ?, 1)"),
        )
        .bind(id)
        .bind(parent)
        .bind(slug)
        .bind(name)
        .bind(format!("category-icon-{icon}"))
        .bind(sort)
        .execute(p)
        .await?;
    }
    for (sku, kind, cat, item, count, service, power, origin, dp, vp, flags, sort, name) in OFFERS {
        let limited = *sku == "v-499391";
        sqlx::query(&st.db.sql(
            "INSERT INTO {world}.shop_offer (sku, kind, category_id, name, item_id, item_count, service, power_class, origin, price_dp, price_vp, flags, available_to, evidence, sort) \
             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, IF(?, UTC_TIMESTAMP() + INTERVAL 10 DAY, NULL), 'test-fixture', ?)",
        ))
        .bind(sku)
        .bind(kind)
        .bind(cat)
        .bind(name)
        .bind(item)
        .bind(count)
        .bind(service)
        .bind(power)
        .bind(origin)
        .bind(dp)
        .bind(vp)
        .bind(flags)
        .bind(limited)
        .bind(sort)
        .execute(p)
        .await?;
    }
    for (b, l) in BUNDLE_LINES {
        sqlx::query(&st.db.sql("INSERT INTO {world}.shop_bundle_line (bundle_sku, line_sku) VALUES (?, ?)"))
            .bind(b)
            .bind(l)
            .execute(p)
            .await?;
    }
    // one category sale and one offer sale, both ending in 5 days (fixture)
    sqlx::query(&st.db.sql(
        "INSERT INTO {world}.shop_price_rule (scope, ref, pct, price_dp, starts_at, ends_at, label) VALUES \
         ('category', 'appearances', 30, NULL, UTC_TIMESTAMP() - INTERVAL 1 DAY, UTC_TIMESTAMP() + INTERVAL 5 DAY, 'Appearance sale'), \
         ('offer', 'v-199667', NULL, 1100, UTC_TIMESTAMP() - INTERVAL 1 HOUR, UTC_TIMESTAMP() + INTERVAL 3 DAY, 'Weekend deal')",
    ))
    .execute(p)
    .await?;
    for r in tsv_rows(PACKS_TSV) {
        sqlx::query(
            &st.db
                .sql("INSERT INTO {world}.shop_pack (sku, dp, bonus_dp, price_minor, currency, enabled, evidence) VALUES (?, ?, ?, ?, ?, ?, ?)"),
        )
        .bind(r[0])
        .bind(r[1].parse::<i64>().unwrap_or(0))
        .bind(r[2].parse::<i64>().unwrap_or(0))
        .bind(r[3].parse::<i64>().unwrap_or(0))
        .bind(r[4])
        .bind(r[5] == "1")
        .bind(r[6])
        .execute(p)
        .await?;
    }
    for r in tsv_rows(PROMOS_TSV) {
        let thr = r[4].parse::<i64>().ok().filter(|v| *v > 0);
        sqlx::query(
            &st.db
                .sql("INSERT INTO {world}.shop_promo (id, kind, value, gift_sku, threshold_minor, enabled, label, evidence) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"),
        )
        .bind(r[0].parse::<i64>().unwrap_or(0))
        .bind(r[1])
        .bind(r[2].parse::<i64>().unwrap_or(0))
        .bind(Some(r[3]).filter(|g| !g.is_empty()))
        .bind(thr)
        .bind(r[5] == "1")
        .bind(r[6])
        .bind(r[7])
        .execute(p)
        .await?;
    }
    // BBPLAYER (account 2): 5000 DP from a GM grant, owns Rikki's Pith Helmet (a line of the Original 9 bundle)
    sqlx::query(
        &st.db
            .sql("INSERT INTO {auth}.shop_wallet (account_id, dp, vp, promo_dp, locked, version) VALUES (2, 5000, 200, 0, 0, 1)"),
    )
    .execute(p)
    .await?;
    sqlx::query(&st.db.sql(
        "INSERT INTO {auth}.shop_ledger (account_id, currency, delta, balance_after, reason, actor, note) VALUES (2, 'DP', 5000, 5000, 'gm_grant', 'fixture', 'test fixture'), (2, 'VP', 200, 200, 'gm_grant', 'fixture', 'test fixture')",
    ))
    .execute(p)
    .await?;
    sqlx::query(&st.db.sql("INSERT INTO {chars}.account_vanity_collection (account_id, item_id) VALUES (2, 176142)"))
        .execute(p)
        .await?;
    super::catalog::invalidate(st).await;
    Ok(())
}
