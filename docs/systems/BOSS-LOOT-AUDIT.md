# Boss loot audit (2026-11-18)

Owner: "nothing placeholder, nothing that does not work". Scope: the loot of bosses and rare elites in every Classic
dungeon and raid on Atherion (maps 33-48, 70, 90, 109, 129, 189, 209, 229, 230, 249, 289, 309, 329, 349, 389, 409,
429, 469, 509, 531, 533), the CoA custom instances 936/937 (and 645, which has no entrance), and the world boss maps
880-891. Normal, Heroic, Mythic and Ascended difficulty templates were included. These earlier audits were not
repeated: INSTANCE-AUDIT, ITEM-INTEGRITY-AUDIT, CREATURE-INTEGRITY-AUDIT, PLACEHOLDER-AUDIT. CA-6 (level 61-80 CoA
loot on level-63 mobs) is decided.

Core branch `bb/boss-loot` (worktree `E:\Bronzebeard\wt\core-loot`, base `bronzebeard/main` c435998f7e), commit
`7f029cb865`:
- `data/sql/updates/pending_db_world/rev_20261216_01_bb_loot_world_boss_soggoth_atalzul.sql`
- `apps/coa-gameplay-test/scenarios/bb-loot-world-boss-soggoth-atalzul.json`

`codestyle-sql.py --files` passes. `run.py validate` passes, and `catalog.py --check` validates 4,832 scenarios.
**Not applied, built or run.** The verify slot was busy, so `verify_all.py` and the gameplay stage are still pending.
The change is SQL only, so no build is needed.

## Method

All checks were read-only. Sources:
- the live `bb_world`. Its `updates` table shows every main pending file through `rev_20261212_04` as applied
  (2026-11-18 11:24), so the live DB equals main. The `bb/content-audit-5/6` files are not merged and touch no loot.
- the DataDir DBCs DungeonEncounter, Map and MapDifficulty.
- the boot log `Errors.log`/`Server.log` of 2026-11-18 11:24.
- the loot code: `LootMgr`, CoADungeonLoot (Heroic/Mythic variants and the guaranteed gear drop), CoADungeonSpoils,
  FlexItems/FlexLoot (Molten Core pools), BronzebeardWorldBossHeroicLoot, WorldBossInstance.h, boss_world_custom_coa.
- the exiles-db export (creature_loot, 2026-09-13) and the Bronzebeard (warcraft-reborn) item cache.

**Boss set: 343 creatures, 934 templates with their difficulty entries.** A creature is in the set when it is:
- a rank 2/3/4 spawn on these maps;
- the credit creature of an `instance_encounters` row whose DungeonEncounter map is in scope;
- a rank 2/3 member of a summon group or a SmartAI summon from these maps.

Every DungeonEncounter name on these maps was matched to the set. The names left over are group names ("The Seven",
"Ring of Law"), spelling differences (Ramnstein, Ghaz'rilla, Okthor) or the CoA rename of Deathsworn Captain to
Captain Midwinter 3872.

Each loot table was expanded recursively, following `Reference` > 0 into `reference_loot_template`. A row with
`Reference` > 0 is a reference, never an item; this avoids the error that PLACEHOLDER-AUDIT later corrected.

## Results by check

| Check | Hits | Outcome |
|---|---:|---|
| Template of a difficulty entry missing | 0 | – |
| lootid set but no rows / reference missing / item missing | 0 / 0 / 0 | the boot log agrees: no loot error for any creature or GO in scope (the 5 creature and 8 GO "does not exist" lines are open-world Apex hunts and props) |
| Dead rows (chance 0 outside a group, lootmode 0, count 0) | 0 | – |
| lootid 0 | 58 templates | **8 fixed** (Soggoth, Atal'zul + 167532/267532); the rest by design, see below |
| Gold only | 0 | the gold-only ones (Doom'rel, Victor Nefarius, Eye of C'Thun, Thane Korth'azz) are stock lootid 0 |
| Placeholder names (UNUSED/Test/Deprecated/[PH]) | 1 real | 44577 "UNUSED - Heroic Key to the Focusing Iris" on Sapphiron (1), Naxxramas, not released. The other 12 hits are real names (Pysan's Old Greatsword, Old Moneybag, Gloves of Old, Carapace of the Old God…) |
| ItemLevel > 100 or RequiredLevel > 60 | 10 open tables, 2 closed | open: only Worldforged Key Fragment 97730 (ilvl 65535, the live cache value) in Heroic/Mythic BRS, BRD, Scholo, Strat and DM. Closed: Naxxramas 533 (WotLK level-80 tables, not released) |
| Quest-only / junk-only tables | 3 | Arugal 10000 (SFK event image, not killable) |
| Coded loot (Molten Core pools, MC token references, `bb_world_boss_heroic_loot`, `coa_dungeon_loot_variant`) | 0 bad | all 70×4 MC pool rows, 36 token references and 29 world boss Heroic rows resolve. No "Invalid dungeon loot variant" line at boot |
| Chests | 0 bad | details below |

Chests:
- Cache of the Firelord 179703 (14 items, with the Raider's Commendation)
- Chest of The Seven 169243
- Gordok Tribute 179564 (Mizzle's SmartAI summon; the instance script sets its loot mode)
- Arena Spoils 181074 (blackrock_depths.cpp)
- Sothos and Jarien's Heirlooms 181083
- The Prince's Chest, Ancient Treasure, Relic Coffer, Jinxed Hoodoo Pile, Felvine Shard

Every one has a non-empty table with valid items. The lootid-0 Supply Crates (Stratholme), Warpwood Pods (Dire Maul)
and the Thunderbrew Lager Keg are stock.

## Fix

| Boss | Defect | Fix | Source |
|---|---|---|---|
| The Will of Soggoth 64605 (map 883) and Atal'zul, the Soulreaver 67532 (map 890), with Atal'zul's difficulty templates 167532/267532 | The shrines take raids there (rev_20261112_52), but every template had lootid 0. The generic world boss death (`WorldBossInstance.h` boss_death) rolls the boss's lootid once per four players, so a kill gave no boss item: only runes, Bazaar Tokens and the Treasures of Azeroth chest | `lootid` set. Tables: 64605 has 11 epics at 9.091 % in group 1. 67532 has 7 epics at 14 % and Soul Essence Vial at 2 %. 167532 has the same eight as their @Heroic Raid@ versions 311xxx | exiles-db export creature_loot rows of these exact entries. All 27 items are in the Bronzebeard item cache, so live clients saw them. The export's Treasures of Azeroth row is left out, because the script already gives chest 1615011 to every player (the Setis/Snowgrave precedent) |

Decision on the difficulty mapping:
- The export keys Atal'zul's Heroic items on 167532, but in this core raid difficulty 2 is the world boss maps' Heroic
  (`HIGHEST_OPEN_DIFFICULTY`, `Map::IsHeroic`, C05). Setis and Snowgrave also drop their normal items on difficulty 1.
- So 167532 (difficulty 1) points at the normal table 67532, and 267532 (difficulty 2) points at the Heroic table
  167532.
- 367532 keeps no loot, because the shrine refuses difficulty 3.
- The export's three 1311xxx rows for 267532 are not used: those items are absent from the Bronzebeard cache.

The regression scenario is `bb-loot-world-boss-soggoth-atalzul`. It checks:
- one epic on every roll for 64605, 67532 and 167532 (10,000 rolls each);
- no @Heroic item outside the maps;
- through the shrine on raid difficulty 2, Atal'zul (template 267532) gives an @Heroic epic on every roll;
- on difficulty 1 he gives the normal items.

## Left alone, and why

- **lootid 0 by design (stock AzerothCore also has 0):**
  - The Seven 9034-9040 (loot is in Chest of The Seven)
  - Grand Crusader Dathrohan 10812 (Update Entry to Balnazzar 10813)
  - Aurius, Old Ironbark, Ironbark the Redeemed (friendly event NPCs)
  - High Justice Grimstone, Lord Victor Nefarius, Scarshield Infiltrator
  - Highlord Mograine 16062 (SM Ashbringer event)
  - AQ40 Merithra, Caelestrasz, Arygos, Eye of C'Thun, The Master's Eye (closed, stage 7)
  - Naxxramas Four Horsemen (not released; loot in their chest)
  - Zul'rogg 67533 (Atal'zul's bound add; the export has no rows for him either)
- **Heroic Soggoth drops the normal items.** His script does not set `LOOT_MODE_HARD_MODE_1` the way Setis and
  Snowgrave do. A `bb_world_boss_heroic_loot` row would swap only the first item, because `FillLoot` applies it before
  the death script's extra rolls. The 311xxx Heroic versions exist and are cached. The fix needs C++ (SetLootMode, plus
  LootMode 2 rows), which this SQL-only task does not include. Owner/C05 follow-up.
- **Soggoth's and Atal'zul's items are not in the Treasures of Azeroth world boss pool 978060.** Snowgrave's are
  (rev_20261107_15). Adding them would be a design choice; no source lists them in it.
- **Export-only differences on populated tables (747 of 826 compared templates).** Not loot errors:
  - The export attaches the generic Dungeon Spoils pools (Heroic 1202039, Mythic 1027965; 829-835 items at 0.113 %) to
    about 190 Heroic and 195 Mythic boss templates. This repo gives those pools as final-boss and Mythic+ containers
    (CoADungeonSpoils, MythicPlus), and the stock Stockade and Bazil rows keep them on purpose.
  - Molten Core difficulty items come from `coa_mc_item_pool` (FlexItems), not from creature tables.
  - Onyxia is the Bronzebeard classic table (rev_20261114_70, E02). CoA's own Onyxia (Chromatic Headpiece, Head of
    Onyxia 97269) differs.
  - Normal Scholomance bosses lack the CoA set-completion pieces (Deathbone Wristguards 99222, …) and the Key Fragment
    that CoA has. No Bronzebeard source shows them dropping there. Uncertain expectation; not changed.
- **BWL and AQ20/AQ40 bosses have no Raider's Commendation** (E02 says "every raid boss"). They are closed (stages 6/7),
  and the export has none on them either. Revisit when they open.
- **Mythic Stockade bosses Dextren Ward, Targorr and Hamhock have no gear.** That matches the export's signature rows
  (Sigil + Mark only). The guaranteed-gear pool is empty for them.
- **Out of scope, noted:**
  - Apex hunts 9916212-9916214 have lootid tables missing (boot errors); they are open-world.
  - Mythic+ `coa_mythic_forces` and `coa_mythic_reward` are empty (boot: "0 enemy forces values, 0 cache rows"). The
    keystone system belongs to its own audit.
  - Blackrock Caverns 645 has no entrance trigger.

## In-game checks (after deploy)

1. Boot: no new loot error lines.
2. Raid of 4+ on Normal: kill The Will of Soggoth through the Darkshore shrine. His corpse holds one of the eleven
   items (Eles'finel, Twilight Faceguard, …) per four players. Before the fix: nothing but the mailed or bagged rewards.
3. Atal'zul through the Eastern Plaguelands shrine:
   - On Normal: items 11329-11430.
   - On Heroic (raid difficulty 2): the "@Heroic Raid@" versions (Talisman of Soul Theft ilvl 78, …).
