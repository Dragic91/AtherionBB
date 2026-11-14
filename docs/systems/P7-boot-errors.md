# P7.3 — First-boot error triage

The first boot of the Bronzebeard worldserver (core `bronzebeard/main` = `4c4549305`, log
`/home/bronzebeard/bb-runtime/run/logs/world.out`, 2026-11-11 19:10) reached `World Initialized` in 27 s. It logged
**22,184 ERROR lines in 135 patterns** and **708 WARN lines in 45 patterns**. This document classifies every ERROR pattern and
every WARN pattern with more than 5 lines. Nothing was changed: the work used read-only SELECTs, the server DBCs
(`run/data/dbc`), a stock 3.3.5a `Spell.dbc`/`Achievement_Criteria.dbc` taken from the client's Blizzard
`enUS/patch-enUS-3.MPQ` (49,839 spell records, kept in WSL `/tmp/p73/stock`, never committed), and source reads.

Grouped pattern list: `docs/evidence/P7.3-error-patterns.txt` (top 70). This document covers all 135. Pattern numbers (`#`)
below are the rank in the full list (`errgroup.py world.out 200`).

**Classes**
- **UPSTREAM**: stock AzerothCore logs this with stock data too.
- **COA-DATA**: caused by the CoA world package, CoA migrations or the Ascension client DBCs. Harmless for Bronzebeard, or
  it hits content Bronzebeard does not use.
- **BB-RELEVANT**: affects a Bronzebeard system (inventory row given), or could give wrong gameplay.
- **HARMLESS**: by-design log noise, cosmetic only.

## Key finding for every "stock spell ID" error

On a Warcraft Reborn realm the 9 classes use the **Reborn copies** (stock ID + 1,100,000), not the stock IDs
(`.agents/docs/systems/warcraft-reborn-spell-twins.md`). Ascension reshaped many stock records in its `Spell.dbc`. Example:
stock 633 Lay on Hands is `SPELL_EFFECT 136` on the server, 67 in Blizzard's DBC, and 67 again in Reborn 1100633. So
most errors that name a **stock** class spell ID (Lay on Hands, Seal of Righteousness, Nature's Guardian, Fingers of
Frost, Combustion, Righteous Defense, Frozen Power, Turn the Tables, spell_proc rows with `ProcFlags` 0, trainer rows,
spell_ranks rows) do **not** reach a Bronzebeard character. Each Reborn copy either keeps the stock layout or CoA binds
it explicitly. Evidence: `spell_script_names` has `-1100633 spell_pal_lay_on_hands`, `1120154 spell_pal_seal_of_righteousness`,
`-1130881 spell_sha_nature_guardian`, `1174396 spell_mage_fingers_of_frost`, `1128682 spell_mage_combustion_proc`,
`1131789 spell_ascension_reborn_righteous_defense`, `-1163373 spell_sha_frozen_power`, `1171761
spell_mage_deep_freeze_immunity_state`. None of these Reborn IDs appears in the log. The spell_proc stock rows (#25/#32/#87) also check out. I sampled 20 IDs
(1120, 6346, 7001, 8178, 16180, 16952, 21890, 23551, 27243, 31794, 36032, 44449, 45234, 64343, 324, 12966, 46910, 51123, 12536,
16870):
- For 18 of them the server's stock record has `ProcFlags` 0 or a reshaped value, while the Reborn copy keeps Blizzard's value.
  Example: 45234 Focused Will is 139944 in Blizzard's DBC, 0 on the server, and 139944 in Reborn 1145234.
- 31794 has no Reborn copy.
- Reborn Furious Attacks 1146910 keeps the reshaped value 20, so it still procs on auto-attacks (low, A05 warrior).
**The errors that matter for the 9 classes are the ones that name a Reborn ID (11xxxxx).** §2 lists them.

## Summary

Line counts per class (ERROR lines, 22,184 in total):

| Class | ERROR lines | Patterns (primary) | WARN lines (>5-line patterns) |
|---|---|---|---|
| BB-RELEVANT | 8,404 | 1 whole (#1) + parts of 5 (#2, #6, #21, #23, #36) + #128 | 0 |
| COA-DATA | 10,098 | 119 | 0 |
| HARMLESS | 3,672 | 10 (+ the by-design part of #2/#23) | 664 (4 patterns) |
| UPSTREAM | 10 | 4 | 0 |

### All ERROR patterns

| # | Pattern (short) | Count | Class | Inventory | Action |
|---|---|---|---|---|---|
| 1 | achievement criteria have no `achievement_criteria_data` | 8377 | **BB-RELEVANT** | E02, E03, F05 | §1: pending SQL, ZG pattern |
| 2 | AuraScript effect mismatch | 3327 | split: 3272 HARMLESS, **2 BB**, 53 COA-DATA | B01, A05 | §2 |
| 3 | wrong spawn mask, map 929 | 2047 | COA-DATA | — | none (CoA dev model gallery, see note) |
| 4 | Item wrong Subclass | 1914 | COA-DATA | — | none (core uses the DBC value) |
| 5 | Item wrong Material | 1112 | COA-DATA | — | none (core uses the DBC value) |
| 6 | No model data (`creature_model_info`) | 894 | split: 880 COA-DATA, **14 BB** | C01, C05 | §5 |
| 7 | Item set part without `item_set_names` | 836 | COA-DATA | — | none (locale name of the set only) |
| 8 | Item wrong display id | 601 | COA-DATA | — | none (core uses the DBC value = client) |
| 9 | difficulty entry has a different `family` | 298 | COA-DATA | E03 | none |
| 10 | criteria data for non-existing criteria | 272 | COA-DATA | — | none (rows ignored) |
| 11 | gossip option not found (class trainers) | 213 | COA-DATA | A06 | optional cleanup (see note) |
| 12 | "Not handled grouped condition" (same rows) | 213 | COA-DATA | A06 | as #11 |
| 13 | spell_proc wrong `HitMask` 32767 | 209 | HARMLESS | — | none: log only, the valid bits are kept |
| 14 | Item first page missing | 170 | COA-DATA | — | none (blank book page) |
| 15 | spelldifficulty_dbc unknown spell | 166 | COA-DATA | — | none (loaded as 0) |
| 16 | spell_proc `SpellTypeMask` unused | 134 | HARMLESS | — | none |
| 17 | item_set_names not in ItemSet.dbc | 116 | COA-DATA | — | none |
| 18 | condition needs area/cone/nearby target | 111 | COA-DATA | E02 (check) | note below |
| 19 | spell_loot_template missing for spell | 84 | COA-DATA | — | none |
| 20 | difficulty entry has `ScriptName` | 79 | COA-DATA | E02 | none (the base entry's script runs) |
| 21 | Script named … not assigned | 71 | split: 70 COA-DATA, **1 BB** | E02, A05 | §3 |
| 22 | SmartAI enabled, no SmartAI rows | 68 | COA-DATA | C05 (note) | note below |
| 23 | SpellScript effect mismatch | 55 | split: 24 HARMLESS, **8 BB**, 23 COA-DATA | A05 | §2 |
| 24 | invalid unit_class → warrior | 53 | COA-DATA | — | none |
| 25 | spell_proc no `ProcFlags` | 51 | COA-DATA | — | none on wcr (stock IDs; Reborn copies have the flags) |
| 26 | GO invalid displayId, not loaded | 39 | COA-DATA | — | none (Ruby Sanctum eggs, hazard lights) |
| 27 | Item wrong Area | 38 | COA-DATA | — | none |
| 28 | dungeon health override for unknown entry | 34 | COA-DATA | E03 | none (no such creature_template) |
| 29 | spell_proc DisableEffectsMask on non-aura | 32 | COA-DATA | — | none |
| 30 | reference_loot unused | 31 | COA-DATA | — | none |
| 31 | spell_group not first rank | 24 | COA-DATA | — | none |
| 32 | spell_proc `SpellPhaseMask` missing | 23 | COA-DATA | — | none on wcr (stock IDs only) |
| 33 | pool 970000 spans maps 0 and 1 | 23 | COA-DATA | F01 (low) | note below |
| 34 | game_event_gameobject GUID missing | 21 | COA-DATA | — | none |
| 35 | formation GroupAI 0 | 20 | COA-DATA | — | none |
| 36 | SpellRank.dbc chain skipped | 18 | split: 17 COA-DATA, **1 BB** | A06 | §4 |
| 37 | spell_proc HitMask unused | 18 | HARMLESS | — | none |
| 38 | creature_addon for missing GUID | 17 | COA-DATA | — | none |
| 39 | Item wrong Map | 16 | COA-DATA | — | none |
| 40 | gameobject_loot_template missing | 16 | COA-DATA | C01 (check) | note below |
| 41 | Item wrong LockID | 15 | COA-DATA | — | none |
| 42–43 | speed_walk / speed_run 0 | 14+14 | COA-DATA | — | none (corrected at load) |
| 44 | Quest StartItemCount 0 | 14 | COA-DATA | — | none (corrected at load) |
| 45 | wrong skill id in playercreateinfo_skills | 14 | COA-DATA | A02 | none (note below) |
| 46 | spell_required same-rank rows | 12 | COA-DATA | — | none |
| 47 | creature_template_model for missing template | 12 | COA-DATA | — | none |
| 48 | trainer_spell references missing spell | 11 | COA-DATA | A06 (test) | test in P10.A06 (note below) |
| 49 | CU_DURATION_REAL_TIME without duration | 10 | COA-DATA | — | none |
| 50 | creature without existing display id | 10 | COA-DATA | — | none (invisible credit dummies) |
| 51 | formation follow distance unused | 10 | HARMLESS | — | none |
| 52 | spell_proc spell missing (71761) | 9 | COA-DATA | — | none (Reborn 1171761 has the row) |
| 53 | spell_cone without cone target | 8 | COA-DATA | — | none |
| 54 | SmartAI for missing creature | 8 | COA-DATA | — | none |
| 55 | spell_proc duplicate rank rows | 7 | COA-DATA | — | none (stock IDs) |
| 56, 85 | spell_custom_attr effect missing | 6+2 | COA-DATA | — | none |
| 57 | spell_group stack rule | 6 | COA-DATA | — | none |
| 58 | GO non-unit rotation quaternion | 6 | UPSTREAM | — | none (stock `gameobject` rows, e.g. GUID 30018 is in `data/sql/base`) |
| 59 | condition loot group missing | 6 | COA-DATA | — | none |
| 60 | event_scripts not referenced | 6 | COA-DATA | — | none |
| 61, 67–73, 81, 82, 111–113 | LFG dungeon without areatrigger (Lethon/Ysondre/Taerar/Emeriss/Azuregos/Atal'Zul/Kaldros PvE boss maps, BRC 645, Naxx 535, Tor'Watha, Frozen Reach, Forgotten Mine) | 5+4×7+3+3+1+1+1 = 42 | COA-DATA | C05, M02 | none (note below) |
| 62 | creature_loot_template missing | 5 | COA-DATA | C05 (check) | note below |
| 63 | SpellGroup id missing | 4 | COA-DATA | — | none |
| 64 | Item wrong Class | 4 | COA-DATA | — | none (corrected) |
| 65 | faction template 0 (900001–900004) | 4 | COA-DATA | A11 | none (invisible Prestige credit dummies) |
| 66 | WAYPOINT movement, no path | 4 | COA-DATA | — | none (stock GUIDs whose path CoA dropped) |
| 74 | spell_scripts effect not script/dummy | 4 | COA-DATA | — | none |
| 75 | Validate() failed (Wildcard skill card, DK Will of the Necropolis) | 4 | COA-DATA | — | none (Wildcard and DK are not on Bronzebeard: A08) |
| 76 | camera FlyWarfare*.m2 damaged | 3 | COA-DATA | — | none (custom cinematic) |
| 77–80 | Item TotemCategory/Sheath, missing equipment_id, AreaTrigger not in DBC | 3 each | COA-DATA | — | none |
| 83, 88 | unsupported/unknown achievement criteria | 3+2 | COA-DATA | — | none |
| 84 | spell_ranks rank missing (5599, 11719) | 2 | COA-DATA | — | none (stock IDs; Reborn ladders are separate) |
| 86 | GameObjectModels.dtree NaN bounds | 2 | UPSTREAM | — | none (vmap extractor output for `*_Nocollision.wmo`) |
| 87 | PROC_ATTR_REQ_SPELLMOD without mods (12536, 16870) | 2 | COA-DATA | — | none (stock IDs) |
| 89 | creature already a difficulty entry | 2 | COA-DATA | — | none |
| 90 | GO spawntime 0 but despawnable | 2 | COA-DATA | — | none |
| 91 | "Daemon PID" | 1 | UPSTREAM | — | none (AC logs this at ERROR level) |
| 92 | can't set process priority | 1 | UPSTREAM | — | none (no CAP_SYS_NICE in WSL) |
| 93 | Faction.dbc shared reputation index | 1 | COA-DATA | — | none |
| 94 | talent 55000 first rank 118778 missing | 1 | COA-DATA | A05 | none: Reborn Dark Fixation 1118778 is scripted (`rev_20261101_85_coa_reborn_dark_fixation.sql`) |
| 95 | Forest Dweller record skipped | 1 | COA-DATA | — | none |
| 96–110 | single-row item/creature/GO/quest/pool/spellclick data issues | 15 | COA-DATA | — | none |
| 114–125 | instance_encounters: invalid dungeon id / duplicate "last encounter" | 12 | COA-DATA | E03 | none (LFG completion credit only) |
| 126 | item_loot unused | 1 | COA-DATA | — | none |
| 127 | ScriptName for missing spell 71761 | 1 | COA-DATA | — | none (Reborn 1171761 bound) |
| 128 | `spell_ascension_pet_lowest_health_allies` assigned but has no code | 1 | **BB-RELEVANT** | A05 (hunter pets) | §3 |
| 129–130 | SmartAI areatrigger/GO without rows | 2 | COA-DATA | — | none |
| 131–133 | `dbc_clientset/*.dbc` not found | 3 | HARMLESS | — | none: the documented default (see note) |
| 134–135 | Manastorm datastore invalid | 2 | HARMLESS | G06 | none: N/A-BB (D-020) |

### WARN patterns with more than 5 lines

| Pattern | Count | Class | Action |
|---|---|---|---|
| Ignoring authored spawn for disabled Manastorm segment | 394 | HARMLESS | none: G06 N/A-BB (D-020) |
| `flags_extra` IMMUNITY_KNOCKBACK deprecated | 138 | HARMLESS | none: notice that the bit moves to another table later; it still applies |
| Ignoring native-track trigger for disabled Manastorm unlock | 66 | HARMLESS | none (D-020) |
| Ignoring grant for disabled Manastorm unlock | 66 | HARMLESS | none (D-020) |

Other one-line notices in the evidence file are harmless:
- PlayerDump could not find `coa_mythic_best`/`coa_mythic_weekly`. On a first boot `MythicPlus.cpp:1330` creates them after
  PlayerDump initialises, and both now exist in `bb_characters`.
- 3 missing config properties (`CoA.BossProbe.Enable`, `CoAGameplayTest.Enable`, `Manastorm.NativeDBCPath`) fall back to
  their defaults.

### Notes on COA-DATA patterns that touch the areas you asked about

- **#2/#23 Mystic Enchants (B01): 3,195 lines, by design.** `spell_ascension_mystic_enchant_proc` registers 3 hooks on `EFFECT_ALL` for
  each of 3 aura types: `PROC_TRIGGER_SPELL` 42, `DUMMY` 4 and `ASCENSION_PROC_TRIGGER_PCT` 354
  (`src/server/coa/AscensionMysticEnchantProcs.cpp:548-566`). AzerothCore logs every hook whose aura type the spell lacks.
  Of 562 enchant spells, 503 log 6 lines and 59 log 3, so every enchant has **at least one aura type that binds, and none is
  dead**. The log also shows `Loaded 668 Mystic Enchant proc rules for 574 enchants`. `spell_ascension_mystic_atonement_heal`
  (9 lines) follows the same pattern for target types: each of its spells has one matching target (31 or 8). The other
  multi-hook lines are `spell_coa_vaults/brc/other_side_trash_damage` (62, CoA dungeons) and Wildcard Cauterizing Fire (30,
  not on wcr). Total HARMLESS: 3,296.
- **#2/#23 stock-ID class scripts: 66 lines, COA-DATA.** The stock record is Ascension-reshaped, and the Reborn copy is either
  bound to a matching script or has the stock layout (see "Key finding"). Two CoA code paths already handle the reshaped
  layout. Rogue Master of Subtlety, in stock 31666 and in Reborn 1131666, has an explicit branch for a tracker without
  `PERIODIC_DUMMY` (`src/server/game/Spells/Auras/SpellAuras.cpp:1846-1855`). Talents whose stock hooks no longer bind were
  removed on purpose, with the data doing the work (`rev_20261003_30_ascension_talent_data_procs.sql`). The DK lines
  (49040/1149040/1152212/51124/54566) are N/A because DK is not creatable (A08).
- **#2 Reborn spells with a reshaped layout, verify only:**
  - Savage Roar 1152610: its `EFFECT_1 DUMMY` apply/remove hooks are dead, but Reborn effect 1 is aura 79
    `MOD_DAMAGE_PERCENT_DONE` and effect 2 is aura 341. The bonus is inline. Check the buff in game (A05 druid).
  - Glyph of Starfire 1154845 (aura 108): low priority, and only if glyphs exist on Bronzebeard.
- **#2 nefarian class calls (BWL, E02): harmless.** `spell_class_call_handler` and `aura_class_call_*` (23410–23436) fail on
  the reshaped DBC. BWL Nefarian runs `boss_nefarian_coa` (`modules/mod-coa-raid-difficulty/src/boss_nefarian_coa.cpp`), which
  uses Ascension spells 2111201–2111280 and no class calls.
- **#21 "Script named … is not assigned" (BWL/MC/Ony/ZG/AQ/world dragons): COA-DATA, harmless.** Every vanilla raid boss now
  runs a CoA script. SQL evidence: 12435 Razorgore → `boss_razorgore_coa`, 11583 Nefarian → `boss_nefarian_coa`, 10184 Onyxia →
  `boss_onyxia_coa`, 11982 Magmadar → `boss_magmadar_coa`, 12057 Garr → `boss_garr_coa`, 12118/12259/12264/12056/11988/12098 →
  `coa_boss_ai`, 14834 Hakkar → `boss_hakkar_coa`, 15727 C'Thun → `boss_cthun_coa` (and so on for every boss). The code is in
  `modules/mod-coa-raid-difficulty/src/boss_*_coa.cpp`. Only **one** "assigned in the database, but has no code" line exists
  (#128, below), so every `*_coa` name is registered. The unassigned class scripts (`spell_pal_beacon_of_light`,
  `spell_pal_swift_retribution`, `spell_rog_cut_to_the_chase`, `spell_rog_quick_recovery`, `spell_dru_eclipse`,
  `spell_mage_empowered_fire`, `spell_mage_magic_absorption`) were unbound on purpose by
  `rev_20261003_30_ascension_talent_data_procs.sql:14-25`. The same goes for `spell_gen_proc_above_75` (rev_20260903_03),
  `spell_x53_touring_rocket`/`spell_blazing_hippogryph` (rev_20261101_30, RAF mounts ground only), `spell_coa_bouncing_saw_blade`
  (rev_20261005_00:95) and `npc_ascension_training_book` (books of Ascension). Jin'do's totems/shade and the AQ40 tentacles
  are replaced by `boss_jindo_coa`/`boss_cthun_coa`.
- **#22 SmartAI without rows.** 56 of the 68 are MC trash difficulty entries (111504…312119). AzerothCore takes the AI from the
  base entry, which has its rows, so these are harmless. Stock rares Bruegal Ironknuckle (1720) and Panzor the Invincible
  (8923) lost the stock 70%/85% "despawn on AI init" rows (`data/sql/base/db_world/smart_scripts.sql:5821,12052`), so on CoA
  they **always spawn**. Whether live Bronzebeard did the same is UNVERIFIED (C05 note). 9916202/9916212 belong to custom world
  bosses (Stormfang/Vaelthara/Nytharos) that have no spawns and no loot (#62). UNVERIFIED whether they are Bronzebeard content
  (C05).
- **#3 wrong spawn mask: all 2,047 lines are map 929 `AdtDevMap`** (Map.dbc type 0, no MapDifficulty rows), creature GUIDs
  9420001–9422785. That is CoA's dev model gallery (`rev_20261101_95_coa_devmap_model_gallery.sql`), so no player-facing map is
  affected.
- **#4/#5/#8/#64/#78/#98 item mismatches: core-corrected.** With `enforceDBCAttributes`, `ObjectMgr.cpp:3664-3697` overwrites
  class, subclass, material, display, inventory type and sheath with the DBC values. The server DBC is the client's own set, so
  server and client agree after load. Subclass changes by class: 1,246 are gems 3:0→11, 160 are trade goods 7:0→16 and 95 are
  3:0→9; only 3 touch weapons or armour (2:1→0, 4:2→4, 4:0→15). 1,852 of the 1,914 entries are in 100000–199999 (Ascension
  items).
- **#11/#12 class-trainer gossip (A06): harmless.** CoA removed option 2 "Learn about Dual Talent Specialization" from every class
  trainer menu (stock `gossip_menu_option.sql:72,79` vs `bb_world`: menus 63/85/523/2304 keep only options 0 "train" and 1
  "unlearn talents"). The 213 class-gated `conditions` rows (SourceType 15) still point at option 2. Training works. Optional
  cleanup: `DELETE FROM conditions WHERE SourceTypeOrReferenceId=15 AND …` for those 213 orphans.
- **#18 conditions on retargeted spells (E02/E06 check).** Ascension changed `TARGET_UNIT_NEARBY_ENTRY` (38) to a direct target on
  52 spells. Examples: Hakkar Blood Siphon 24322/24323 (38 → 1/6), Rejoin Viscidus 25896 (38 → 87), AV Frostwolf Muzzle /
  Alterac Ram Collar 21794/21866, Encage Emberseer 15281, Mend Dragon 16637. The conditions are ignored, so the spell hits its
  explicit target. Hakkar runs `boss_hakkar_coa`. Check AV quests 21794/21866 in the E06 pass.
- **#33 pool 970000 "Blackmarket Artisan Supplies".** It holds 20 spawns on map 0 and 23 on map 1, with `max_limit` 3. AzerothCore
  refuses pools that span maps, so every member spawns permanently. Low priority (F01). Fix if wanted: split it into one pool
  per map.
- **#40/#62 missing loot.** The quest chests 9301253–9301256 (Eye of the Beholder, Lost Pendant, Scrap Metal, Skull of Pax) serve quests
  200023/200058-64/200065-69/200109-113. They have no spawns on this DB, so they are CoA-scripted content. 8 dev-area chests
  spawn on map 0 with zone 0 (GUIDs 6942483–6942561). UNVERIFIED whether any of these are Bronzebeard quests (C01 audit).
- **#45 wrong skill ids** (256 Fury, 257, 267, 594, 163, 253, 613, 374, 375, 237, 355, 593, 573, 574). Ascension's `SkillLine.dbc` has no
  talent-spec skill lines (only 26 Warrior, 38 Rogue, 39 "Felforged", … are present), and the client has the same file.
  Reborn class skills come from `LearnClassSkills` via the client data (`src/server/coa/AscensionWarcraftReborn.cpp:241-249`).
- **#48 trainer_spell (A06, test).** Stock 5599/10278 (Blessing of Protection r2/r3) and 11719 (Curse of Tongues r2) are gone from
  the DBC. The Reborn ranks 1105599/1110278/1111719 exist. Reborn class trainers are rebuilt from client data
  (`AscensionWarcraftReborn.cpp:192-222`, log: "34 class trainers teach Reborn spells", "13081 trainer spells"), so the stock
  rows are not used. **Test** in P10.A06: a paladin trainer at level 24 and 38 offers Hand of Protection r2/r3, and a warlock
  trainer at 50 offers Curse of Tongues r2.
- **LFG patterns: harmless.** The world-boss "(PvE)" maps are entered through a shrine, not LFG
  (`modules/mod-coa-raid-difficulty/src/WorldBossInstance.h:22-26`). Map 535 "Naxxramas" (`Stratholmeraidlk`, Ascension's
  classic copy) has 1 creature, no `instance_template` and no `areatrigger_teleport`. Per D-022 no source shows Naxx 40 going
  live on Bronzebeard, so this stays a M02 note only.
- **#131–133 `dbc_clientset`.** `CoA.ClientDbcDirectory` is empty, so the server looks for `DataDir/dbc_clientset` and then falls
  back to the server's own CreatureDisplayInfo.dbc (`coa.conf.dist:276-280`, `AscensionCompat.cpp:5430-5437`). A CoA test
  calls this "the default setup" (`apps/coa-gameplay-test/scenarios/coa-display-patch-keeps-client-display-textures.json:5`).

---

## §1 BB-RELEVANT — #1 achievement criteria without `achievement_criteria_data` (8,377 lines)

**Inventory:** E02 (raid boss achievements and statistics), E03 (dungeon Heroic/Mythic achievements), F05 (realm-wide
achievements).

**Root cause.** These criteria types count only when `achievement_criteria_data` has a row for the criterion. For
`ACHIEVEMENT_CRITERIA_TYPE_KILL_CREATURE` the core does `if (!data || !data->Meets(GetPlayer(), unit)) continue;`
(`src/server/game/Achievements/AchievementMgr.cpp:1005-1007`). WIN_BG (`:989`), BE_SPELL_TARGET, CAST_SPELL and the others
listed at `:2908-2924` work the same way. A criterion without a row **never progresses**.

**Evidence**
- By type: 7,036 type 0 (kill creature), 992 type 28, 104 type 35, 96 type 49, 79 type 29, and 70 others. They belong to
  6,544 distinct achievements.
- Stock Blizzard `Achievement_Criteria.dbc` (patch-enUS-3) has 7,655 criteria. The server DBC has 33,598. Only **1** of
  the 8,377 IDs exists in the stock file, with a different layout. So this is not UPSTREAM: it is Ascension's added
  achievements, and the CoA world package ships `achievement_criteria_data` (4,993 rows) for only part of them.
- By category (Achievement.dbc / Achievement_Category.dbc):
  - Feats of Strength "Realm First!": 3,062
  - Former Season: 1,467
  - Raid Boss Kills statistics (e.g. "Kurinnaxx kills (Ruins of Ahn'Qiraj)"): 556
  - Nightmare Mode Vanilla Raids: 409
  - Classic Mythic Dungeons: 257
  - Classic Heroic Dungeons: 232
  - Path to Ascension: 186
  - Temple of Ahn'Qiraj: 72
  - Molten Core: 64
  - Blackwing Lair: 40
  - Ruins of Ahn'Qiraj: 36
  - Zul'Gurub: 34, plus 31 ZG kill statistics
  - and more
- CoA already fixed exactly this for Zul'Gurub. `data/sql/updates/pending_db_world/rev_20261025_91_zul_gurub_achievement_difficulty.sql:1-5`
  says "AzerothCore counts a kill-creature criterion only when achievement_criteria_data holds a row for it, so none of them
  could complete". It adds type 11 (script) rows that point at `achievement_coa_difficulty_{normal,heroic,mythic,ascended}`
  (`src/server/coa/AscensionAchievementConditions.cpp:62-73`).
- Path to Ascension (G03) is not affected: the module completes those achievements itself
  (`modules/mod-path-to-ascension/src/PathToAscensionProgress.cpp:725`).

**Proposed fix.** Branch `bb/achievement-criteria-data`, pending SQL
`data/sql/updates/pending_db_world/rev_<date>_bb_vanilla_achievement_criteria_data.sql`:
1. Generate the list from the server DBCs with a script (not hand-typed). Take every criterion of `requiredType` 0 (and 28/29
   where the boss uses a kill spell) in the categories Molten Core, Onyxia, Blackwing Lair, Zul'Gurub (the rows not covered by
   rev_20261025_91), Ruins/Temple of Ahn'Qiraj, Raid Boss Kills, and Classic (Heroic/Mythic) Dungeons, that has no
   `achievement_criteria_data` row.
2. A criterion whose name or description names a difficulty ("… Heroic", "Mythic: …", "Ascended: …") gets
   `(criteria_id, 11, 0, 0, 'achievement_coa_difficulty_<d>')`, as ZG does. Plain "X kills" statistics and Normal criteria get
   `(criteria_id, 0, 0, 0, '')`: `ACHIEVEMENT_CRITERIA_DATA_TYPE_NONE` passes `Meets()`.
3. Leave "Realm First!" and "Former Season" alone. They are not Bronzebeard content, and the realm-first permission gate is a
   separate CoA script.
4. Note: the raid-difficulty spawn modes in `AscensionAchievementConditions.cpp` are raid modes. Check how the 5-man Heroic/Mythic
   difficulties map before you reuse the scripts for dungeons. If they don't fit, add `achievement_coa_dungeon_difficulty_*`
   scripts in a code change.

**Test**
- `python -B tools/verify_all.py --stages source,build --base origin/main` (SQL lint/boundary).
- Re-import and boot. The "does not have expected data" count drops by exactly the number of rows added (`errgroup.py`).
- In game: kill Lucifron in MC on Normal. `SELECT * FROM character_achievement_progress WHERE guid=<char> AND criteria=<Lucifron
  kills criterion>` shows counter 1, and the Normal boss achievement completes. Repeat for one Heroic dungeon boss.

## §2 BB-RELEVANT — #2/#23 Reborn spells miss CoA's "stock script shape" restore (10 lines)

**Inventory:** A05/A03. Hunter pets (Furious Howl, Call of the Wild), Protection warrior (Improved Spell Reflection), and
Protection/Holy paladin (Guarded by the Light).

**Root cause.** Ascension reshaped these spells in `Spell.dbc`. CoA restores the stock layout for the **stock IDs** only, so
the stock scripts bind again: `RESTORES[]` in `src/server/coa/AscensionStockScriptShapes.h:125-201`, applied per `spellInfo->Id`
by `ApplyAscensionStockScriptShapes` (`AscensionStockScriptShapes.cpp:80-92`, called from `AscensionCompat.cpp:10502`). The
Reborn copies have the same Ascension layout and get the stock script copied (twin rule), but they are **not** in `RESTORES[]`.
Their handlers are dropped at load:

| Reborn spell | Script / hook | Restore that exists for stock | Result on Bronzebeard |
|---|---|---|---|
| 1124604, 1164491–1164495 Furious Howl r1–r6 | `spell_hun_target_self_and_pet` OnObjectAreaTargetSelect, Target 20 | `PartyBuff(24604/64491…64495, 0/1)` (`.h:135-137`) | the wolf's Furious Howl buffs only the caster (TargetA 1), not hunter + party |
| 1153434 Call of the Wild | same | `PartyBuff(53434, 0/1)` | same |
| 1159088, 1159089 Improved Spell Reflection | `spell_warr_improved_spell_reflection` OnEffectProc EFFECT_1 DUMMY | `Aura(59088/59089, 1, AURA_DUMMY)` (`.h:130`) | the talent's party reflect never runs |
| 1163521 Guarded by the Light | `spell_pal_guarded_by_the_light` OnEffectHitTarget, effect 77 | `{63521, 0, {}, {EFFECT_SCRIPT_EFFECT…}}` (`.h:180`) | the Divine Plea refresh never runs |

Evidence: the DBC layouts of stock and Reborn are identical on the server (stock 24604 and 1124604:
`Eff [6,6] Aura [344,124] TgtA [1,1] TgtB [27,27]`; 59088 and 1159088: `Aura [4,42,186]`; 63521 and 1163521: `Eff [173]`). The
log names only the Reborn IDs, because the stock IDs were restored. CoA already does this by hand for some Reborn IDs:
`MaxHealthPercentHeal(1128176…1147893)` in `DEAD_CATALOG_SLOTS` (`.h:217-219`).

**Proposed fix.** Branch `bb/reborn-stock-shapes`, code in `src/server/coa/AscensionStockScriptShapes.h`. Add the Reborn twins
next to their stock entries:
- `PartyBuff(1124604, 0/1)`, `PartyBuff(1153434, 0/1)`, `PartyBuff(1164491…1164495, 0/1)`
- `Aura(1159088, 1, AURA_DUMMY)`, `Aura(1159089, 1, AURA_DUMMY)`
- `{ 1163521, 0, {}, { EFFECT_SCRIPT_EFFECT, KEEP, KEEP, KEEP, KEEP, KEEP, 1, KEEP, 0 } }`

The `Broken` shape matcher keeps each entry a no-op if a later client changes the layout. A more general alternative is to
also look up `GetSpellTwinSource(id)` in `ApplyAscensionStockScriptShapes`, if twins are known at that load step (check the
load order first). Prefer the explicit list: it follows the existing precedent.

**Test**
- `python -B tools/verify_all.py --stages source,build` plus a focused gameplay scenario (`apps/coa-gameplay-test`):
  a Reborn hunter with a wolf casts Furious Howl and a party member gets the aura; a Reborn Protection warrior with Improved
  Spell Reflection reflects for a party member.
- Boot: none of the 10 lines remain.

**Watch item, latent (2 lines, not a fix yet).** `spell_warl_generic_scaling` and `spell_dru_treant_scaling` choose their hooks
with `m_scriptSpellId == 34947/35669` (`src/server/scripts/Spells/spell_warlock.cpp:423-432`,
`spell_druid.cpp:446-453`). Their Reborn twins 1134947 and 1135669 therefore register only the resistance hook. Today
`Pet.cpp:1263,1290` adds the **stock** scaling auras, so pets are fine. If a later change gives Reborn pets the Reborn
scaling auras, they will lose stamina/AP/SP scaling. The fix then is to compare `sSpellMgr->GetSpellTwinSource(m_scriptSpellId)`.

## §3 BB-RELEVANT — #21/#128 `spell_ascension_pet_lowest_health_allies` is never registered (2 lines)

**Inventory:** A05 (hunter pets, Ascension taming / pet kits). UNVERIFIED: whether a wcr hunter can have the Treant pet kit.

**Root cause.** `src/server/coa/AscensionTaming.cpp:493` calls `RegisterSpellScript(AscensionTaming::spell_ascension_pet_lowest_health_allies);`.
The macro stringifies its argument (`SpellScriptLoader.h:88`: `#define RegisterSpellScript(spell_script)
RegisterSpellScriptWithArgs(spell_script, #spell_script)`), so the script is registered as
`"AscensionTaming::spell_ascension_pet_lowest_health_allies"`. The database binds `spell_ascension_pet_lowest_health_allies`
to 93717 Treant Rejuvenation and 93726 Treant Renew (`rev_20261025_01_coa_pet_kit_spells.sql:9-13`). The log shows both halves:
"…is not assigned" for the qualified name and "…is assigned in the database, but has no code!" for the plain one. Effect: the
heals do not pick "up to the three lowest health allies" (the `FilterTargets` at `AscensionTaming.cpp:472-477` never runs).
The line right above it already uses the correct form:
`RegisterSpellScriptWithArgs(AscensionTaming::spell_ascension_family_call, "spell_ascension_family_call")`.

**Proposed fix.** Branch `bb/taming-script-name` (upstreamable): change line 493 to
`RegisterSpellScriptWithArgs(AscensionTaming::spell_ascension_pet_lowest_health_allies, "spell_ascension_pet_lowest_health_allies");`.

**Test.** `verify_all.py --stages source,build`. On boot, neither line appears. In game, a Treant pet's Rejuvenation lands on the
three lowest-health party members.

## §4 BB-RELEVANT — #36 Reborn Soul Fire rank chain skipped (1 line)

**Inventory:** A06/A03 (warlock).

**Root cause.** The client `SpellRank.dbc` lists the Reborn Soul Fire ladder as ranks 1, 2, 4, 5, 6 (rows 19429–19433:
1106353, 1117924, 1130545, 1147824, 1147825). Reborn rank 3 (1127211) does not exist in `Spell.dbc`.
`SpellMgr::LoadClientSpellRankChains` drops any ladder with a gap (`src/server/game/Spells/SpellMgr.cpp:1363-1372`). Its own
comment warns that a missing chain "would lose scripts, procs and spell groups" (`:1349-1350`). `spell_ranks` has a chain only
for stock 6353, not for the Reborn spells. So SpellMgr does not know that Reborn Soul Fire 1/2/4/5/6 are ranks of one spell:
rank-wide `spell_bonus_data`/`spell_proc`/spell_group rows and `GetSpellTwinFor`'s first-rank fallback do not apply, and
learning a higher rank does not supersede the lower one. The Reborn trainer ladder is separate ("314 rank ladders") and is not
affected.

**Proposed fix.** Branch `bb/reborn-soul-fire-ranks`, pending SQL. Insert `spell_ranks` rows `(1106353,1106353,1)`,
`(1106353,1117924,2)`, `(1106353,1130545,3)`, `(1106353,1147824,4)`, `(1106353,1147825,5)`. The table "still provides the chains
the client file does not list" (`SpellMgr.cpp:1390-1391`). Check first that no rule needs the client's rank number (4/5/6) to
match. If one does, the alternative is a code change that lets `LoadClientSpellRankChains` close the gaps.

**Test.** Boot: the "chain 1106353" line is gone. `verify_all.py --stages source`. In game, a warlock who learns Soul Fire rank 4
loses rank 2 from the spellbook, and the spell coefficient matches rank 1's `spell_bonus_data`.

## §5 BB-RELEVANT (low) — #6 continent creatures without `creature_model_info` (14 of 894 lines)

**Inventory:** C01/C05 (Expanded Azeroth rares and NPCs).

**Root cause.** 880 of the 894 entries are 942xxxx, the dev map 929 gallery (COA-DATA). The other 14 display IDs exist in
`CreatureDisplayInfo.dbc` (checked in `run/data/dbc`, `run/client-dbc` and `extract-work/dbc`) but have no
`creature_model_info` row (the SELECT returned 0 rows). `ObjectMgr.cpp:811-813` logs this, and `Creature.cpp:563-567` loads
the creature anyway without model info, so it gets the default bounding radius/combat reach and no other-gender model.
Spawned ones: Vazul (254168, Witherbark Paragon), Yahola (254169, Mossflayer Paragon), Zazera (254170, Sandfury Paragon),
Cerulis (255335), Barnabas (449402), Chosen of Arkkoran (918578, 2 spawns), Zelegosa/Mevezius (970002/970042, Blackmarket),
Winterfall Brewer (997440), Twilight Portal (51340, map 645).

**Proposed fix (optional).** Pending SQL that inserts `creature_model_info (DisplayID, BoundingRadius, CombatReach, Gender)` for
the 14 display IDs. Take the values from the `CreatureModelData` row behind each display (do not invent them). Test: the boot
line count for #6 drops to 880, and `.npc info` on Vazul shows the expected combat reach.

---

## Prioritised fix list

| # | Fix | Branch / kind | Inventory | Why first |
|---|---|---|---|---|
| 1 | Reborn twins in `AscensionStockScriptShapes.h` (Furious Howl ×6, Call of the Wild, Improved Spell Reflection ×2, Guarded by the Light) | `bb/reborn-stock-shapes`, C++ | A05 hunter/warrior/paladin | 9-class gameplay, small change |
| 2 | `RegisterSpellScriptWithArgs` name for `spell_ascension_pet_lowest_health_allies` | `bb/taming-script-name`, C++ one line | A05 hunter pets | real code bug, trivial, upstreamable |
| 3 | `achievement_criteria_data` for MC/Onyxia/BWL/ZG rest/AQ20/AQ40 boss achievements + kill statistics (ZG pattern) | `bb/achievement-criteria-data`, pending SQL (generated) | E02, F05 | biggest error block; raid achievements never complete |
| 4 | Same for Classic Heroic/Mythic dungeon boss achievements (may need dungeon difficulty scripts) | same branch, SQL (+C++ if needed) | E03 | |
| 5 | `spell_ranks` chain for Reborn Soul Fire (1106353…1147825) | `bb/reborn-soul-fire-ranks`, pending SQL | A06 warlock | rank-wide data and supersede |
| 6 | Test (not fix): Reborn trainers offer Hand of Protection r2/r3 and Curse of Tongues r2 | P10.A06 test | A06 | rules out #48 |
| 7 | Verify in game: Reborn Savage Roar damage bonus and buff (1152610) | P10.A05 test | A05 druid | dead apply hook, inline aura should cover it |
| 8 | `creature_model_info` for the 14 continent displays | pending SQL | C01/C05 | cosmetic/reach |
| 9 | Decide: Bruegal/Panzor always spawn on CoA (stock 70%/85% despawn rows removed); Blackmarket pool 970000 spawns all 43 | audit in C05/F01, then SQL if live differed | C05, F01 | world-feel parity |
| 10 | Cleanup: 213 orphan Dual-Spec `conditions` rows; 2,047 dev-map spawns and 880 dev models (only if map 929 goes from the BB build, D-009) | pending SQL | — | log noise only |

Not to fix (by design or N/A): Mystic Enchant multi-hook lines (B01 works), stock-ID class script/proc/trainer lines (wcr
uses Reborn IDs), raid "Script not assigned" (CoA boss scripts), Manastorm (D-020), `dbc_clientset` (default), DK and Wildcard
lines (A08).

**Not verified here:** no fix was built or run. Every in-game effect above comes from the code path and the data, not from a
gameplay observation.


## Fix applied (2026-11-11)

Branch `bb/fix2-world` (worktree `~/bb-runtime/wt/fix2`, base `bronzebeard/main` = `8f5e3d0db`). Final run: `python3 -B tools/verify_all.py --stages source,build,unit,gameplay --base bronzebeard/main --scenario <14 scenarios> --gameplay-jobs 1 --gameplay-db-workers 4` → **VERIFY ALL: PASSED** (`/home/bronzebeard/bb-runtime/wt/fix2/.cache/verify-all/20261111-194427/report.json`; source 9/9, unit 1/1, gameplay 14/14). `--gameplay-db-workers 4` because two agents share MySQL's `max_prepared_stmt_count` (16382). Evidence: `docs/evidence/P10-P7-fix-verify.txt`.

**Changed** (`rev_20261112_50_bb_classic_achievement_criteria_data.sql`, commit `383373dc6`; fixes 3 and 4)
- 906 generated `achievement_criteria_data` rows from the server Achievement*.dbc plus the boot-log list (generator:
  scratch `fix2/ach_gen.py`). They cover requiredType-0 criteria in:
  - Classic Dungeons 14808 (Normal), Classic Heroic 14809, Classic Mythic 14810.
  - The raids 14811-14817 (ZG rest, MC, Onyxia, BWL, AQ20, AQ40, Classic Naxx). The difficulty comes from the
    achievement or criterion name (Heroic/Mythic/Ascended, else Normal).
  - The Raid Boss Kills statistics. "10 Player" maps to Normal and "25 Player" to Heroic; one stat without a size gets
    type 0.
- The rows use CoA's exact-spawn-mode scripts `achievement_coa_difficulty_*`, as in rev_20261025_91. Dungeon spawn modes
  0/1/2 are Normal/Heroic/Mythic and match the same scripts, so no new C++ was needed (the fix 4 question).
- Left alone:
  - Realm First! and Former Season.
  - Nightmare Mode. It would need a game-mode plus a difficulty condition, and the table holds one type-11 row per
    criterion.
  - Sized "(10/25 Player)" raid achievements, which CoA's ZG fix also skips.
  - Types 28/29 (special-condition feats).
- Expected effect: the boot error count for the "does not have expected data" pattern drops by 906 (8,377 → 7,471).

**Scenario**: `bb-P7-classic-boss-achievements-progress`.
- Lucifron on raid Normal completes 9154 and not Heroic 9160.
- Heroic Deadmines Sneed completes 120569, and VanCleef 120574 stays open.

**Remaining**: Nightmare Mode boss achievements (409 + 98×3), types 28/29 feats, TBC/WotLK categories (not Bronzebeard
Stage 1).

### §5 addendum 2026-11-14 (gate 6b, P19.N5r)
The 2,613 creature templates restored from the Bronzebeard cache add 984 lines of #6 (891 display IDs, 895 entries). Checked against
`run/client-dbc/CreatureDisplayInfo.dbc`: 587 displays (554 entries) are unknown to the owner's client too (the live server used newer
display rows than this client build); **none of those 554 entries has a spawn** (template only: quest credit / summon references).
The other 304 displays exist in the client and lack only `creature_model_info`; 5 of their entries are spawned (Auron Dawnbreak 12584,
Zael'etrae 254791, Lifarion 254894, Enocia 254896, Cracklewise the Eccentric 764705), all humanoid, loading with the default player
reach/radius. Only 50 of the 304 have a same-model donor row, so no values are copied or invented. Impact: none visible; left as-is.
