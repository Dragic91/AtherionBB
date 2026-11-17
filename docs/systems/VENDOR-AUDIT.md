# Vendor audit (2026-11-17)

Owner report: "many many shops are missing items or empty shops". Goal: every vendor a Bronzebeard player can reach sells a
complete, fitting stock. Core branch `bb/vendor-stock` (worktree `E:\Bronzebeard\wt\core-vendors`, base `bronzebeard/main`
41140f2d0), commit 1cad54528: `data/sql/updates/pending_db_world/rev_20261201_10_bb_vendor_stock.sql`, scenario
`apps/coa-gameplay-test/scenarios/bb-vendor-audit-merchants-stocked.json`. Earlier fixes: `VENDORS-empty.md` (Darith,
Verringtan, Spoops).

## Method (live `bb_world`, SELECT only; server DBCs read from `~/bb-runtime/run/data/dbc`)

- **Reachable** = a spawn with phase 1 on a map whose Map.dbc expansion is 0 (0, 1, 90, 230, 369, 429, the Classic
  transports 582-593 and 647), not only in game events 17, 31 or 130 (they never start on their own). Accounts are
  expansion 0 (A10), so `Player::TeleportTo` refuses map 530 (Outland, Silvermoon, the Exodar) and 571/609/631 and the TBC/WotLK
  instances: their 434 + 416 + ~40 vendor templates are left out.
- **Lists per vendor**: its own entry, the `ActionMenuID` of its gossip vendor options, and the lists scripts open
  (tier tokens 91000001-13, Edrim 9416001-16, Mark of Triumph 9414500-16, Tiraxis 900007-12, Guardian of Time
  9781000/1/12/13-21, Reborn class-trainer scroll shops 9781022-30, Chromie 990782). Result: 1,091 reachable vendors, 1,199
  lists.
- **Per item**: item template exists, ExtendedCost exists in ItemExtendedCost.dbc (13,777 rows), visible to one of the 9
  classes (`SendListInventory` hides BoP items whose AllowableClass misses the player), reference rows (negative item)
  resolve, required level, cost currency.
- **Merchant NPCs without the flag**: every reachable spawn whose subname reads like a shop (smith, merchant, vendor,
  supplies, goods, baker, cook, ...) with no vendor flag or no stock, checked against the Bronzebeard WDB creature cache
  (`hertigservices/ascension-data` `by-mode/warcraft-reborn`), the Ascension S10 vendor harvest
  (`cachedata/lua/harvest/vendors.tsv`, Asc-other) and the CoA export (`exiles-db-export` `npc_vendor`, CoA, secondary).

## Findings

- No reachable list holds a missing item, an unknown ExtendedCost or an unresolved reference row; only 3 items in all lists are
  hidden from all 9 classes (Noblegarden 32836/32837 one each, Millhouse 179538 one).
- The vendors the first query called empty are not empty: Edrim Skysong (16 slot lists, 982 Mythic Coin items), Guardian of
  Time (lists 9781000-9781030, 18-110 rows), Overlord Runthak / Major Mattingly (13 token lists, 72-144 rows), Markus /
  Mar'toge (10 Mark of Triumph lists), Thorne / Korgash / Vik Smalls / Hadwin / Krogash (gossip lists, 18-149 rows) open
  script or gossip lists; their own creature entry is not their stock.
- **12 merchant NPCs could not be traded with at all** (no vendor flag, no rows) although Bronzebeard clients cached them:
  fixed below.

## Fixed

| Entry | Name | Map / zone (WorldMapArea, approx.) | Items before → after | Stock source |
|---|---|---|---|---|
| 98400 | Gah'do <Superior Weaponsmith> | 0 / Searing Gorge | 0 (no flag) → 4 | CoA export, same creature; items in the BB item cache |
| 213500 | Morghast <Apprentice Weaponsmith> | 0 / Silverpine Forest | 0 → 4 | CoA export, same creature |
| 299700 | Aga Stonehoof <Weapons Merchant> (4 spawns) | 1 / Ashenvale | 0 → 4 | CoA export, same creature |
| 316701 | Ugs <Superior Weaponsmith> | 0 / Arathi Highlands | 0 → 4 | CoA export, same creature |
| 329700 | Le'bumba <Exotic Goods> | 1 / Desolace | 0 → 4 | CoA export, same creature |
| 332200 | Laya Misthoof <Weaponsmith> (4 spawns) | 1 / Stonetalon Mountains | 0 → 4 | CoA export, same creature |
| 587000 | Grubnak the Bargain-Snatcher <Exotic Dealer> | 1 / Stonetalon Mountains | 0 → 9 | CoA export, same creature |
| 45902 | General Burch <Cook> | 0 / Tirisfal Glades (Brill; the WMA box says W. Plaguelands) | 0 → 2 | CoA export, same creature |
| 164172 | Geralda <Assistant Baker> | 0 / Scadeald | 0 → 8 | **INFERRED**: list of the baker Hestwin Honeycrust 164034 |
| 164283 | Vaelor <Trade Supplies> | 0 / Scadeald | 0 → 22 | **INFERRED**: list of Jorell Duvren 164180 <Trade Supplies> |
| 164294 | Thalior Brightwind <Blacksmithing Supplies> | 0 / Scadeald | 0 → 6 | **INFERRED**: list of Bodvar Forgeheart 165630 <Blacksmithing Supplies> |
| 741722 | Martin Lesterfield <Scrolls and Oddities> | 1 / The Barrens | 0 → 12 | **INFERRED**: Scrolls of Strength/Intellect/Stamina/Spirit/Agility/Protection I and II, 2 in stock, 9000 s restock (as Deneb Walker 2805 sells scrolls) |

Each gets `npcflag | 128` (vendor; Vaelor and Martin keep their quest flag, the stock 130 pattern) and its rows, all for gold.

## Left alone

| Vendor(s) | Why |
|---|---|
| All map 530 / 571 / 609 / TBC-WotLK instance vendors (Silvermoon, Exodar, Shattrath, Dalaran, ...) | unreachable: Map.dbc expansion 1/2, expansion-0 sessions (A10, D-022) |
| 26309 + 26724-26765 "[DND] TAR Pedestal" | game event 31 never starts (VENDORS-empty.md) |
| 16786/16787 Argent Quartermaster/Outfitter | only in Scourge Invasion events 17/130, which never start on their own |
| 3044 Miles Welsh, 4165 Elissa Dumas, 5173 Alexander Calder, 5698 Joanna Whitehall, 15006 Deze Snowbane | the "Show me what you have for sale" option is conditioned on the Scourge Invasion letter quests 9295/9299/9300 (stock AzerothCore, empty there too); event 17 never runs, so the option never shows |
| 112785 Sergeant Major Braeg / 112795 First Sergeant Kula <War Veteran> | the S10 harvest shows Braeg selling Classic rank PvP gear for honor; PvP progressions are owner decision E06-b "keep current" (E06.md), so not opened here. Owner question |
| 400000 Romus the Redeemer <Commendation Exchange> | CoA lists 119 raid epics but loses the price (all ExtendedCost 0), and no source names the commendation currency; selling raid epics for gold would be wrong. Owner question |
| 164411 Ellerdin <Fruit Seller>, 164993 Paladin Reinhardt <Weaponsmith> | not in the Bronzebeard creature cache and no stock anywhere; may not have been live on Bronzebeard |
| 179542 Mazoga Museda (9 rows) | designed in D05 (9 Triumphant Raider Token prices); the CoA list (62) is CoA's |
| Blackmarket Artisan Supplies 970000-970042 (1-3 rows each) | by design: scattered rare recipes (F01, rev_20261129_03) |
| 363 rows above level 60 on 65 Classic vendors (poisons VII-IX, Outland/Northrend food, TBC/WotLK scrolls) and 3 Expert/Artisan riding tomes on Tiraxis | stock AzerothCore stock; 40 of the 82 items are in the Bronzebeard item cache, so live probably listed them too; harmless (unusable at 60). Not removed |
| Sporeggar / Ogri'la tabards (Glowcap / Apexis Shard) on tabard designers | the Ascension S10 harvest shows the same 18 rows on Rebecca Laughlin 5193; unbuyable while Outland is gated |
| 31425/31427/31429/31433 (Orgrimmar copies) | phase 192 copies, no flag in stock either |

## Open

- Not verified: no build, no `verify_all.py`, no in-game check (controller owns the slot). The scenario
  `bb-vendor-audit-merchants-stocked` asserts every list's full row count and one item each.
- UNVERIFIED: the CoA stock of the eight CoA-sourced merchants is what Bronzebeard sold; only the items themselves are proven
  in the Bronzebeard item cache.
- Aga Stonehoof and Laya Misthoof each have 4 spawns stacked within 8 yards (data as imported); not changed.
