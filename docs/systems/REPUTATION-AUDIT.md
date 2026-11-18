# Reputation audit (2026-11-18)

Owner: "no placeholders, no broken or purposeless stuff, everything fully perfect". Goal: every Classic faction an
Atherion (expansion 0, level 60) player can gain standing with has a reachable source, every reputation-gated reward can
be reached, and no reputation data points at missing or TBC/WotLK factions.

Core branch `bb/reputation-integrity` (worktree `E:\Bronzebeard\wt\core-reputation`, base `bronzebeard/main` 89fff69a0),
commit 912d65d13:
- `data/sql/updates/pending_db_world/rev_20261210_01_bb_reputation_hydraxian_kill_rows.sql`

Scenarios: `apps/coa-gameplay-test/scenarios/bb-reputation-molten-core-trash-hydraxian.json`,
`bb-reputation-silithus-cyclone-warrior-hydraxian.json` (`run.py validate` and `catalog.py --check` pass;
`verify_all.py --stages source --base bronzebeard/main` PASSED; gameplay not run: the verify slot is held).

## Method

Live `bb_world`, SELECT only (batch 2 pending SQL `rev_202612*` read by hand: none of it touches reputation rows or the
creatures below). Server DBCs from `~/bb-runtime/run/data/dbc`: Faction.dbc (417 rows, 111 with a reputation index),
Map.dbc (expansion per map), QuestFactionReward.dbc, Spell.dbc (`SPELL_EFFECT_REPUTATION` 103, 117 effects).
**Reachable** = as VENDOR-AUDIT.md: a spawn in phase 1 on a Map.dbc expansion-0 map, not only in game events 17, 31, 130,
194 or 195. A faction counts as TBC/WotLK when its parent chain reaches 980/936 or 1097/1037/1052/1117.
**Quest source** = quest not in `disables`, a reachable creature or gameobject starter and ender; repeatable = SpecialFlags 1
or daily/weekly flag. Quest standing = override/100, else QuestFactionReward row 1. **Best standing** per faction =
Exalted with a repeatable source or an Exalted-capped kill row, else the higher of the top kill cap and base + all
one-shot quests. Battleground factions (AV, WSG, AB) are fed by `Battleground*.cpp` and counted as reachable.
References: Bronzebeard WDB item and creature caches (`hertigservices/ascension-data`, `warcraft-reborn`), the CoA export
(`exiles-db-export`, 2026-09-13, CoA, secondary), stock AzerothCore base SQL.

## Checks

| # | Check | Scope | Result |
|---|---|---|---|
| 1 | Every Classic faction has a reachable source | 47 Classic rep factions; 2,250 kill rows, 11,348 quests | all city factions, AD, Timbermaw, CC, Thorium, Hydraxian, Zandalar, Brood, the four goblin towns, Bloodsail, Ravenholdt, Wintersaber, Shen'dralar, DMF reach Exalted; Syndicate Neutral, Gelkis/Magram Honored (Classic design); AV/WSG/AB by battleground code |
| 1a | Kill rows vs the CoA export on reachable creatures | 2,724 CoA rows | **5 missing Hydraxian rows (fixed)**; 207 value differences are the vmangos 1.12 values of `rev_20260923_63` (CoA keeps stock AC), not defects |
| 2 | Rep-gated vendor items: QM spawned, standing reachable, item exists | item `RequiredReputation*` (5,022 items) and vendor conditions type 5 (CONDITION_REPUTATION_RANK) | none above reachable standing on a reachable vendor; every QM of a Classic faction is spawned (Lokhtos, Hasana, Lightspark, Miranda, Meilosh, Vargus, Mishta, Aendel, Kania, Rin'wosho, Rivern, the WSG/AB QMs); AV and AQ20 Andorov are spawned by script |
| 3 | Rep-required items reach their rank | same | item rep fields equal the Bronzebeard item cache for all 79,285 cached items (0 differences) |
| 4 | No TBC/WotLK onkill on Classic creatures; spillover | onkill on reachable spawns; 26 spillover rows + `ClassicPlusReputation.h` | none; all spillover targets exist; at level 60 `ClassicPlus.ReputationSpillover` uses the vmangos table (Alliance/Horde 25% to capitals, Steamwheedle 100% to goblin towns) |
| 5 | Quest rewards to nonexistent factions | 5 slots x 11,348 quests | one: 9316 "[TXT] Goblin Savages" -> 630 (not in Faction.dbc), disabled, no giver; the loader zeroes it. Harmless, unchanged |
| 6 | TBC-faction quests with reachable givers | Violet Eye, Keepers of Time, Scale of the Sands, Cenarion Expedition | 42 quests, all MinLevel 66-70: unreachable at the cap |
| 7 | Rep spells (effect 103) | 117 effects | CoA spells 2108501/2108502 "Majordomo Executus - On Kill Reputation" (100 Hydraxian to the raid) are cast by nothing (see Left) |

## Fixes

| Creature | Before -> after | Source |
|---|---|---|
| Flamewaker 11661, Corvus the Nimble <Hand of the Harbinger> 11662, Lava Annihilator 11665, Core Hound 11671 (Molten Core, 49 spawns) + their Heroic/Mythic/Ascended copies 111xxx/211xxx/311xxx | no kill reputation -> 20 Hydraxian Waterlords up to Honored | value: CoA export (equal to this DB on all 26 Hydraxian rows both hold); cap **INFERRED** from every other MC trash row (Honored); copies as mod-coa-raid-difficulty gives every MC creature (`Player::RewardReputation` reads the difficulty template's row) |
| Cyclone Warrior 11745 (Silithus, 5 spawns) | none -> 5 Hydraxian up to Friendly | value: CoA export; cap **INFERRED** from Dust Stormer 11744 / Desert Rumbler 11746 (same 5, Friendly) |

## Left, and why

| Item | Why |
|---|---|
| Majordomo Executus gives no Hydraxian standing | CoA's DBC has spells 2108501/2108502 (100 to enemies and allies within the raid radius) that nothing casts. Needs C++: cast 2108501 in `boss_majordomo::CompleteEncounter` before the faction switch. A `spell_linked_spell` on 19484 is wrong: Vaelastrasz casts the same id. Follow-up with a build. |
| Vekniss Guardian 15233 Brood kill cap Hated (every other 100-value AQ40 trash row: Neutral) | stock AC row, no source for the cap; kept |
| AV commander quest turn-ins: `BattlegroundAV.cpp:197/204/211` call `RewardReputationToTeam(teamId, ...)` with the team id as faction | upstream AzerothCore bug, no rep lost (the quests reward it themselves); C++ |
| Keepers of Time QM Alurmi 21643 (Caverns of Time, live-cached), Apprentice Darius 18255, Andormu 19932, TBC tabards on capital tabard vendors | standing unreachable while Outland/CoT instances are gated; consistent with VENDOR-AUDIT "Left alone" |
| Items requiring Ramkahen 1173 (Cataclysm, not in Faction.dbc): 6 + 12 Bloodforged | no source sells or drops them; the loader drops the requirement; live cache identical |
| Faction 1162 (no name) shares reputation index 0 with Bloodsail 87 | client DBC (P7 boot error 93) |
| Argent Dawn Scourge Invasion QMs 16786/16787 | event 17 never starts (VENDOR-AUDIT) |

## Owner questions

1. **Stromgarde (1600, CoA custom).** Visible to Alliance characters; 4 one-shot quests give 3,250 (Friendly max). Its 23
   items need Honored-Exalted but no vendor, loot or quest gives them. Add a source and a quartermaster, or hide the faction?
2. **The Ruby Attrition (1601, CoA custom).** 81 items need Friendly-Exalted; no kill, quest, spell or vendor source at all.
   Keep dormant or design a source?
3. **Allegiance (1161, CoA custom).** A visible bar at 1,500 (Neutral) for every race with no source or reward. Purpose?
4. **Thorium Brotherhood CoA rewards 856006-856034** (9 items, Revered/Exalted) and the CoA Zandalar/CC/Timbermaw/Hydraxian
   reward copies with no vendor: should Lokhtos and the other QMs sell them (no live vendor list survives)?
5. **BG quartermaster gear has no reputation gate** (WSG/AB/AV items carry no rank and no condition, matching the live item
   cache). Keep (E06-b "keep current"), or gate by Friendly-Exalted as in Classic?

## Overnight decisions (2026-11-18, owner asleep, cautious choice)

- Majordomo Executus: fixed in C++ (`boss_majordomo::CompleteEncounter` casts 2108501; scenario
  `bb-reputation-majordomo-executus-hydraxian`, core commit a2d4173ba).
- Stromgarde, The Ruby Attrition, Allegiance, unsold CoA reward copies: no source data, left dormant (nothing invented).
- Battleground quartermaster gear stays without a reputation gate (matches live).
