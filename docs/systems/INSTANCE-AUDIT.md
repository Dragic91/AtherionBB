# Instance audit (2026-11-18)

Owner: "everything in game fully perfect, no placeholders, nothing that does not work".
Scope: every Classic dungeon and raid an Atherion player can enter (maps 33-48, 70, 90, 109, 129, 189, 209, 229, 230,
249, 289, 309, 329, 349, 389, 409, 429, 469, 509, 531; battlegrounds 30/489/529 only for their exit triggers; Naxxramas
533 not released). Creature, world object, item and quest audits of 2026-11-18 were not repeated.

Core branch `bb/instance-integrity` (worktree `E:\Bronzebeard\wt\core-instances`, base `bronzebeard/main` 2ecdfb810),
commit `9a6f6ef66`:
- `data/sql/updates/pending_db_world/rev_20261208_01_bb_instance_encounters.sql`
- `data/sql/updates/pending_db_world/rev_20261208_02_bb_dungeon_health_missing_creatures.sql`
- `apps/coa-gameplay-test/scenarios/bb-instance-ubrs-mythic-final-boss.json`

`codestyle-sql.py --files` passes, every statement passes `EXPLAIN` on `bb_world` (primary-key range scans),
`catalog.py --check` (4,819 scenarios) and `run.py validate` pass.
**Not applied, built or run**: release gate 22 owned the machine, so `verify_all.py` and the gameplay stage are pending.

## Method

Read-only: live `bb_world` (SELECTs, exported to TSV), the server DataDir DBCs (Map, MapDifficulty, AreaTrigger,
DungeonEncounter, DungeonEncounterExtra, LFGDungeons, LFGDungeonGroup), the boot logs `Errors.log`/`Server.log` of
2026-11-18 01:49, the code (ObjectMgr::LoadInstanceEncounters, Map::UpdateEncounterState, KillRewarder, LFGMgr,
AscensionLfgObjective/BossExperience, CoADungeonSpoils, mod-coa-mythic-plus, AscensionRaidRelease), stock AzerothCore
`data/sql/base/db_world` and the CoA exiles export (creature_spawn). The live DB has pending SQL up to
`rev_20261201_12`; main's later files (`rev_20261202`-`rev_20261207`) were read and taken into account.

Checks per instance and difficulty:
1. Entrance/exit `areatrigger_teleport` rows: trigger present in AreaTrigger.dbc, target map and position equal to stock.
2. `dungeon_access_template`/`_requirements`: level per difficulty, quest/item requirements reachable.
3. `instance_template.script` and every creature/spawn ScriptName registered in code (the boot check
   `Script named '...' is assigned in the database, but has no code!` logged 0 lines; cross-checked by grep).
4. Every boss (encounter credit creature + every rank-3 spawn): spawned once per MapDifficulty difficulty or summoned by
   a script/SmartAI/event/summon group; a difficulty template per difficulty; a non-empty loot table with valid
   references and items.
5. `instance_encounters` against DungeonEncounter.dbc per (map, difficulty): rows that load, credit creature spawned
   in that difficulty, final encounter (`lastEncounterDungeon`) valid and unique per LFG dungeon.
6. Every LFGDungeons.dbc entry on these maps: one loadable final encounter, entrance from `lfg_dungeon_template` or the
   map's entrance trigger (`ObjectMgr::GetMapEntranceTrigger`).

## Per instance

Release stage is 5 (`Ascension.CallboardCache.ReleaseStage`): Heroic and Mythic dungeons, ZG, MC and Onyxia are open;
BWL (6) and AQ20/AQ40 (7) refuse entry with "Instance is closed".

| Map | Instance | Status |
|---|---|---|
| 33 | Shadowfang Keep | OK, N/H/M; 4 dead health rows removed |
| 34 | Stormwind Stockade | OK, N/H/M |
| 36 | Deadmines | OK; Sneed is summoned by Eject Sneed 5141 on the Shredder's death |
| 43 | Wailing Caverns | **fixed**: Heroic Cobrahn/Skum/Verdan were dropped at load; Mutanus comes from the Naralex event |
| 47 | Razorfen Kraul | OK |
| 48 | Blackfathom Deeps | OK |
| 70 | Uldaman | OK; 4 dead health rows removed |
| 90 | Gnomeregan | **fixed**: Heroic Crowd Pummeler was dropped at load; Mythic Techbot has no spawn (left, see below) |
| 109 | Sunken Temple | OK; Avatar of Hakkar via SmartAI 8440 + event_scripts 8502 |
| 129 | Razorfen Downs | OK; Tuten'kash via the gong summon group 148917 |
| 189 | Scarlet Monastery | OK, all 4 wings; 4 dead health rows removed |
| 209 | Zul'Farrak | OK; Gahz'rilla via gong 141832, Nekrum/Sezz'ziz via the pyramid event |
| 229 | Blackrock Spire | **fixed**: Mythic Drakkisath was dropped and UBRS Mythic 2044 had no final boss |
| 230 | Blackrock Depths | OK; Ring of Law through Grimstone (blackrock_depths.cpp:248) |
| 249 | Onyxia's Lair | **fixed**: Basalthane had no encounter rows |
| 289 | Scholomance | OK; 4 dead health rows removed |
| 309 | Zul'Gurub | OK; Arlokk/Gahz'ranka/Edge of Madness (Gri'lek always, event 27) summoned |
| 329 | Stratholme | OK; Balnazzar via Dathrohan Update Entry; 2 dead health rows removed |
| 349 | Maraudon | OK; Mythic Veng/Maraudos have no spawn (left, see below) |
| 389 | Ragefire Chasm | OK; Zelemar via GO 182024 |
| 409 | Molten Core | OK; Majordomo/Ragnaros summoned by instance_molten_core.cpp:404/409; Ascended needs Attunement to the Core (Lothos 14387 spawned) |
| 429 | Dire Maul | OK; 2 dead health rows removed |
| 469 | Blackwing Lair | closed (stage 6); data present, not fixed further |
| 509 | Ruins of Ahn'Qiraj | closed (stage 7) |
| 531 | Temple of Ahn'Qiraj | closed (stage 7) |
| 533 | Naxxramas | not released; Heroic/Mythic spawns absent by design |

Areatriggers: all 105 rows on these maps exist in AreaTrigger.dbc and match stock (the one difference, 2171, is the
Deeprun Tram exit). Every instance has an entrance. All bosses cover every difficulty of their map; every boss loot
table has rows, valid references and existing items. No ScriptName is missing.

## Fixes

| # | Defect | Fix | Source |
|---|---|---|---|
| 1 | Heroic encounters 1586 Lord Cobrahn, 1589 Skum, 1591 Verdan, 1381 Crowd Pummeler named final dungeons 2693/2721/2725/2727, which do not exist; `LoadInstanceEncounters` skipped them, so these Heroic kills gave no encounter credit (4 boot errors) | `lastEncounterDungeon` = 0 | LFGDungeons.dbc (no such ids; Heroic WC/Gnomeregan are whole dungeons 1691/1704); DungeonEncounterExtra.dbc puts them in 1691/1704, finals 1592/1382 |
| 2 | Mythic Drakkisath 2280 final for LBRS 2032 (already Wyrmthalak 2275), skipped at load; UBRS Mythic 2044 had no final boss | `lastEncounterDungeon` = 2044 | DungeonEncounterExtra.dbc row (2280, 10363, 2044, 2044); LFGDungeons 2044 = UBRS, map 229, diff 2, "Classic Raid Mythic"; same pattern as 280->44, 1280->1044 |
| 3 | Basalthane (10189, spawn 9650000, all 4 difficulties) is DungeonEncounter.dbc 9073-9076 but had no `instance_encounters` row: its kill was never a raid encounter credit | 4 rows, credit 10189, not final (Onyxia stays final) | DungeonEncounter.dbc 9073-9076 (map 249, diff 0-3, index 0) |
| 4 | 20 `coa_dungeon_health` rows for creature entries without a template (Ascension ids 80276 Kirtonos, 80274 Ramstein, Abomination, Shade, ...): never loaded, 20 boot errors | rows deleted | Creature.cpp:84-87; creature_template has none of the 9 entries; no spawn uses them; Kirtonos 10506/Ramstein 10439 carry the same values |

Regression: `bb-instance-ubrs-mythic-final-boss` (LFG group assigned 2044, Drakkisath credit, state = finished).
Fixes 1, 3 and 4 are proved by the boot log after the deploy (the lines below disappear).

## Left alone, and why

- **Ring of Law Mythic 2981-2986** (six arena bosses, final for 2030; 6 boot errors). Works through another path:
  Grimstone's credit (blackrock_depths.cpp:248) finishes the Prison wing, and mod-coa-mythic-plus
  (MythicPlus.cpp:422-425) maps the arena bosses to Grimstone because these rows are dropped. Loading them would flag
  the six arena bosses as dungeon bosses in every difficulty.
- **Mythic Emperor 2245** final for Normal Upper City 276 (1 boot error). The client DBC says so; Mythic Upper City
  2276 is finished by 36054 (same creature). Changing it would change which encounter Mythic+ reports for the kill.
- **Normal-difficulty CoA DBC encounters without rows** (rares such as Panzor 140, Spirestone bosses 141-151,
  Stratholme 152-154, Dire Maul 155-157, Scholomance 158/159/980, Zelemar 985, Halmgar 9996, Meshlok 9997,
  Plaguemaw/Ragglesnout 9998/9999, Obsidian Sentinel 2172; BRD Mythic 2238-2241/2243; WC Mythic 2585-2592/2601,
  which duplicate 3318-3326). Normal 5-man has no lockout; the dungeon-boss flag already comes from the Heroic rows;
  adding rare spawns to a wing would split the Dungeon Finder boss XP (AscensionLfgBossExperience) over bosses that
  may not spawn. Uncertain expectation.
- **Mythic-only encounters with no spawn**: Techbot 2604 (Gnomeregan; stock spawn is outside on map 0), Veng 2611 and
  Maraudos 2612 (Maraudon). No source has a position inside the instance (stock, CoA export). Uncertain.
- **Client DBC quirks**: Mythic Spire encounters 2141-2151 all use index 0; BRD Mythic 36050-36054 reuse indexes 0-4.
  Client data; must stay equal to the client.
- **BWL/AQ** (closed) and **Naxxramas** (not released): not fixed further. Xarthos 14012 is the client's BWL final for
  422 while the server uses Nefarian; revisit when BWL opens.
- **Map 35 Stormwind Vault** trigger 107: stock, behind the vault; not an instance.
- **62 "difficulty entry with ScriptName"** warnings: harmless, the base ScriptName is used.
- **Kazzak spawn 9600055 with INSTANCE_BIND outside an instance**: world boss, not in scope.

## In-game checks (after deploy)

1. Boot log: the lines "marked as final for invalid dungeon id" (4), "General Drakkisath ... already marked" and
   "Invalid dungeon health override" (20) are gone; the Ring of Law (6) and Emperor 2245 lines remain by design.
2. Heroic Wailing Caverns: kill Lord Cobrahn, open Raid Info / the boss list — Cobrahn shows as defeated.
3. Onyxia's Lair: kill Basalthane — it shows as defeated in the raid's boss list; loot and Raider's Commendation unchanged.
4. `.mythic wings` is unchanged for BRD and Gnomeregan (no wing or required count moved).
