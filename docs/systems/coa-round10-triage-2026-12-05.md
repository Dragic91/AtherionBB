# CoA round 10 triage: 22d7481417..coa/main (26 non-merge commits)

Base: `bb/coa-sync-9`. None of the 26 are on bb yet (`git cherry` shows all `+`).
Method: per-commit file classification, read GENERAL hunks, symbol grep on `bb/coa-sync-9`, then
`git apply --check` of each patch against bb's file versions in a scratch tree (outside the repo), and a
cumulative apply of the proposed TAKE set, in order, with path filters.

Cumulative result for the TAKE set: everything applies except 2 trivial rejects:
- 164d19f9b5 `AscensionBloodforged.cpp` hunk 7: bb lacks CoA #13414 (CoAEconomyLog). Fix by hand: insert
  `if (!DropsGearInZone(targetLevel, endgame, options.level60EndgameOnly)) return;` right after the token block
  (bb line ~764, before `if (highRiskElite && !IsRare(rank))`). `targetLevel`, `endgame` and `options` are all in scope on bb.
- 804b52e006 `CoAScriptLoader.cpp`: bb lacks `AddSC_AscensionTankStanceCritReduction`, so the context differs. Add
  `void AddSC_AscensionTierSetDungeonBonuses();` and the call `AddSC_AscensionTierSetDungeonBonuses();` by hand,
  next to `AddSC_AscensionTierSetHarvest`.

`tools/coa_file_classes.json` and `apps/coa-gameplay-test/conformance/**` do not exist on bb. Never take them.

---

## Per commit

### 87bd87a749 fix(DB/CoA): take Astral Authority off sale (#14795)
- `data/sql/updates/pending_db_world/rev_20261204_01_vanity_astral_authority_unsold.sql`: GENERAL. Sets vanity 106562's costs to 0,
  removes it from the Ethereal Bazaar cache 8950001 pool and changes the "123" to "122" in the cache description. The SQL is guarded.
- **TAKE-WHOLE.**

### 16d18a6a93 fix(Core/Character): shared AH no longer blocks faction change (#14429)
- `AuctionHouseMgr.cpp/.h`: GENERAL. New `HasAuctionsBlockingFactionChange()`. It returns false when
  `CONFIG_ALLOW_TWO_SIDE_INTERACTION_AUCTION` is on and otherwise checks the neutral and faction auction houses.
- `CharacterHandler.cpp`, `cs_debug.cpp`: GENERAL. Both now call the helper. The `RaceMgr.h` include moves out of cs_debug, and
  bb's cs_debug has no other `sRaceMgr` use.
- SQL (acore_string 30121 text) and 2 scenarios (class 1, lvl 20): GENERAL.
- Symbols: the config exists on bb.
- **TAKE-WHOLE.** Behaviour change only when the cross-faction AH is enabled.

### 164d19f9b5 fix(CoA/Bloodforged): scaled creature level below 60 + gate 57+ gear to endgame zones (#14749)
- `AscensionBloodforged.cpp`, `AscensionBloodforgedPolicy.h`, `coa.conf.dist`, `apps/coa-tests/highrisk/test_drops.cpp`,
  2 scenarios (class 1, lvl 58/60): GENERAL (High-Risk/Bloodforged drop system).
- What it does:
  - Eligibility uses `LocalLevelScaling::ViewLevelFor` below 60, so scaled mobs no longer count as gray.
  - Items of ilvl 57+ and all gear drops for level-60 players are limited to endgame zones when
    `Bloodforged.Level60EndgameZonesOnly=1`.
  - `MaxEligibleItemLevel` is capped at 59 for levels 55-59.
- Symbols: `ViewLevelFor`, `IsEndgameZone` and `MinimumBlueMaxItemLevel` all exist on bb.
- **TAKE-WHOLE** with one manual reject fix (see top). This is a CoA design tweak inside an existing option. If Bronzebeard runs
  `Level60EndgameZonesOnly=1`, level-60 players stop getting Bloodforged gear outside the 8 endgame zones. Owner FYI.

### d856303de8 fix(DB/Quest): quests-world batch 39 (#14754) — QUESTS
- 4 SQL files: GENERAL.
  - Elwynn Serina Vale chain gets its missing progress/reward texts (newly written, not captured).
  - Ashenvale Bathran's Hair bundles are raised to ground level.
  - Blasted Lands Stone of Binding respawn goes 900 s to 300 s.
  - Light's Hope: Duke Zverenhoff and Metz move into the rebuilt town and the Loded Ring is raised.
- `CoAGameplayTest.cpp` (`spawn_respawn_remaining` accepts `spawn_type` gameobject; `Map::GetRespawnTime` exists on bb),
  `run.py`, `README.md`: GENERAL harness. 3 scenarios, class 1, lvl 60.
- **TAKE-WHOLE.** Flag: the Light's Hope moves assume the client's patch-WB1 rebuilt LHC ADTs (Azeroth_41_27/42_27). Confirm
  that the Atherion client ships those ADTs, or the NPCs will stand in an empty field.

### 1205ea93b0 fix(CoA/Primalist): Neptulon's Wrath (#14816)
- SQL spell_proc 537250 (the Primalist Neptulon's Wrath buff, `AscensionPrimalistNeptulonWrath.cpp`) and 2 scenarios
  (class 16/31, lvl 80): CLASS.
- **SKIP.**

### f344ce9237 fix(CoA): raid buff attribution, procs & ICDs (#14819)
- Guardian, Pyromancer, Stormbringer, Tinker, Witch Doctor and Venomancer code, SQL, conformance and scenarios: all CLASS.
- **SKIP.**

### b23482d4b7 fix(CoA/Chronomancer): stop Protection stacking (#14820)
- `AscensionChronomancerTime.cpp` and `apps/coa-tests/chronomancer_time/*`: CLASS.
- `AscensionPvePower.cpp`, `AscensionPvpPower.cpp`: GENERAL. They skip absorb rescaling for spells flagged
  `AscensionInheritsPowerScaling`. On bb that flag exists only in SpellInfo.h, and nothing in wcr sets it, so the hunk does nothing for us.
- **SKIP.** Optional harmless take of the 2 Power files; not needed.

### 55c6a03f92 fix(DB/CoA): complete Mythic dungeon loot and Edrim (#14823) — MYTHIC LOOT
- 1 SQL file plus 2 scenarios (class 1, lvl 60): GENERAL.
- What the SQL does:
  - Adds 18 `coa_dungeon_loot_variant` rows (DM North Gordok Tribute, Sever/Falther'ess).
  - Rebuilds Dungeon Spoils reference 1202039 (Heroic) and 1027965 (Mythic).
  - Gives the Stockade Mythic bosses the Mythic Spoils reference.
  - Creates Heroic/Mythic templates for Veng, Maraudos and Gahz'rilla.
  - Adds Heroic/Mythic loot for Midwinter, Brightwing, Gahz'rilla, Bazzalan, Roogug, Lorgus Jett, Spawn of Hakkar
    (Sunken Temple rare), Ruuzlu, Sandarr, Veng and Maraudos.
  - Adds 80 Epic Mythic items to Edrim Skysong (npc_vendor 9416001-016).
- **TAKE-WHOLE**, but tell the owner: the Spoils rebuild now filters to `Quality >= 4` (Epic only). Bronzebeard's own
  P19 LFG reward quests (90189/90191/90209/90211, files `rev_20261006_30_rdf_dungeon_spoils.sql`,
  `rev_20261117_40/41_p19_q456_*`) hand out items 1202039/1027965. After this, Heroic and Mythic Spoils bags give only epics
  (rares drop out). The bb-only `rev_20261126_71_bb_p19_i2b_02_identity.sql` touches only the descriptions of these items. No conflict.

### b9792dc846 fix(CoA): triggered procs stealing charges (#14825)
- Runemaster, Sun Cleric and Primalist spell_proc rows, code and scenarios: CLASS.
- **SKIP.**

### 283db9d77d fix(CoA): Barbarian minion attribution + Chronomancer AotG (#14828)
- All CLASS.
- **SKIP.**

### 4b9fcc9637 fix(CoA/Necromancer): Archer Command (#14835)
- All CLASS.
- **SKIP.**

### 05f7a79123 fix(CoA/Reaper): Harvesting Grounds pulls (#14837)
- All CLASS.
- **SKIP.**

### 1e942d5865 refactor(CoA/CharacterAdvancement): batch progression sync, index class tables (#14831)
- `AscensionCompat.cpp` (+837/-335) and 3 `apps/coa-tests` harness files: GENERAL. This is a performance refactor of CA progression sync
  and runs for wcr characters too.
- Does not apply: the `AscensionCompat.cpp:1064` region on bb differs. bb has Atherion wording ("Learned {} missing class
  abilities.") and an older `SynchronizeTalentReplacements` (single replacement, no rank-sorted mapping). That means bb is missing an
  earlier CoA talent-replacement change from a previously skipped commit.
- **OWNER-DECISION / defer.** It is a refactor with no bug fix, and it is risky for talent learning on every login. Take it only
  together with the missing talent-replacement predecessor, and gate it on a full wcr talent/login regression. Note that later CoA
  edits to AscensionCompat will increasingly assume this refactor.

### e5031be5dc refactor(CoA/Login): cache SpellVisual patches, prefetch login queries (#14838)
- `CharacterHandler.cpp`, `CoALoginPrefetch.h` (new), `CharacterDatabase.cpp/.h` (5 new prepared SELECTs, one moved to
  CONNECTION_BOTH), `AscensionAccountReputation.cpp`, `AscensionCompat.cpp` (SpellVisual rows built once at startup;
  appearance/vanity collection read from the prefetch), `apps/coa-tests/login_hot_path_cache/run.py`: all GENERAL.
- Applies cleanly to bb, independent of 1e942d5865.
- **TAKE-WHOLE (optional, performance).** Risks:
  - Typed `Field::Get<uint8>()` on `character_appearance.category_id` etc. requires that the live characters-DB column types match
    CoA's (TINYINT UNSIGNED). The DDL is not in the repo, so check it on test.
  - SpellVisual patch rows are now cached at startup, so DB edits to `spellvisual*_dbc` need a restart.
  - Test login on the test realm.

### 29da60b46f refactor(CoA/Saves): async Aetherial Reliquary and Prestige commits (#14839)
- GENERAL:
  - `AscensionAsyncCharacterSave.cpp/.h` (new).
  - `AscensionAetherialReliquary.cpp`, `mod-coa-prestige/CoAPrestige.cpp`, `mod-coa-challenges` (snapshot delete moved into the
    transaction).
  - `PlayerUpdates.cpp`: defers the player save 250 ms while an async save is pending.
  - `MailHandler.cpp`: adds `OnPlayerCanTakeMailItem`/`OnPlayerCanTakeMailMoney` gating on take-item/money.
  - `AscensionAsyncSaveBridge.h` (new), `CoAScriptLoader.cpp` (applies cleanly), `apps/coa-tests/async_reliquary_prestige_saves`.
- Symbols `OnPlayerCanTakeMail*`, `StageMailTo` and `PublishStagedMail` exist on bb.
- `tools/coa_file_classes.json`: N/A (absent on bb).
- Scenarios: 2 are class 1 (take). The others use class 16/20 (skip).
- **TAKE-PARTIAL:** `modules/mod-coa-challenges/src/CoA.Challenges.Scripts.cpp`,
  `modules/mod-coa-prestige/src/CoAPrestige.cpp`, `src/server/coa/AscensionAetherialReliquary.cpp`,
  `src/server/coa/AscensionAsyncCharacterSave.cpp`, `src/server/coa/AscensionAsyncCharacterSave.h`,
  `src/server/coa/CoAScriptLoader.cpp`, `src/server/game/Entities/Player/PlayerUpdates.cpp`,
  `src/server/game/Handlers/MailHandler.cpp`, `src/server/game/Miscellaneous/AscensionAsyncSaveBridge.h`,
  `apps/coa-tests/async_reliquary_prestige_saves/run.py`,
  `apps/coa-gameplay-test/scenarios/aetherial-reliquary-capture-4755.json`,
  `apps/coa-gameplay-test/scenarios/aetherial-reliquary-mail-4755.json`.
  Medium risk: this is a new async persistence path. Run the prestige/reliquary and mail scenarios plus logout/shutdown on test.

### 2980438594 refactor(CoA/Manastorm): progressive preload (#14842)
- `modules/mod-manastorm-endless/**` and its test: N/A.
- `CharacterDatabase.cpp`: the Manastorm loadout statement goes to CONNECTION_BOTH. N/A.
- `Map.cpp`: GENERAL code, but it only changes eager grid loading for `IsScriptedPrivateInstance()` maps, and on bb only Manastorm
  creates those (`SetScriptedPrivateInstanceId` callers are all Manastorm). N/A for us. ManastormMgr.cpp does not apply on bb anyway.
- **SKIP.**

### 6662a1af2d fix(CoA/WitchDoctor): batch 2 (#14855)
- WD code and scenarios: CLASS.
- `mod-spellbook` hunk: CLASS. It is gated on `CLASS_WITCH_DOCTOR`.
- `docs/adr`: N/A.
- Harness metric `owned_creature_aura_type_count` (`CoAGameplayTest.cpp`, `run.py`, `README`): GENERAL, but only class scenarios
  use it, and it does not apply on bb.
- **SKIP.**

### 57fc579cac fix(CoA/Items): Shadowhide Infusion tiers vs triggered procs (#14856)
- `AscensionRaidDamageAuras.cpp`: GENERAL. Clears `SPELL_ATTR3_CAN_PROC_FROM_PROCS` on 312915/316915/320915, the item Shadowhide
  Claw infusion tiers.
- Scenario (class 28/31, lvl 80): out of scope.
- **TAKE-PARTIAL:** `src/server/coa/AscensionRaidDamageAuras.cpp`.

### ff9bf9b8b7 fix(CoA/Guardian): Hero's March & War Drums (#14857)
- All CLASS.
- **SKIP.**

### 804b52e006 fix(CoA/Items): wire dungeon tier set bonuses (#14862)
- `rev_1796412832222654000.sql`: GENERAL. spell_proc rows and script names for the Necropile, Devout, Wildheart, Cadaverous and
  Deathbone 3-piece/6-piece bonuses.
- `AscensionTierSetDungeonBonuses.cpp` (new), `AscensionTierSetHarvest.cpp` (adds 823715), `CoAScriptLoader.cpp`: GENERAL.
- `tools/coa_file_classes.json`: N/A.
- 6 scenarios at lvl 80: out of scope.
- **TAKE-PARTIAL:** `data/sql/updates/pending_db_world/rev_1796412832222654000.sql`,
  `src/server/coa/AscensionTierSetDungeonBonuses.cpp`, `src/server/coa/AscensionTierSetHarvest.cpp`,
  `src/server/coa/CoAScriptLoader.cpp` (manual 2-line add).

### 65b3d340a6 fix(CoA/PvP): PvP & BG batch 3 (#14865)
- `SpellInfo.cpp`: GENERAL. The Ascension PvP trinket 1142292 also gets SILENCE and DISARM mechanic immunity.
- SQL: GENERAL. spell_proc 954131 for Gladiator's Battlegear 6-piece Momentum.
- 2 scenarios (class 4/1, lvl 60).
- **TAKE-WHOLE.**

### ba2e5eabca fix(CoA/SunCleric): batch 3 (#14858)
- All CLASS.
- **SKIP.**

### 9be144a3f0 fix(CoA/Tinker): batch 7 (#14863)
- Tinker contracts and summons, SQL 653235, 4 tinker scenarios: CLASS.
- `Pet.cpp`: GENERAL. `LoadPetFromDB` restores CharmInfo's player stance together with the react state. This is a stock bug and
  affects hunter and warlock pets too. `SetPlayerReactState` exists on bb.
- `mod-coa-challenges`: GENERAL. Trial auras now also go to pets via a `PetScript` `OnPetAddToWorld` hook.
- Scenario `challenges-trial-aura-on-later-pet-14296.json` uses class 28: skip.
- **TAKE-PARTIAL:** `src/server/game/Entities/Pet/Pet.cpp`,
  `modules/mod-coa-challenges/src/CoA.Challenges.Scripts.cpp`.

### dc7da3b9dc fix(CoA/Chronomancer): batch 2 (#14864)
- All CLASS.
- **SKIP.**

### f2a954b6da fix(CoA/ZG): Zul'Gurub round 14 feedback (#14848) — ZUL'GURUB
- Mixed commit. Part GENERAL, part design change.
- **Design part (OWNER-DECISION).** It is built on the CoA raid release hold #13567, which bb reverted on 2026-11-28 (`4fdf8b1b21`,
  "live Bronzebeard released normally during raid boss fights"):
  - `AscensionDungeonRelease.cpp/.h` (+183/-75):
    - Removes the held free revive after a fight.
    - Release in a raid with a graveyard now uses the stock graveyard path.
    - Adds "Last Checkpoint" through the client death window (SMSG 0x767 / CMSG 0x774, `Opcodes.h`), activated by the first
      pull of each boss.
    - Ironman, Survivalist and Felforged get no checkpoint.
  - `AscensionRaidEncounter.cpp/.h` (new): treats world boss maps (880-891) as raid-fight maps.
  - `AscensionBattleResurrection.cpp/.h`: battle-res charges 1/2/3 for ≤15/16-24/25+ players, plus encounter overrides
    (Mandokir 100).
  - `AscensionBattleResurrectionWorldStates.h` + a `Player.cpp` hook: world states 6000/6001 for the combat-res frame.
  - `boss_world_custom_coa.cpp`: moves the world boss checkpoint packets into AscensionDungeonRelease. It conflicts with bb's
    world-boss file, which also carries bb's own Soggoth/Atal'zul shrine paths.
  - `zg_coa_checkpoints.cpp`: new tester GPS checkpoint positions plus DATA_HAKKAR. bb's semantics are "nearest checkpoint of a
    DONE boss on release", so the new positions are data-only, but they were chosen for the new pull-activated model.
  - `boss_mandokir_coa.cpp`: needs `SetEncounterCharges`, which does not exist on bb.
  - All raid-release, raid-checkpoint, battle-res and world-boss scenarios, plus the docs.
  - The `AscensionDungeonRelease`, `boss_world_custom_coa`, `CoAGameplayTest`, `CoAScriptLoader`, `run.py` and `README` hunks do not apply to bb.
  - It also needs the Atherion 64-bit client to implement the CoA death-window Last Checkpoint button (0x767/0x774) and the combat-res
    world-state frame. Unverified.
- **Separable GENERAL ZG fixes (all three apply cleanly to bb, standalone, hooks exist on bb):**
  - `boss_arlokk_coa.cpp`: while Vanish is up, Arlokk is invisible (`CanBeSeen`), and a `UnitScript` `CanUnitAttack` blocks every
    player, pet and guardian (including area spells) from attacking her.
  - `boss_hakkar_coa.cpp`: the room-check floor goes from Z 52 to 40.2, so Hakkar fights down to the lower stairs.
  - `boss_jindo_coa.cpp`: the Delusions vision's +damage vs undead now also applies to the cursed player's pets and guardians'
    melee, spell and DoT damage.
- **Recommendation: TAKE-PARTIAL** `modules/mod-coa-raid-difficulty/src/boss_arlokk_coa.cpp`,
  `modules/mod-coa-raid-difficulty/src/boss_hakkar_coa.cpp`, `modules/mod-coa-raid-difficulty/src/boss_jindo_coa.cpp`, together with:
  - `apps/coa-gameplay-test/scenarios/zul-gurub-arlokk-vanish-survives-area-hits-mythic.json`: hand-merge. It does not apply because
    bb carries `6b3790c9db` keep_combat and `1d28640826` 4-yard edits.
  - `apps/coa-gameplay-test/scenarios/zul-gurub-arlokk-vanish-undetectable.json` (class 8/9, lvl 60). Needs the `can_attack`
    `pet`/`owned_entry` harness hunk from `CoAGameplayTest.cpp`, ported by hand.
  - `apps/coa-gameplay-test/scenarios/zul-gurub-hakkar-fights-on-the-lower-stairs.json` (class 1).
  - Optionally `zul-gurub-jindo-vision-empowers-cursed-owners-pet.json` (class 9). Needs the `script_spell_damage_dealt` and
    `script_periodic_damage_dealt` harness metrics, ported by hand.
  - Skip `zul-gurub-jindo-cursed-minions-attack-shades-and-trolls.json`: it uses classes 15/31.
  - Leave the release, checkpoint and battle-res part, `zg_coa_checkpoints.cpp` and `boss_mandokir_coa.cpp` for the owner.
- **Arlokk Thunder Clap flake:** this commit flips the expectation. Round 6 (bb's case) asserts Thunder Clap HITS the vanished
  Arlokk as a CONTROL; round 14 asserts it must NOT hit (`equals: 0`). If `boss_arlokk_coa.cpp` is taken without the scenario
  update, bb's case fails every run instead of flaking. Taking both should also remove the flake, because it no longer depends on
  the area hit landing. No change for Venombrood in this range; the only match is a doc line about Mandokir.

### bc51eedb2e fix(CoA): multi-class batch 2 (#14871)
- `AscensionTemplarEvents.cpp` and 3 scenarios (classes 19/20/22): CLASS.
- `Player.cpp` `_learnSpell`: GENERAL. It no longer sends the learn packet when the learn hook itself just set a temporary
  replacement (generalises the Artificer's Wand exemption). This prevents duplicate original+replacement spellbook rows until relog,
  which matters for any talent replacement, including the wcr Reborn copies. It applies cleanly on bb.
- **TAKE-PARTIAL:** `src/server/game/Entities/Player/Player.cpp`. Verify the wcr talent-replacement spellbook on test, because the
  scenario uses custom classes.

---

## Requested flags
- **Zul'Gurub:** f2a954b6da (see above). Arlokk vanish is directly affected (the flake case's expectation flips), plus Hakkar's
  evade floor and Jin'do pets. Its release/checkpoint redesign contradicts bb's revert of #13567.
- **Sunken Temple / Hakkar event:** only 55c6a03f92 adds Heroic/Mythic loot for the Spawn of Hakkar rare (105708/205708). No
  event-script changes.
- **Hero's Call Board:** nothing in range.
- **Azzar Faire:** nothing in range. The only "Balnazzar" hits are Manastorm tests.
- **Quests:** d856303de8 (Elwynn texts, Ashenvale, Blasted Lands, Light's Hope).
- **Mythic dungeon loot:** 55c6a03f92. Spoils are now Epic-only, which affects bb's P19 LFG reward bags.
