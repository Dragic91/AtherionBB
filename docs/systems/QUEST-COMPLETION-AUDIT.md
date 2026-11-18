# Quest completion audit (2026-11-18)

Owner goal: "everything in game fully perfect, no placeholders, nothing that does not work". Question: can every
quest an Atherion (Bronzebeard) player can pick up actually be completed?

Core branch `bb/quest-completion` (worktree `E:\Bronzebeard\wt\core-quests`, base `bronzebeard/main` 06759727a),
commit `c55173f2d`. SQL in `data/sql/updates/pending_db_world/`:
- `rev_20261203_01_bb_quest_completion_fixes.sql`: three quest fixes
- `rev_20261203_02_bb_quest_unreachable_disables.sql`: 40 `disables` rows (sourceType 1)

Scenarios: `apps/coa-gameplay-test/scenarios/bb-quest-completion-fixes.json` and `bb-quest-unreachable-disabled.json`.
Both pass `run.py validate`, and `catalog.py --check` passes. Codestyle-sql passes, and EXPLAIN uses the primary key
for every UPDATE and DELETE. **Not run:** `verify_all.py` and the gameplay stage, because the release gate held the
machine (no build, no restart).

## Method

I read the live `bb_world` (SELECT only, TSV export in `~/phx`), the server DataDir `Spell.dbc` and `AreaTable.dbc`,
and every C++ file under `src/server/{scripts,coa,game}` and `modules/`. The scan also replays the world SQL that is
pending but not yet applied (rev_20261130_20-22, rev_20261201_10-12 and this branch's files), so its result shows the
next deploy. Scripts are in the session scratchpad `qaudit/` (`scan4.py`, `overlay.py`, `cppscan.py`).

- **Reachable:** spawned on an expansion-0 map. Spawns include `creature_multispawn` alternate entries (CoA's AC
  `id2`/`id3`).
- **Dead events:** these never start: 13, 17, 22, 28-32, 46, 47, 61, 120-190, 194 and 195. Scourge Invasion, the AQ
  War Effort and Elemental Invasions have start equal to end. Edge of Madness and BlizzCon ended in 2008. The
  world-state chains have a root that never starts.
- **Present creatures:** spawned, or summoned by a castable spell (effect 28/56/112), by SmartAI 12/36/107 whose owner
  is itself present, by a db script (command 10), or by C++ `SummonCreature`/`DoSummon`. C++ in `Outland/`,
  `Northrend/` and `scourge_invasion` is ignored.
- **Available quest:** a present NPC or GO starts it (including `game_event_*_quest` on live events), or an
  obtainable item does. A predecessor must be available too:
  - `PrevQuestID` must be available.
  - `RewardNextQuest` counts only when the previous quest has an ender.
  - It must not be disabled, must have MinLevel ≤ 60, and must allow a playable race and class. BE and Draenei count:
    they are playable and start in Azeroth.
- **Objective sources:**
  - **Kill:** spawn, KillCredit1/2, SmartAI 33, spell effect 90/134, db script 8, C++ `KilledMonsterCredit`,
    `RewardPlayerAndGroupAtEvent`, `TalkedToCreature`, or `CastedCreatureOrGO`.
  - **Item:** loot of present creatures, GOs, pickpocketing, skinning or fishing. Also level and quest mail, vendors
    (nested lists followed), starting items, quest rewards, containers, disenchant, prospecting and milling. Also
    spell create (24/157), enchant-on-vellum (53), the death-item aura (86), SmartAI 56, db script 17, and C++ `AddItem`.
  - **GO:** spawn, summon spell, SmartAI 50, or C++ `SummonGameObject`.
  - **Exploration/event (SpecialFlags 2):**
    - `areatrigger_involvedrelation`, SmartAI 15/26, or escort/follow end (SmartAI 53/29 quest parameter)
    - a castable spell effect 16, db script 7, or C++ `AreaExploredOrEventHappens`/`GroupEventHappens`/`CompleteQuest`
    - "Castable" includes `quest_template_addon.SourceSpellID`, item, trainer, creature and vehicle spells, and their
      triggers.
- **Ender:** a present creature or GO in `creature_questender` or `gameobject_questender`.
- What the static scan could not prove, I traced by hand (paths below).

## Counts

| | Count |
|---|---:|
| Quests checked (available before the fixes) | 5,015 |
| Objectives traced (items, kills, GO, events), plus 5,015 enders | 5,913 |
| Quests the final static scan flagged (missing piece or script-only source) | 103 |
| **Confirmed defects** | **43 quests** |
| Fixed (3 repaired, 40 hidden) | 43 |
| Already works: a script, a quest spell or the battleground code supplies it (path below) | 61 quests |
| Not reachable on Bronzebeard (Scourge Invasion, event 17) | 2 |
| Fixed by SQL already pending (Quel'Serrar ender, call-board drops), counted as working | — |
| Uncertain (needs a CoA system or an in-game check) | 21 |
| Available after the fixes (all 40 hidden quests and their chains drop out) | 4,960 |

## Fixes

| Quest | Objective | Before → after | Source |
|---|---|---|---|
| 1885 Mennet Carkad (Undead rogue) | next quest | RewardNextQuest 1886 → 14420. 1886 "The Deathstalkers" has no ender anywhere | DB: 14420 is the 3.3 copy of 1886 (same giver Mennet Carkad 6467, same text, same next quest 14419, PrevQuestID 1885). Stock AC has the same bug |
| 175190 Thaurgrim's Wound (Dun Kazad) | 4× "[KC] Clue inspected" 165516 | the objective is removed, so the quest ends at the Guild Missive 2302010 in the Wound | **INFERRED.** No creature, GO, trigger, script or spell gives 165516. No live or CoA source |
| 11159 Spirits of Stonemaul Hold | 10× Stonemaul Spirit 23786 | Ogre Remains 186332 had no script, so no spirit ever appeared. Now SmartAI "On Use" casts 42421 Summon Stonemaul Spirit on the player (event_param1 1: only the totem's open-lock use, not the report-use click) | **INFERRED** wiring. DBC: Energized Totem 33091 → 42418 Redeem Remains (open lock), and 42421 summons 23786. Warcraft Wiki "Stonemaul Spirit": "summoned by using the Energized Totem on Ogre Remains" |
| 9407, 10119 Through the Dark Portal; 11451 Alicia's Poem | ender | offered, ender in Outland → disabled | D-022 (Outland closed). **INFERRED** choice to hide |
| 9462 Call of Fire; 9502, 10490 Call of Water; 9547, 10491 Call of Air; 9617 Seek the Farstriders; 9757 Seek Huntress Kella Nightbow; 10788 Return to Talionia | ender | trainers in Ironforge, Stormwind, the Undercity and the Horde cities send BE/Draenei to map 530 → disabled | **INFERRED.** Map 530 is closed. Totem spells need no totem item (Spell.dbc), so no class ability is lost |
| 11118, 11120 Pink Elekks On Parade | Azuremyst/Eversong Pink Elekk 23528/23531 (map 530 only) | disabled | **INFERRED** |
| 7660, 7661, 7664, 7665, 7673, 7674, 7675, 7676 mount swaps | retired mount items 12351, 12330, 13317, 8586, 13329, 13328, 13327, 13326 | nothing gives them → disabled | **INFERRED** |
| 7161, 7162 Proving Grounds (AV) | Frostwolf/Stormpike Banner 17850/17849 | chests 179025/179024 never spawn (not in this DB, stock AC or the CoA export) → disabled | **INFERRED** |
| 8162 Cut Arathor Supply Lines; 8165 More Resource Crates | AB Mark of Honor 20559; Arathi Resource Crate 19725 | no 3.3.5 code awards marks, and spell 24017 has no caster → disabled | **INFERRED** |
| 9045 Redemption Headpiece; 9234-9246 Icebane/Glacial/Polar/Icy Scale; 9251 Atiesh | Naxx 40 items 22360, 22375, 22682, 22733 | nothing drops them, and Naxxramas is Stage 2 (E02) → disabled. **Delete these rows when Naxx 40 opens** | **INFERRED** |

The pending placeholder SQL already fixes these (counted as already works here): 7507/7508/7509 Quel'Serrar ender
(rev_20261130_21) and the Hero's Call Board -380 item drops (rev_20261130_22). The 1886 ender gap that
PLACEHOLDER-AUDIT.md lists is now closed.

## Already works (script or code path)

| Quests | How |
|---|---|
| 8535-8538, 8737 Templars/Dukes; 8332-8364, 9248 council items; 8961 Cinder of Cynders | `src/server/scripts/Kalimdor/zone_silithus.cpp` go_wind_stone (12 wind stones spawned) summons the Templars, Dukes and Lords, whose loot holds the items |
| 7636 Stave of the Ancients | `src/server/scripts/World/npc_stave_of_ancients.cpp:43` UpdateEntry to the demon forms 14530/14533/14534/14535, which drop the heads |
| 2991 Nekrum's Medallion | Zul'Farrak pyramid event, `ZulFarrak/instance_zulfarrak.cpp` (NPC_NEKRUM_GUTCHEWER) |
| 7003/7725 Zapped Giants, 6804 Poisoned Water | SmartAI 36 on the giants and the blighted elementals (Update Template on spell hit) |
| 1435, 4962, 4963 spirit captures | the quest StartItem spell 7914/16627/16628 has aura 86 (channel death item) |
| 9433 A Dip in the Moonwell | Robotron vehicle spell 29992 (`creature_template_spell`) |
| 7081/7082/7101/7102 AV credit markers | `Battlegrounds/Zones/BattlegroundAV.cpp:1120` KilledMonsterCredit |
| 8105/8120/8166-8171 AB node markers | `Battlegrounds/Zones/BattlegroundAB.cpp:330,350,387` KilledMonsterCredit(BG_AB_QUEST_CREDIT_BASE + node) |
| 11917/11947/11948/11952/11953 Striking Back (Midsummer) | `Events/midsummer.cpp:1182-1216` spell 46592 summons the lieutenants |
| 81245/81246 Heroic/Mythic Dungeon Diving | `modules/mod-hero-call-board/src/HeroCallBoard.cpp:583-601` |
| 1903556/1903557 Path to Atherion: Mount Up! | `modules/mod-path-to-ascension/src/PathToAscensionProgress.cpp:1207` (mounted outdoors) → `PathToAscensionRewards.cpp:269` AreaExploredOrEventHappens |
| 5561 Kodo Roundup; 6124/6129 Curing the Sick | `Kalimdor/zone_desolace.cpp:427`; `Spells/spell_quest.cpp:920-922` |
| 309, 938, 1144, 5203 escorts | the quest parameter of SmartAI WP start (53) or follow (29) completes them |
| 910/911/1479/1800 Children's Week; 11142 Survey Alcaz Island | `Events/childrens_week.cpp:85-92`; `World/npc_taxi.cpp:67` |
| 11964/11966 Incense for the Scorchlings | `quest_template_addon.SourceSpellID` 46825/46826 (QUEST_COMPLETE) |

## Not reachable on Bronzebeard (no change)
9292 Cracked / 9310 Faint Necrotic Crystal and the Scourge Invasion letters. Their starters and items come only from
`scourge_invasion.cpp` summons, and event 17 never runs.

## Uncertain (left alone)
- **CoA systems missing on Bronzebeard** (call board, as in PLACEHOLDER-AUDIT item 2):
  - 81357 and 967105 Ill Gotten Goods: High-Risk herbs 1203112 and 1303478
  - 557011/557012/557014/557015 Powerful Planks: Forestwood planks, from spells 13977861+ that no trainer teaches
  - 967212 The Essence of Blood: Bloodforged disenchant
  - 1005265/1005266/1006555 High-Risk world-boss items
- **Vellum scrolls:** 1038766-1038884 Short on Supplies (9) and 80840/80848 Arms Dealer (2). The scan counts the
  enchant-on-vellum scroll creation, but Armor/Weapon Vellum comes only from Inscription 52739/52840. Whether a
  Bronzebeard player can learn those is unverified.

## Other observations (not quests, no change)
- The level-60 mails 282/283 come from Outland flight masters (35093/35100) and invite the player to Outland.
- The level-40 BE/Draenei mails 272/273 come from riding trainers on map 530. Both are text-only.

## In-game checks still needed
1. **Spirits of Stonemaul Hold 11159** (Dustwallow, Brogg 23579 at Mudsprocket):
   1. Take the quest at level 35+ and get the Energized Totem.
   2. Use it on Ogre Remains in the Stonemaul Ruins (-4343, -3348).
   3. Expect one Stonemaul Spirit to appear and attack. Killing it counts 1/10, and the remains respawn.
   4. Check that one use summons exactly one spirit.
2. **The Deathstalkers** (Undead rogue, level 10):
   1. Marion Call 2130 → 1885 Mennet Carkad. On turn-in Mennet should offer 14420 "The Deathstalkers", not 1886.
   2. Follow 14419 → 14421 → 14418 to the end.
3. **Thaurgrim's Wound 175190** (Dun Kazad): take it from Engrym 164472 (-6512, -682). The log shows no
   "Clues of the plot gathered". Reading the Guild Missive (-6884, -536) turns it in and offers 175191.
4. **Disabled quests:** at a Draenei/Dwarf shaman trainer in Ironforge, a hunter trainer in Orgrimmar, Warlord
   Dar'toon at the Dark Portal, and the Brewfest goblins, the 40 listed quests show no "!".
5. **Gameplay stage:** `python -B tools/verify_all.py --stages gameplay --scenario bb-quest-completion-fixes
   --scenario bb-quest-unreachable-disabled` once the release gate is done.

## Correction (2026-11-18)
11159 Spirits of Stonemaul Hold already worked: stock Ogre Remains 186332 links trap 186334, which casts 42421 on use. The added SmartAI summoned a second spirit, so it was dropped; the scenario now checks exactly one spirit and 1/10 credit.
