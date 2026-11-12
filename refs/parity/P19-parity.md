# P19 Content parity audit (1:1 with live Bronzebeard)

2026-11-12. Read-only audit: every record live Bronzebeard clients cached, compared with our `bb_world` and client DBCs.
No fixes were made. The fix batches at the end are also listed in `docs/PLAN.md` under "P19 Content parity (1:1)".

## Sources and method

| Side | What | Where |
|---|---|---|
| Live (ground truth) | WDB caches, mode `warcraft-reborn` (captured 2025-10-30 → 2026-09-04): quest 2,849 · creature 13,137 · gameobject 10,867 · item 79,285 · npc text 921 · page text 100 | `refs-data/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn/*.tsv.gz` (source #1) |
| Live | Questie-X Bronzebeard DB: 191 NPCs (with map % coordinates), 96 objects, 80 items, 123 quests | `refs-data/Xurkon__Questie-X-AscensionDB/Bronzebeard/*.lua` (source #3/#4) |
| Live | LootCollector pins with realm "Bronzebeard - Warcraft Reborn": 1,603 Worldforged + 1,514 Mystic Scroll | `cachedata/lootcollector/pins.tsv` (source #2). The Tareksoh Worldforged set (#7) was not downloaded: its Bronzebeard pins are this file. |
| Ours | `bb_world` (SELECT only, exported by `tools/export.sh`), client DBCs in DataDir (AreaTable, Map, WorldMapArea, QuestSort) | WSL `~/bb-runtime/run/data/dbc` |
| Reference | Stock ACDB 16 base dump, used to tell stock rows from CoA/Ascension additions | `core/…/data/sql/base/db_world/*.sql` |

Re-run: `bash tools/export.sh <dir>/db` then `python3 -I tools/parity.py <dir> <outdir>` in WSL (about 40 s). `parity.py`
parses the Questie Lua as data (it executes nothing from refs-data).

**What a cache can prove.** A cache row holds what the server sent to a player: identity, text, rewards and objectives,
not spawns, loot, AI, levels or factions (FILE-GUIDE.md). So:
- Creature level, faction and npcflag are compared only for the 191 Questie NPCs. The cache has none of them.
- Quest race/class masks, PrevQuest and ExclusiveGroup come only from Questie (123 quests).
- Quest offer-reward text is not in the quest cache, so it is not compared.
- A record that is in our DB but in no cache is a *candidate* for CoA-only content, not proof. Caches hold only what players saw.

**Normalisation.** The comparison follows what *our* server would send for the same record:
- Quest: `$B` and line breaks count as whitespace, and `$N`/`$n` compare equal. Level is skipped when the cached row carries
  the per-player scaled flag 0x01000000. Flags are compared as `& 0xFFFF`. Money is compared only where
  `RewardMoneyDifficulty = 0`. GO objectives are encoded as `id | 0x80000000`.
- Gossip text: resolved through `broadcast_text` exactly as `QueryHandler.cpp:316-350` does.
- Item: `AllowableClass`/`AllowableRace` are compared on the stock class/race bits only.

**Systematic differences, not counted as findings:**
- Creature `movementId`: the live server sent 999 for 8,661 creatures.
- Creature `type_flags`: custom bits 0x80000000/0x08000000 differ on 1,009 creatures.
- Item `AllowableClass`: 813 items differ only above the stock class bits.
- Quest reputation overrides equal to the live tier: 0 found. The 770 quests that differ only in
  `RewardFactionOverride` are counted on their own line below.

**Scope columns.**
- *Phase-gated*: content that live Bronzebeard released after our release stage 5 (D-024: ZG + MC + Onyxia).
  It sits on BWL 469, AQ20 509, AQ40 531 or Naxxramas 533, or its title names that content.
- *Classic-gated*: TBC/WotLK content that Bronzebeard never opened (D-022). It sits on map 530/571 or a stock expansion
  instance, has required level above 60, or is in the level-70 Karazhan Crypts 1807 (M05).
- *N/A-BB*: the dev/Manastorm/CoA maps excluded in M05, the CoA-class quest sorts 505-531, and D-020/D-037 content.

Location comes from:
- quests: `ZoneOrSort`, then the spawn map of the quest starter
- creatures and GOs: our spawns, then stock ACDB spawns, then the zone of the cache quests that use them as objectives
- items: required level and `Map`

## Summary per domain

| Domain | In cache | Matched | Missing | Differs | CoA-only candidates | Phase-gated (after stage 5) | Classic-gated (TBC/WotLK) | N/A-BB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Quests | 2,849 | 962 | **298** | 1,361 (591 real + 770 rep-override only) | 301 | 7 | 218 | 3 |
| Quest givers/enders (of the 2,323 present in-scope quests) | — | — | **20 giver + 4 ender with none** | 202 none/unspawned rows that a smart_script, C++ literal, RewardNextQuest chain, stock ACDB or the Path to Ascension module explains (`*_scripted?`) | — | — | — | — |
| Questie quests | 123 | 27 | 3 | 93 (most are required level; 25 giver/ender) | — | — | — | — |
| Creatures | 13,137 | 6,846 | **2,726** (313 seen only on WCR) | 3,216 | 642 spawned | 172 | 177 | — |
| Questie NPCs | 191 | — | 4 | 156 field rows (level/faction/npcflag/subname) | — | — | — | — |
| Questie NPC spawn points | 689 points | 587 within 50 yd (median 0.9 yd) | **102 points on 22 NPCs** without a spawn within 50 yd | — | — | — | — | — |
| NPC gossip text (npc_text) | 921 | 615 | 285 | 21 (+45 not referenced by any gossip_menu) | — | — | — | — |
| Page text | 100 | 92 | 7 | 1 | — | — | — | — |
| Gameobjects | 10,867 | 5,163 | **2,282** (1,504 doodads type 5, 430 chests type 3, 348 other) | 3,243 | 434 spawned | 57 | 121 | 1 |
| Questie objects | 96 | 36 present | 47 (mostly Questie objective markers) + 13 placeholders | 32 points on 3 objects with no spawn within 50 yd | — | — | — | — |
| Items | 79,285 | 40,804 | 141 | 29,013 | (not listed, see I2) | 257 | 9,070 | — |
| · stock items | 21,310 | 11,958 | 0 | 2,092 | — | — | 7,260 (gated, all buckets) | — |
| · Reborn range (1,100,000–1,199,999) | 1,793 | 1,090 | 1 | 699 | — | — | 3 | — |
| · other Ascension items | 56,182 | 27,756 | 140 | 26,222 | — | — | 2,064 | — |
| Worldforged pins | 1,603 | 1,477 (92.1%) | **123 without a matching spawn ≤ 40 yd** (28: item in no GO loot; 95: nearest spawn too far) | — | — | 0 | 3 (Outland) | — |
| Mystic Scroll pins | 1,514 | — | — | — | — | 27 | — | 1,487 are kill sites of the scripted 4% world drop (`AscensionMysticEnchant.cpp:1148-1178`), not spawns |
| Zones with Bronzebeard content | 93 | 79 | 0 real (2 flagged, both explained below) | — | — | 2 | 9 | 1 |
| Maps with Bronzebeard content (incl. M05/C05 list) | 35 + 5 | — | **4 with 0 spawns**: 884, 891 (Kaldros), 726 Twin Peaks, 998 Kotmogu | — | — | 2 | 2 + 1807 | 1 |

Item field drift (in scope, rows per field):

| Bucket | Top fields |
|---|---|
| Ascension | stats 7,666, bonding 7,598 (live BoE/BoU, ours BoP), spells 5,247, SellPrice 4,920, BuyPrice 4,881, armor 4,682, displayid 4,174 |
| stock | displayid 1,138, ItemLevel 399, stats 288, armor 192, bonding 170, RequiredLevel 168 |
| Reborn | bonding 413, displayid 241 |

Creature field drift: HealthModifier 895, ManaModifier 740, KillCredit1/2 525/257, models 520, type 463, type_flags 445,
rank 327, subname 227, family 219, name 75.

GO field drift:
- castBarCaption 1,428 (live "Looting", ours empty)
- Data2 1,417 (mostly 2061/2066 on chests)
- displayId 218
- Data3 131
- Data1 (loot) 118
- type 32

Quest field drift, real groups (quests): level 316, other/flags 148, text 103, objectives 98, reward items 60, zone 32,
chain (NextQuestInChain) 31, money 10, XP 8, reward spell 7. In-scope missing quests by kind:

| Kind | Count |
|---|---:|
| LFG reward quests ("Classic Random …", "Classic Battleground …") | 148 |
| Hero's Call Board (sort −380) | 32 |
| City Siege (−381) | 7 |
| Path to Ascension (−379) | 7 |
| Class/profession/holiday sorts | 31 |
| Zone quests | 73 (1-10: 6, 11-20: 17, 21-30: 20, 31-40: 13, 41-50: 4, 51-60: 13) |

Area/map rows that are flagged but are **not** gaps:
- Alterac Valley 30: its creatures are spawned by the battleground code, not the DB, and M03 AUTO-VERIFIED entry.
- Zone 11211 "Ascension": a quest-log label that sits on test map 13.
- Dawnrise Island 909: Season-10 map, N/A-BB.

## Top issues ranked by player impact

1. **Custom start and low-level quests that cannot be picked up or are absent.**
   - Missing outright: Questie "The True Story" 254005 (Coldridge/Loch Modan chain) and "The Last Piece" 254014 / "Reversion" 254015
     (Barrens). Their NPCs Sakari 254014 and Queen Erethina 254016 are missing too.
   - The hidden human-start dungeon quests "Judging the Confessor" 1660081 and "Vaults of Inquisition" 1660088 have
     neither giver nor ender.
   - Pale Reach "An Assortment of Cheeses" 175206 has no giver.
   - NPC 162815 (cache "Cedric", Questie "Aldia", Elwynn) has no template.
   - Rows: `P19-quests.tsv` kinds `missing`/`giver_none`/`giver_differs`.
2. **The Beginner's Book of Ascension (class-trainer book, NPC 75118) has 3 spawns. Questie shows it at 29 points in 18 zones.**
   - Every class trains Reborn ranks from it (A06/G03). Its cached rank (1) and our rank (0) differ, and so do faction
     (31/35) and npcflag (3/48).
   - The other big gaps between Questie points and our spawns:
     - Elder Guardian Spirit 161792: 30 points (Sinister Lair)
     - Uneasy Citizen 30719: 12 (Valley of Trials)
     - Fallen Aspirant 161782: 7
     - Grimtotem Marauder/Patrol 161809/161810: 11 (Camp Narache)
   - Rows: `P19-creatures.tsv` kind `no_spawn_50yd`.
3. **29 quest objective targets have no spawn, no SAI summon and no KillCredit source.**
   - 17 of them are in starting zones (Northshire, Coldridge, Shadowglen, Valley of Trials, Red Cloud Mesa, Tirisfal, Elwynn). Examples:
     - "The Nature of Freedom" 254064: 4 targets
     - "Worm-Eaten Apple" 1660058
     - "Slimy Solution" 17003
   - Most are `[KC]` credit markers that a spell, area trigger or C++ script may grant, so treat every row as
     *verify in game*, not as a confirmed break.
   - Rows: `P19-quests-objectives.tsv`.
4. **The dungeon-finder reward quests are missing (148).**
   - "Classic Random 15-25 (1st/Nth) [Deadmines]", "… 56-60 [Scholomance]", "Classic Battleground 10-20 (Win/Loss)", and others.
   - Two Heroic/Mythic random quests exist but have no giver.
   - These carried live's LFG completion rewards (D-021 moved the XP onto bosses; the reward quests stayed).
5. **The Bronzebeard Hero's Call Board pool is incomplete.**
   - 32 open-world call-board quests (−380, mostly "Wanted: …" for Winterspring, EPL, Silithus and Un'Goro) and 7 City Siege
     quests are missing.
   - 29 present call-board quests and 20 profession call-board quests (−382) differ.
   - 15 profession quests have no offer path in the DB.
   - This is the endgame daily loop (C01 gap 1). Batch 10 already added part of the pool.
6. **Kill-credit and identity drift on creatures that quests use.**
   - KillCredit1/2 differ in 782 rows (525 + 257). Where live set KillCredit and we have 0, a kill does not count for the quest.
   - Rank differs on 327 (e.g. 142 rares rank 2 live vs 4 ours) and type on 463 (many moved to type 12).
   - Rows: `P19-creatures.tsv` kind `differs`.
7. **123 Worldforged pickups are not where Bronzebeard had them** (C02 gap 1). Another 3 pins are Outland and gated. Rows: `P19-pins.tsv`.
8. **2,726 cached creatures have no template.**
   - 313 were seen only on Bronzebeard, mostly raid-difficulty and world-boss variants (BWL/Atal'zul "(1)/(2)/(3)", Kaldros, C05).
   - 2,413 are shared Ascension content the CoA package lacks: 484 elites, rares and bosses, and 1,929 normal.
   - 2,282 gameobjects are missing: 430 chests, 348 functional objects, 1,504 doodads.
   - The cache gives only identity, so levels, factions and AI need a second source (CoA export #9, as a secondary only).
9. **Quest text, level and reward drift on present quests.**
   - 591 quests have a real difference: level 316, flags 148, text 103, objectives 98, reward items 60, chain 31.
   - Starting zones: Mulgore 5 level rows; Dun Morogh 4 flag/type rows + 3 text.
10. **Gossip.** 285 cached NPC greetings have no `npc_text` row, 21 differ, and 45 exist but no `gossip_menu` uses them. 7 page texts are missing.
11. **Maps with Bronzebeard content and 0 spawns.** These are already tracked in C05/E06/M05; they need code and content, and no source has their spawns.
    - Kaldros 884/891
    - Twin Peaks 726 and Temple of Kotmogu 998
12. **Item drift.**
    - Ascension items: 26,222. Bonding is BoP here and BoE/BoU on live for 7,598, mostly CoA-class collectibles such as
      Beastmaster's/Sigil/Blood Soaked Vellum.
    - Stock items: 2,092 (display/ilvl/stats).
    - Reborn items: 699.
    - Prices: 4.9k.
    - Low player impact until the item is obtainable on Bronzebeard.
13. **Reputation amounts.** On 770 quests live sent no reputation override, so the tier value applied. Ours keeps the ACDB override,
    e.g. 100 rep where live gave 250. The only field that differs on those quests is the reputation amount.

## Proposed fix batches (one agent each)

| Batch | Scope (rows) | Type |
|---|---|---|
| Q0 | Custom start/low-level quest gaps: 3 missing Questie quests (254005, 254014, 254015) and their NPCs; Vaults of the Inquisition 1660081/1660088 giver+ender; Pale Reach 175206 giver; 162815; the 25 Questie giver/ender mismatches | SQL-only (giver identity from Questie/cache) |
| Q1 | Zone quests level 1-20: 173 to fix + 23 missing, plus the 17 start-zone objective targets (verify in game) | SQL-only |
| Q2 | Zone quests level 21-40: 109 to fix + 33 missing | SQL-only |
| Q3 | Zone quests level 41-60: 180 to fix + 17 missing | SQL-only |
| Q4 | Hero's Call Board pool: 32 missing (−380) + 29 differing, profession board 20 differing + 15 without an offer path, City Siege 7 missing + 2, High-Risk 1; plus the 6-per-day / 7-stack rule | SQL + code (board offer/rotation, mod-hero-call-board) |
| Q5 | Dungeon-finder reward quests: 148 missing + 2 differing + 2 without giver | SQL + code (LFG completion hook) |
| Q6 | Path to Ascension (52 differing + 7 missing) and class/profession/holiday sorts (42 differing + 31 missing) | SQL-only (check mod-path-to-ascension data) |
| Q7 | Reputation override alignment: 770 quests (live tier vs ACDB override). Needs an owner decision | SQL-only |
| N1 | NPC spawns from Questie: 102 points on 22 NPCs (Beginner's Book ×26, Elder Guardian Spirit ×30, …), 4 missing Questie NPCs, 29 objective credit targets to verify | SQL-only; Z from map height data |
| N2 | Creature identity drift: KillCredit 782, rank 327, type 463, family 219, name/subname 302, models 520, IconName 38 | SQL-only |
| N3 | Creature HealthModifier 895 / ManaModifier 740 (CoA retune vs live). Owner decision D-C03 | SQL-only |
| N4 | 313 Bronzebeard-only missing creatures: raid difficulty and world-boss variants (with C05/E02) | SQL + code (difficulty scripts) |
| N5 | 484 missing shared elites, rares and bosses, then 1,929 normal (split into N5a/N5b) | SQL-only; secondary source needed for level/faction |
| N6 | Gossip and page text: 285 npc_text missing, 21 differing, 45 unreferenced; 7 + 1 page texts | SQL-only |
| G1 | 778 missing functional GO templates (430 chests, doors, buttons, quest objects) + 3 Questie objects without spawns (32 points) + the real Questie objects among the 47 (Lost Pages I-IV, Purified relics, Melon/Pumpkin/apple, Ouru'Gai Crystal) | SQL-only |
| G2 | 1,504 missing doodads (type 5). Low impact | SQL-only |
| G3 | GO field drift: 3,243 (castBarCaption 1,428, Data2 1,417, displayId 218, loot/Data1 118, type 32) | SQL-only |
| I1 | 141 missing items, 2,092 stock-item drift, 699 Reborn-range drift | SQL-only |
| I2 | 26,222 Ascension-item drift: first restrict to items obtainable on Bronzebeard (loot, vendor, quest reward, Worldforged), then bonding / stats+spells / prices | SQL-only (split after triage) |
| P1 | 123 Worldforged pins without a matching spawn (C02 fix plan 1) | SQL-only; Z from map height data |
| M1 | Maps with Bronzebeard content and no spawns: Kaldros 884/891 (C05), Twin Peaks 726 / Kotmogu 998 (E06); Karazhan Crypts 1807 needs an owner decision. Tracked in those audits | code + content (no spawn source) |

Every batch states its source per value (`.agents/rules/general.md`: community snapshot, date, owner approval) and
re-runs `tools/parity.py` to show its rows gone.

## Files

| File | Rows | Kinds |
|---|---:|---|
| `P19-quests.tsv` | 3,594 | missing, differs (`cache_field->db_field`), giver_/ender_ none/unspawned (`_scripted?` = a smart_script, C++ literal, RewardNextQuest chain, stock-ACDB or Path to Ascension explains it), giver_differs (Questie), coa_only_candidate, phase_gated, classic_gated, na_gated |
| `P19-quests-objectives.tsv` | 29 | objective_target_unspawned |
| `P19-creatures.tsv` | 8,711 | missing, differs, `questie:*` differs, no_spawn_50yd, coa_only_candidate, *_gated |
| `P19-gameobjects.tsv` | 6,675 | the same kinds for gameobjects |
| `P19-items.tsv` | 47,434 | missing, differs (stats/damage/spells are compared as sets); `zone` column = bucket stock/reborn/ascension |
| `P19-gossip-pagetext.tsv` | 385 | npc_text / page_text missing, differs, unreferenced |
| `P19-pins.tsv` | 153 | no_spawn_40yd, *_gated (Worldforged only; scroll pins are summarised above) |
| `P19-areas.tsv` | 9 | zone_no_spawns, map_no_spawns, map_known_bb_content |

Columns: `id kind field cache_value db_value scope zone level name source_file source_row`.
- `source_row` is the line number in the decompressed cache TSV (header = 1) or in the Questie Lua file.
- Long text appears only as `sha1:<10 hex>|<first 60 chars>`.
