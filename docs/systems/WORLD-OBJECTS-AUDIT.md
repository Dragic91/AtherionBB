# World objects audit (2026-11-18)

Owner: "everything in game fully perfect, no placeholders, nothing that does not work, nothing without a purpose".
Goal: every gameobject an Atherion player can see or use on the Classic maps works and has a purpose. Object names
(PLACEHOLDER-AUDIT.md), vendors (VENDOR-AUDIT.md) and mailboxes (NPC-SERVICES-AUDIT.md) were audited before and are
not repeated.

Core branch `bb/world-objects` (worktree `E:\Bronzebeard\wt\core-objects`, base `bronzebeard/main` 06759727a), commit
`3569b90ea`. SQL in `data/sql/updates/pending_db_world/`:
- `rev_20261205_01_bb_world_objects_mystic_scroll_chests.sql`
- `rev_20261205_02_bb_world_objects_uther_statue.sql`
- `rev_20261205_03_bb_world_objects_transports.sql`
- `rev_20261205_04_bb_world_objects_coa_class_objects.sql`
- `rev_20261205_05_bb_world_objects_unloadable_props.sql`

Scenarios: `apps/coa-gameplay-test/scenarios/bb-object-mystic-scroll-chests.json`,
`bb-object-quest-target-and-transports.json`, `bb-object-coa-class-objects.json`. `run.py validate` and
`catalog.py --check` pass. `codestyle-sql.py` passes, and all 19 statements pass `EXPLAIN` against `bb_world`.
**Not applied, built or run**: the release gate owned the machine. `verify_all.py` and the gameplay stage are pending.

## Method

I read the live `bb_world` (SELECT only, exported to TSV) and the server DataDir DBCs (`~/bb-runtime/run/data/dbc`:
GameObjectDisplayInfo, Lock, LockType, Spell, TaxiPath, TaxiPathNode, Map, AreaTable, MysticEnchant). I also used the
boot log `Errors.log` of 2026-11-17 18:38.

**Reachable** means all of the following:
- The spawn is in phase 1.
- It is not tied only to game event 17, 31, 130, 194 or 195.
- It is on one of these maps:
  - 0, 1, 90, 230, 369, 429, the Classic transport maps 582-593, and 647 (as briefed);
  - **also** the stock Classic dungeons, raids and battlegrounds: 30, 33, 34, 36, 43, 47, 48, 70, 109, 129, 189, 209,
    229, 249, 289, 309, 329, 349, 389, 409, 469, 489, 509, 529 and 531. A level-60 realm reaches them, and the brief's
    list looks copied from an earlier audit;
  - **not** 585. Map.dbc names it Sunwell5ManFix (Magisters' Terrace, expansion 1), not a boat.
  - Not covered: Naxxramas 533 (Map.dbc expansion 2, entrance on 571) and the Ascension maps 880-891 and 936-941.

That gives 51,855 spawns of 9,963 templates.

**Sources, in order:**
1. The DB, the DBCs and the code.
2. The live Bronzebeard WDB gameobject cache (`hertigservices/ascension-data`, mode `warcraft-reborn`). Its Data0-23
   are what live sent.
3. The CoA export of 2026-09-13 (`gameobject_loot`), as a secondary source.
4. The LootCollector pins.
5. INFERRED, where no source exists.

## Counts per check

| Check | Checked | Confirmed defects | Fixed | Works / left |
|---|---|---|---|---|
| Chests, herbs, ore, treasure (type 3) | 26,282 spawns, 2,434 templates | 9 Worldforged pickups with no loot (8 missing tables, 1 lootId 0); 2 of them consumable against the module rule | 9 + 2 | 18 stock lootless chests whose lootId is 0 on live too (see below) |
| Fishing pools (type 25) | 871 spawns, 23 templates | none: every loot table exists and is non-empty | – | – |
| Lock / skill reachable | every lock of types 0/1/2/3/6/10/25 | none: no missing Lock.dbc row. Skill maxima are Herbalism 300, Mining 255, Lockpicking 250, Woodcutting 275 | – | 82 key items. Every key without a loot source is a quest reward, vendor item, quest start item or crafted (Refine Fatty Blubber 1979722, Refine Scarlet Human Flesh 1979726) |
| Respawn | all type 3/25 | none | – | 1,938 spawns at 0 are the 1,663 Worldforged pickups (by design) plus persistent quest chests. 109 spawns over a day are instance nodes (ZG, BRD, MC, Maraudon, DM) and match stock. 19 negative spawns are script-spawned |
| Display missing from GameObjectDisplayInfo.dbc | every reachable spawn | Uther's Statue displayId 0 (not loaded, quest 9444 blocked). 34 Cataclysm props with no client display (never loaded) | 1 + 34 removed | 64 spell foci (type 8) with display 0, invisible by design and loaded |
| Doors / buttons with no purpose | 267 doors, 423 buttons | none proven | – | 53 buttons with no script or linked trap: UBRS/BRD/Uldaman/Maraudon runes, braziers and holograms driven by instance scripts, stock event props, and Harpy Totem 3350803 (custom, live cache has it) |
| Quest goobers (type 10) | 1,432 spawns | none new | – | 20 have quests unavailable on Atherion and 23 have events with no `event_scripts` row (stock, or C++/SmartAI). 44 have no data purpose (stock Lunar Festival fireworks and kegs, Shaman Shrines, instance objects). Fel Commutation Portal 8000053 works in C++ (`AscensionFelCommutation`, enabled in `coa.overrides.conf`) |
| Quest chests (type 3, quest-only loot) | all | CoA class objects (below) | event-gated | 9 stock props with quests unavailable here (TBC/WotLK levels, Blood elf paladin chain, no starter). Without the quest the client cannot use them |
| Quest givers (type 2) | 447 spawns | 4 Ritual Circles + Hidden Statue for CoA class quests | event-gated | 17 with no quests: stock has none either, and 16 carry `GO_FLAG_INTERACT_COND` |
| Spellcasters (type 22) | 11 spawns | none | – | All spells exist. The Hellfire "Portal to Blasted Lands" 195141/195142 is retargeted to the Dark Portal (`spell_target_position` 65728/65729), so it works |
| Summoning rituals (type 18) | 3 spawned + 14 spell-summoned templates (Ritual of Summoning, Souls, Refreshment, Doom, meeting-stone summon) | none: every spell exists | – | – |
| Meeting stones (type 23) | 25 | none: every area exists | – | Karazhan 184463 / Caverns of Time 182560 still summon to their stones |
| Transports | 21 continent transports | Sister Mercy loads the Zephyr's crew. 5 transports cross into Outland/Northrend and drop expansion-0 passengers | 1 + 5 removed | The 8 Classic boats/zeppelins and the Zephyr dock at their Classic docks (TaxiPathNode stops). 7 Northrend-only transports run on 571, unreachable |
| Pools | 9,542 pool_template | none: 0 empty pools, 0 effectively empty, 0 orphan pool_gameobject rows, 0 pools spread over two maps | – | 3 Pale Reach ore pools with max_limit > members (all members spawn) |

## Fixes

| Id | Object | Before → after | Source |
|---|---|---|---|
| 90642 | Maquel's Fallen Water Pouch (Deathknell, Worldforged) | no loot table → Maquell's Fresh Water Pouch 969161, 100% | CoA export `gameobject_loot` 90642 → 969161. Siblings 90640/90648 hold their own pouch at 100% |
| 101911 | Drowned Adventurer (Lordamere Lake, Worldforged) | lootId 0 → 101911, Mystic Scroll: Divine Reprieve 201569 | Live cache Data1 = 101911. The pickup module's Redridge notes match a LootCollector pin at 3.1 yd. 201569 is the Bronzebeard catalog scroll (MysticEnchant.dbc spell 1180910, live realm flag) and is in the BB tracker |
| 90044, 93002, 101912, 101914, 518367, 835958, 1344096 | Mysterious Orb, Black Powder Barrel, Ancient Priest Tome, Cold Crystal, Volatile Lava, Sorcerer's Cache, Incendiary Ammo Cache (Worldforged Mystic Scroll chests) | no loot table (sparkled, opened empty) → Unidentified Mystic Scroll 97866, 100% | **INFERRED**: the module notes say no source names their item. 97866 is the realm's generic scroll (B01 random drops) |
| 90044, 1344096 | Mysterious Orb, Incendiary Ammo Cache | chest.consumable 1 → 0 | `WorldforgedPickups.cpp` relies on consumable 0. The core logged "despawnable at action" for both |
| 181653 | Uther's Statue (Uther's Tomb) | displayId 0 → 980926 (invisible_cube) | `rev_20261103_20_coa_uther_statue_crash` zeroed it to avoid a client crash. The core then refuses to load the goober, so quest 9444 (spell 30098 targets it by condition) cannot complete. 980926 is the invisible display the realm's own hidden objects use. The tomb WMO still shows the statue |
| 70 | Sister Mercy (Scadeald loop, path 1984) | Data6 647 → 0 | Code: `LoadStaticPassengers` loads every map-647 spawn, so the Zephyr's 12 crew spawned a second time on this boat. The cached 647 is the Zephyr's map. **INFERRED** value 0 (no crew of its own) |
| transports 9, 10, 11, 12, 17 | Elune's Blessing (Auberdine-Azuremyst), Northspear (Menethil-Valgarde), Cloudkisser (UC-Vengeance Landing), The Mighty Wind (Org-Warsong Hold), The Kraken (SW-Valiance Keep) | removed | D-022/A10: an expansion-0 session is refused at the map switch (`Player::TeleportTo`). `DelayedTeleportTransport` then erases the passenger, who is left at sea or in mid-air. Original rows are kept in the SQL comment for Stage 2 |
| 23 templates, guids 7912100-7912621 | Ritual Circles, Training Wand, Eye of the Beholder, Lost Pendant, Scrap Metal, Skull of Kaz/L'ok, Hidden Statue | always spawned → game event 195 | They serve only quests 200021-200168 (CoA classes). AscensionFreepick starts 195 only on a CoA realm, so CoA realms keep them |
| guids 151244-151255, 151888, 151830-151833, 151857-151859, 151874-151887 | Hazard Light Red 02, Gnome Table (Gnomeregan), Sen'jin bat roost / troll books / pennants (event 61) | removed, with their 21 `game_event_gameobject` rows | Displays 8721/9366/9392/9420/9423/9450/9451 are not in the client DBC, and the core never loaded them (55 boot ERROR lines) |

## Left alone, and why

| What | Why |
|---|---|
| 18 stock chests with lootId 0 (Buccaneer's Strongbox 123330-3, Practice Lockbox, Shellfish Trap, Tool Bucket, Dark Cleric Salem's Chest, Stratholme Supply Crates, Warpwood Pods, Open To Pass Your Rite) | The live cache has the same Data1 = 0. They are lockpicking practice, linked traps, SmartAI or quest-credit objects |
| CoA decor statues 9301105/9301204/9301302/9301355 (type 5) | Not interactive. Decoration only |
| Quest-only props for quests not available here: Charred Bone Fragment 181963, Dusty Journal 194340, Silithid Egg 195037 (24), Crate of Ingots 182011, Basin of Holy Water 182063, Venture Co. Strongbox 105176, Whipweed 180216, Crown Chemical Co. Supplies 201778 (event 8), Stolen Books 83763 | Without the quest the client cannot use them. Stolen Books belongs to quest 1598 The Stolen Tome, which has no starter here (quest audit) |
| Portal to Undercity 193955 (Stormwind throne hall) | It works (`spell_scripts` teleport to Tirisfal). It is WotLK content that the CoA Stormwind rebuild placed on purpose. Owner question |
| Gravestone 254684 (quest 254069) | Its options exist (menu 60071) but `gossip_menu` 60071 has no text row, so it shows the default greeting. No source for the text |
| Call boards 402000/402001/1804480 | Gossip menus 12399/30148 have no text row. `native_ascension_callboard` drives them |
| Northrend-only transports 13-16, 18, 19 | They run on 571, which no Atherion session reaches. Stage 2 |
| Ruby Sanctum dragon eggs (map 724, 5 spawns, invalid display) | Outside scope (TBC/WotLK map) |
| Yak Dung 2300811 (SmartAI with no rows) | Not spawned |
| Buttons and goobers whose `event_scripts` row is missing (stock ids) | Same in upstream AzerothCore. Most are handled by instance scripts or SmartAI `GO_EVENT_INFORM`. Uncertain, not changed |

**Observation (not changed):** none of the Hellfire portals, nor Uther's Statue, is in the live gameobject cache, so
live Bronzebeard may not have spawned them.

## In-game checks (owner)

1. Deathknell (Undead start): open Maquel's Fallen Water Pouch by the starting NPCs → Maquell's Fresh Water Pouch.
2. Silverpine, Lordamere Lake shore (696, 995): Drowned Adventurer → Mystic Scroll: Divine Reprieve. Ambermill:
   Ancient Priest Tome / Cold Crystal / Sorcerer's Cache → Unidentified Mystic Scroll. Each pickup stops sparkling
   for that character only.
3. Searing Gorge: Mysterious Orb and Incendiary Ammo Cache stay visible to a second character after the first one
   loots them.
4. Western Plaguelands, Uther's Tomb, Horde level 55+: quest 9444 Defiling Uther's Tomb. Use the Corrupted Mark
   inside the tomb → credit. No client crash.
5. Stormwind Harbor, Menethil, Undercity and Orgrimmar towers, Auberdine: no ship or zeppelin to Northrend or
   Azuremyst. The Classic boats and zeppelins still run.
6. Scadeald: Sister Mercy loops with no zeppelin crew on board. The Orgrimmar-Thunder Bluff Zephyr still has its crew.
7. Northshire / Valley of Trials: no Ritual Circle or Scrap Metal for the CoA classes.
8. Gnomeregan entrance (Dun Morogh) and Sen'jin Village: nothing visibly missing. These props were never drawn.

## Overnight decision (2026-11-18)
- The WotLK "Portal to Undercity" in Stormwind stays (it works; the CoA rebuild placed it on purpose).
