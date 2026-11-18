# Creature integrity audit (2026-11-18)

Owner: "everything in game fully perfect, no placeholders, nothing that does not work, nothing without a purpose".
Goal: every creature an Atherion player can meet on the Classic maps is correct and has a purpose. Vendors, placeholder
text, NPC services, world objects, items and quest completion were audited before (VENDOR-, PLACEHOLDER-,
NPC-SERVICES-, WORLD-OBJECTS-, ITEM-INTEGRITY-, QUEST-COMPLETION-AUDIT.md) and are not repeated. Creature models were
already clean (PLACEHOLDER-AUDIT.md) and were skipped.

Core branch `bb/creature-integrity` (worktree `E:\Bronzebeard\wt\core-creatures`, base `bronzebeard/main` 06759727a),
commit `2b27686cf`. SQL in `data/sql/updates/pending_db_world/`:
- `rev_20261206_01_bb_creature_pet_template_spawns.sql`
- `rev_20261206_02_bb_creature_duplicate_spawns.sql`
- `rev_20261206_03_bb_creature_patrolling_elemental.sql`
- `rev_20261206_04_bb_creature_missing_loot.sql`
- `rev_20261206_05_bb_creature_template_and_movement.sql`

Scenarios: `apps/coa-gameplay-test/scenarios/bb-creature-duplicate-spawns.json`, `bb-creature-patrol-loot-level.json`.
`run.py validate` and `catalog.py --check` (4,805 scenarios) pass. `codestyle-sql.py` passes. All 20 statements pass
`EXPLAIN` against `bb_world`.
**Not applied, built or run.** A release gate owned the machine, so `verify_all.py` and the gameplay stage are still
pending.

## Method

I read the live `bb_world` (SELECT only, exported to TSV), the server DataDir DBCs (FactionTemplate, Faction, ChrRaces,
Spell, AreaTable, MapDifficulty) and the `maps/000*`/`001*` terrain files. From the terrain files I got the area and
ground height for each spawn, because `creature.zoneId`/`areaId` are 0 for 95 % of rows. I also used the boot log
`Errors.log` of 2026-11-17 18:38.

**Reachable** means all of the following:
- The spawn is in phase 1.
- It is not tied only to game event 17, 31, 130, 194 or 195.
- It is on map 0, 1, 30, 33-48, 70, 90, 109, 129, 189, 209, 229, 230, 249, 289, 309, 329, 349, 369, 389, 409, 429, 469,
  489, 509, 529, 531, 582-584, 586-593 or 647. Map 585 is left out: it is Magisters' Terrace, as in WORLD-OBJECTS-AUDIT.md.

That gives **73,631 spawns of 9,167 templates**.

**Hostility** follows `Unit::GetFactionReactionTo` for the 8 Classic races:
- If the creature's faction has reputation, its reaction is the race's starting reputation. At war caps it at neutral.
- Otherwise its reaction comes from the FactionTemplate enemy and friend lists and masks.

**Sources, in order:**
1. The DB, the DBCs, the terrain files and the code.
2. Stock AzerothCore `data/sql/base/db_world`.
3. The live Bronzebeard WDB creature cache (`hertigservices/ascension-data`, mode `warcraft-reborn`).
4. The Bronzebeard mystic-enchants tracker.
5. The CoA export of 2026-09-13 (`creature`, `creature_loot`, `creature_spawn`), as a secondary source.
6. INFERRED, where no source exists.

I checked every change against the SQL that is pending but not yet applied. That is main's `rev_20261130_20/21/22` and
`rev_20261201_10/11/12`, plus the branches `bb/npc-services`, `bb/world-objects`, `bb/item-integrity` and
`bb/quest-completion`. No change here overlaps them. The call-board quest drops (`rev_20261130_22`) already cover the
~150 "cache quest item not in loot" hits of the Hero's Call Board quests.

## Counts per check

| Check | Checked | Confirmed defects | Fixed | Works / left |
|---|---|---|---|---|
| Hostile creatures in capitals/towns next to friendly NPCs | Every attackable spawn on 0/1 hostile to a team, within 30 yd of 2+ service NPCs or guards of that team only, or inside its capital | 3 (the spawned pet templates below, found by the loot check) | 3 | 7 stock hits: Sewer Beasts in the Stormwind canals, Prairie Wolf Alpha/Flatland Prowler at the base of Thunder Bluff, a Young Black Bear outside Kharanos, Befouled Water Elemental and Darkshore Thresher near camps. Frostmane Raiders around Guard Captain Erdruin (Ealdfrost) are the target of his quest 175147, and Erdruin and Haldji are immune to NPCs (unit_flags 768), so this is a camp under siege |
| Level 0 / min > max | all reachable templates | none | – | – |
| Level far from its area (> 15 from the area median of hostile normal mobs) | maps 0/1 | Ealdfrost Fox 164085 | 1 | ~140 hits are faction guards and town NPCs, stock mobs whose area the Ascension terrain renamed (Frostmane whelps in "Ealdfrost Range", Muck Splash in "Thaurgrim's Wound"), and Grimepit Troggs 20-21 in a Coldridge cave (their quests 175015/175017 are level 20). Boat crews at 75, Lord Kazzak 73, and the event bosses Apothecary Hummel 82 (event 8) and Coren Direbrew 80 (event 24) are stock: owner question |
| Loot table referenced but missing | all reachable | none | – | – |
| Attackable, no loot, the live cache lists quest items | all reachable | none new. Friendly NPCs (innkeepers, Simone/Franklin/Nelson, which transform into the dropping entry) and gossip/SAI givers | – | Uneasy Citizen and the elementals are immune to PCs (uf 0x300) and credit through SAI |
| Attackable, no loot, the CoA export shows loot | 83 templates | 4 (2 mystic scroll rares, 2 Mirefin murlocs) | 4 | Lord/leader NPCs with only PvP world-drop observations. Bloodforged-only rows (CoA). 1-row observations that conflict with the tracker zone (Lonely Lion, Zum Zum, Razormane Firecaller: see below) |
| AIName/ScriptName that does not exist | 10,642 SmartAI/AI names. The boot log has no "assigned in the database, but has no code" line | 3 SmartAI without rows (Bruegal Ironknuckle 1720, Panzor 8923, Ulfgar Kazadbrew 165632) | 3 | Invisible Stalker 15214/23033/25171: stock has them as SmartAI without rows too (script targets) |
| SmartAI calling missing spells | cast/aura actions and spell events of reachable creatures and their action lists, against Spell.dbc + `spell_dbc` (213,469 ids). Addon auras too | none (no "non-existent Spell" boot line either) | – | – |
| Waypoints | `creature_addon`/`creature_template_addon` paths, MovementType 2, SAI WP_START paths | 4 Northshire Peasants with MovementType 2 and no path; 3 addon paths that do not exist | 7 | 11 War Effort spawns (event 22) are MovementType 2 without path, as in stock |
| Identical spawns within 1 yd | 158 groups | 12 groups with non-stock spawns (7 Mythic doubles, 3 Dune Smashers, 2 frog groups) | 12 | 146 stock groups: ZG bat packs, AQ wasps/Qiraji Slayer packs, Witch Lights, Magram Bonepaws |
| One NPC spawned per sighting (P19-N5r "exiles position", 159 spawns of 49 entries) | entries with 3+ spawns | Aga Stonehoof ×4, Laya Misthoof ×4, Greater Bristleback Shaman ×4 (rare elite), Patrolling Elemental ×44 | 4 | see Left alone |
| Under the ground | 63,500 spawns on 0/1: z more than 8 yd under the terrain, not in a terrain hole, with no deep neighbours | none proven | – | 33 candidates: caves and hives (Searing Gorge, Silithus, Un'Goro), Kaldros Depthbreaker on the sea floor (P19.M1), and "Live capture" Ascension underground halls (Patriarch Tharion, Ealdmaine Ealdir, Techla'Tu's hall) |
| Immune/unkillable quest kill targets | objectives of quests with a reachable starter | none | – | 126 objectives aim at immune NPCs. All are talk, gossip, spell, areatrigger or SAI credits (e.g. 175203 through areatrigger SAI 6176). QUEST-COMPLETION-AUDIT.md already traced completion |

## Fixes

| Creature | Problem | Fix | Source |
|---|---|---|---|
| Tamed Darkhound 801548, Tamed Plainstrider 802956, Tamed Prairie Dog 802959, Tamed Elder Boar 803100 (spawns 12330153-56) | Hunter-pet templates (entry = 800000 + Cursed Darkhound 1548 / Adult Plainstrider 2956 / Prairie Stalker 2959 / Elder Mottled Boar 3100, whose loot holds the matching Beastmaster's Whistle). P19-N5r spawned them from sightings of players' pets at the Undercity entrance, on Thunder Bluff and at the Orgrimmar gate. Three were level 30 and hostile to everyone (factions 38/14) | spawns deleted | ID pattern + DB whistle loot. Deletion INFERRED |
| The Unforgiven 10516, Spirestone Warlord ×2, Ogre Magus, Reaver, Mystic, Xot'hot the Burning 10263 (Strat/LBRS) | spawnMask 7 copies at exactly the spot of their spawnMask-4 Mythic twins, so there were two in Mythic (difficulty 2 exists, MapDifficulty.dbc 53/73) | spawnMask 7 → 3 | DB + MapDifficulty.dbc |
| Raging Dune Smasher 5470 | 9999700-02 repeat 9975043-45 to the yard | duplicates deleted | DB (two imports of the same db.exil.es rows) |
| Frog 13321 | 9950577, 9950583/84 within 1 yd of 9950576/82 | duplicates deleted | DB |
| Aga Stonehoof 299700, Laya Misthoof 332200, Greater Bristleback Shaman 201332 | 4 spawns each on the corners of one 0.1 % map square (one NPC seen 4 times). The vendor-stock SQL in main makes Aga/Laya vendors, which would have stood 4 times | first spawn kept, 3 each deleted | export `creature_spawn` precision |
| Patrolling Elemental 554341 "Jaina's Guardian" (elite 36) | 44 spawns lined up along the Theramore-Witch Hill road (one patrol's sightings) | 1 spawn (12330082) with a 56-point path through the sightings and back (path 123300820) | positions: export. Path INFERRED |
| Patrolling Elemental 554341, Cracklewise the Eccentric 764705 | lootid 0, so the scroll they exist to drop never dropped | loot Mystic Scroll: Frost Mastery 1013873 / Eccentric Elementalist 200889 at 100 % | export `creature_loot` (100 %). The Bronzebeard tracker lists these enchants in Dustwallow Marsh and the Badlands |
| Patient Mirefin Murloc 994359, Patient Mirefin Coastrunner 994362 | hostile humanoids, lootid 0 | Mirefin Head 5847 50 %, quest-only (as on the stock Mirefins, quest 1177) | export `creature_loot` |
| Ealdfrost Fox 164085 | level 1, hostile, in a level 21-23 area. Its loot is level-21 greens plus the quest item of 175339 (level 25, from 22) | level 22-23 | INFERRED (Tilted Yak 164249 on the same slopes) |
| Bruegal Ironknuckle 1720, Panzor the Invincible 8923, Ulfgar Kazadbrew 165632 | AIName SmartAI with no rows (a boot error every start). CoA deliberately removed all 26 stock rare-despawn rows, the only rows these two had | AIName '' | DB + stock base |
| Northshire Peasant 11260 (80119, 80127, 80145, 80262) | MovementType 2, no path (boot error). The CoA addon sets path 0 and work emote 234 | MovementType 0 (no behaviour change) | DB |
| Swiftmane 20433, Kodo Matriarch 26213, Antonio Perelli 81181 | `creature_addon.path_id` points to a path that does not exist (stock too) | path_id 0. Swiftmane and Antonio move by SmartAI | DB + stock base |

## Left alone, and why

- **Razormane Firecaller 775135 ×17, Hederine Lieutenant 100500 ×19, Blackhand Warlord 254892 ×11, Gorilla Poacher
  254742 ×8 (P19-N5r sightings).** These may be several real NPCs or one patrol. The names do not say which, and no
  source gives a count. Uncertain.
  - Razormane Firecaller's export loot (Mystic Scroll: Fire Fire Fireball 100 %) fits the tracker (Barrens, Horde). But
    17 elites each dropping the scroll at 100 % is doubtful, so no loot was added.
- **Lonely Lion 764880 (Barrens) and Zum Zum 523276 (Burning Steppes).** The export shows a Lone Wolf / Chaos
  Manifesting scroll. The tracker places those enchants in Elwynn/Silverpine and Felwood. Uncertain, no loot added.
- **Patient Mirefin Murloc/Coastrunner (2 + 3 spawns on a 3.5-yd grid).** This may be a group. Spawns kept.
- **Gorilla Poachers and other lootless P19 templates.** Their only export loot is generic greens or CoA Bloodforged
  items.
- **Invisible Stalkers with SmartAI and no rows.** Stock has them that way, and other scripts target them.
- **War Effort spawns (event 22) with MovementType 2 and no path.** Stock has them that way.
- **Event bosses Apothecary Hummel (82) and Coren Direbrew (80), boat crews at 75.** These are stock WotLK levels on a
  level-60 realm: an owner question.
- **Under-ground candidates.** These are caves, hives and Ascension halls. Without a vmap check none is proven.
- **Stock exact-duplicate packs (146 groups).** These are stock data. The packs spread through formations or random
  movement.
- **Ealdfrost Goat 164424 (level 1, neutral, ambient).** It has no loot and no quest, so it is ambient wildlife.

## In-game checks

1. Thunder Bluff Hunter's Rise (about -1344, 198) and the Undercity/Orgrimmar entrances: no "Tamed …" beast.
2. Ashenvale, Aga Stonehoof (2343, -2506); Stonetalon, Laya Misthoof (990, 1006); Mulgore, Brambleblade Ravine: each
   NPC appears once (no stacked nameplates).
3. Dustwallow road Theramore → Witch Hill: one Patrolling Elemental walks the road and back. Killing it drops Mystic
   Scroll: Frost Mastery.
4. Badlands, the Dustbowl: Cracklewise the Eccentric drops Mystic Scroll: Eccentric Elementalist.
5. Pale Reach, Tilted Cliffs: Ealdfrost Fox is level 22-23. With quest 175339 it drops Flawless Ealdfrost Fox Pelt.
6. Dustwallow, Dreadmurk Shore: with quest 1177 Hungry!, the Patient Mirefins drop Mirefin Head.
7. Stratholme / LBRS on Mythic: one The Unforgiven, and one each of the Spirestone pack and Xot'hot.
8. Boot log: the "SmartAI enabled but no SmartAI entries" lines for 1720/8923/165632 and the four "WAYPOINT_MOTION_TYPE
   but no path" lines are gone.
