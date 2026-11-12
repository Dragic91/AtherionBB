# A00 — Core classification: what Bronzebeard needs from the CoA fork

P3.3 / D-009 step 1. Every top-level area of `core/azerothcore-wotlk-coa` (at `bronzebeard/main` = `4c4549305`) that differs from
stock AzerothCore, classified for a Bronzebeard-only realm. All paths are relative to the core root. Read-only research: nothing was
built, run or changed. Companion: `docs/systems/A00-wcr-map.md` (every Warcraft Reborn branch, with lines).

## Summary

| Class | Count | Meaning |
|---|---|---|
| **BB-NEEDED** | 55 | An inventory row (A01–G06) depends on it, or the wcr realm cannot start without it |
| **SHARED** | 29 | Used by Bronzebeard **and** by CoA/other realm types, or framework code everything uses (protocol, tooling, tests) |
| **COA-ONLY** | 30 | Proven to serve only non-Bronzebeard realm types or classes: CoA classes 12–32, Wildcard, CoA-only trainers |
| **UNKNOWN** | 32 | Can't tell from the code whether live Bronzebeard had it, or a decision is still open |
| **Total** | 146 rows | across §1–§5 (custom classes counted one row per class) |

**Biggest COA-ONLY removal candidates.** These are the only areas with strong proof.
1. The **21 CoA custom classes** in `src/server/coa/` (about 337 files, about 64k lines, plus the class-data headers and
   `ClassMechanics12To17/19To25/26To32`). They are only for classes 12–32 (`src/server/shared/SharedDefines.h:138-158`), which a wcr
   realm does not offer (`AscensionTamingData.h:138-140`, `AscensionCompat.cpp:8393-8397`).
2. **Wildcard** (27 files, about 9k lines, `wildcard.conf.dist`, `apps/coa-wildcard`). It is active only when
   `CoAChallenges.GameModes.Realm` contains `WildCard` (`AscensionWildcard.cpp:3417-3423`), for a Hero character (`:3425-3429`).
3. **`mod-coa-legendary-items`**: drops only for custom classes (`modules/mod-coa-legendary-items/src/CoALegendaryItems.cpp:71,152`).
4. The **CoA Northshire/Brill class-trainer content**: game event 195, started only when `ClassModel == "coa"` (`AscensionFreepick.cpp:578-579`;
   `data/sql/updates/pending_db_world/rev_20261021_40_coa_class_trainers_brill.sql:24`).

**Removal risk that applies to every COA-ONLY row.**
(a) **Compile coupling.** Shared files call into these areas: `AscensionCompat.cpp` (11,785 lines) has 67 `IsAscensionCustomClass`/`AscensionWildcard::`
references, `AscensionFreepick.cpp` includes `AscensionWildcard.h`, `ApplyAscensionClassMechanics` (`AscensionClassMechanics.cpp:1100-1121`) calls the
custom-class contract functions, `CoAScriptLoader.cpp` registers everything, and `ReferAFriendHandler.cpp:453-456` parses `WildCard`.
(b) **Boot errors.** The world DB still has `spell_script_names` / `creature_template.ScriptName` rows for removed scripts. UNVERIFIED: stock AC
logs each unknown script name as an error, which breaks GOAL "zero unexplained errors at boot". Each strip therefore also needs a
`pending_db_world` migration that deletes those rows.
(c) **Tests.** `apps/coa-tests` (198 suites) and `apps/coa-gameplay-test` (4,498 scenarios) cover these areas. `verify_all.py` stages fail until
the matching tests are removed too.

**Surprises found.**
- **A08 Death Knight is not blocked by the server on wcr.** DK (class 6) counts as a Reborn class in every predicate (`AscensionWarcraftReborn.cpp:30-33`).
  The package has DK start rows for 10 races. The only server gate is stock heroic-class config. See A00-wcr-map §5.
- **Mystic Enchants (B01) depend on a realm flag that does not drop when the Reborn DBCs fail** (`AscensionFreepick.cpp:575-577`). After a DBC
  failure the realm is half Reborn. See A00-wcr-map §3.3.
- **The Reborn catalog needs the Hero (class 10) essence rows.** `LoadCatalog` fails unless `CharacterAdvancementEssence.dbc` has Hero budget
  rows (`AscensionFreepickRules.cpp:221`). Hero data is therefore BB-NEEDED data, even though Hero is not a Bronzebeard class.
- **The Hero class code is not cleanly CoA-only.** `ApplyAscensionHero*Contracts` rewrite **stock** spell IDs for every realm (e.g. Victory Rush and
  12880 at `AscensionHeroWarrior.cpp:298-306`).
- **Inventory owners that don't exist:** E07 Blood Bowl (only collectible model rows: `AscensionCollectionModelData.h`, `rev_20260831_00`). There
  is no event code, so it is MISSING. D04 Trial Architect: only a client flag, `CoAChallenges.ChallengeCreatorEnabled = 0`
  (`modules/mod-coa-challenges/conf/mod-coa-challenges.conf.dist:33-36`). UNVERIFIED: whether there is a server side for it. G02 hide-transmog toggle:
  no server code found.
- **Race/class combos (A04) are not realm-gated.** The extra stock-class pairs come from one pending migration that every realm gets (A00-wcr-map §6).
- **Core headers were changed.** `SharedDefines.h` defines classes 12–32, and stock game code (`Unit.cpp`, `SpellMgr.cpp`, spell scripts) carries the
  twin helpers. Stripping CoA classes means changing core files too, not only `src/server/coa/`.
- **Name collision:** "Guardian" is the custom class 18 (`AscensionGuardian*`, COA-ONLY) **and** the Guardian of Time NPC (`mod-worldforged-upgrades`,
  BB-NEEDED). Don't strip by name pattern.

Legend for the Evidence column: `path:line`, or an inventory row ID (B01 …) from `docs/feature-inventory.md`.

---

## 1. `modules/` (31 directories)

| Area | What it does | Used by BB? | Evidence | Removal risk |
|---|---|---|---|---|
| `mod-ascension` | Not a module. Keeps CoA's historical SQL (collections, character selection, personal bank, high-risk chests, appearance templates, custom classes) under the same names and hashes | SHARED | `modules/mod-ascension/README.md:1-6`; `docs/coa/README.md:23-28` | Applied-migration hashes; character tables for collections/bank/high-risk (G01, F05, E04) are created here |
| `mod-battlehorn` | Restores Battle Horn item 898070 sold in Tiraxis's rotation | BB-NEEDED | G04; `modules/mod-battlehorn/README.md:1-3` | G04 item un-creatable again |
| `mod-book-of-artisans` | Book of Artisans trainer books | BB-NEEDED | F03 | F03 |
| `mod-cfbg` | Upstream AC cross-faction battlegrounds | BB-NEEDED | E05 | cross-faction BG |
| `mod-coa-challenges` | Trials/challenges, Hardcore, game modes (also carries the Wildcard game-mode flag) | BB-NEEDED | D01, D02, D03, D05; conf `:61-84` | all D-rows; Wildcard realm selection lives in `CoAChallenges.GameModes.Realm` |
| `mod-coa-change-potions` | 9 race/faction/customization/class change potions | BB-NEEDED | G04 ("change potions") | G04. UNVERIFIED: the Class Change potion (97858) on wcr may offer CoA classes |
| `mod-coa-legendary-items` | 64 leveling legendaries, three per custom class 12–32 | COA-ONLY | `src/CoALegendaryItems.cpp:71,152` (`IsCustomClass`); README:1-3 | DB item rows/loot stay; scripts referenced by items |
| `mod-coa-lottery` | Gold lottery, Goldilocks/Gallywix NPCs | UNKNOWN | `src/CoALottery.cpp:825-829`; no inventory row | UNVERIFIED: whether live BB had it |
| `mod-coa-mythic-plus` | Mythic+ keystones over Ascension protocol | BB-NEEDED | E01; conf header | E01 |
| `mod-coa-prestige` | Chromie Prestige, with a WCR branch | BB-NEEDED | A11; `src/CoAPrestige.cpp:526-599,1045-1058` | A11 |
| `mod-coa-raid-difficulty` | Ascended raid difficulties, MC/BWL/ZG/AQ/Onyxia boss scripts, world bosses, flex HP/loot | BB-NEEDED | E02, C05; `src/boss_*_coa.cpp`, `boss_world_coa.cpp` | E02, C05 |
| `mod-coa-titan-scrolls` | Titan Scroll (Eonar) scripts | SHARED | G04 ("Titan scrolls"); `src/TS_loader.cpp` | G04 |
| `mod-craftsmans-codex` | +1 primary profession item | BB-NEEDED | F03 | F03 |
| `mod-destiny-weaver` | Destiny Weaver NPC: open-world level scaling + XP bonus control | BB-NEEDED | B06, A09; conf header | B06 |
| `mod-dynamic-xp` | Upstream XP-rate module with additions | BB-NEEDED | A09 | A09 |
| `mod-ethereal-bazaar` | Tiraxis rotating shop, Bazaar Token economy, Groot Coins | SHARED | G04 depends on it (Battle Horn "sold from Tiraxis's rotation"); `conf/ethereal_bazaar.conf.dist` | G04 shop path; Bazaar Token keys in coa.conf |
| `mod-hero-call-board` | Hero's Call Board / Warchief's Command Board dailies | BB-NEEDED | G04 | G04 |
| `mod-item-recovery` | Recovery service | BB-NEEDED | F04 | F04 |
| `mod-manastorm-endless` | Manastorm (CoA loot mode forced off on non-coa, `src/ManastormModuleConfig.cpp:31-33`) | UNKNOWN | G06 (decision open); `Ascension.Manastorm.Enable = 0` (`coa.conf.dist:290`) | 298 files; G06 decision needed first |
| `mod-path-to-ascension` | Tutorial book (Tutorial*.dbc) | BB-NEEDED | G03 | G03 |
| `mod-portable-sawmill` | Portable sawmill | BB-NEEDED | F02 | F02 |
| `mod-portablemail` | World objects of portable gadgets (mail etc.) | BB-NEEDED | G04; README:30 mentions Bronzebeard | G04 |
| `mod-scrolls-of-retreat` | Scrolls of Retreat/Defense | BB-NEEDED | G04 | G04 |
| `mod-skinpeelerquest` | Apex hunt quest (Nytharos, Vaelthara) | UNKNOWN | `src/SkinpeelerQuest.cpp:39,68`; no inventory row | UNVERIFIED: whether BB had it |
| `mod-spellbook` | Books of Ascension as class trainers | SHARED | A06; `src/spellbook.cpp:278,503-513` (per-class rows) | A06. UNVERIFIED: whether its trainer data covers stock classes 1–11 |
| `mod-teleport-actionbar` | Teleport tokens from spellbook/action bar | BB-NEEDED | G04 | G04 |
| `mod-treasure-keeper` | Bank companion pets | BB-NEEDED | G04 ("Treasure Keeper") | G04 |
| `mod-war-games` | War Games NPC 9990001 | BB-NEEDED | E06 | E06 |
| `mod-woodworking` | Woodcutting 732 / Woodworking 757 | BB-NEEDED | F02 | F02 |
| `mod-worldforged-pickups` | Worldforged ground pickups, incl. Bronzebeard positions | BB-NEEDED | C02; `data/sql/db-world/2026_09_22_02_worldforged_crossrealm_spawns.sql:1-15` | C02 |
| `mod-worldforged-upgrades` | Worldforged upgrades; Guardian of Time sells Mystic altars + 9 Reborn scroll stores | BB-NEEDED | C02, B01, B02; `src/WorldforgedGuardian.cpp:76-128,198-203` | B01/B02 store path |

## 2. `src/server/coa/` file groups (727 files)

Grouped by prefix. "Gate" says how the code decides whether to run.

### 2.1 Realm model, Warcraft Reborn, character advancement
| Area | What it does | Used by BB? | Evidence | Removal risk |
|---|---|---|---|---|
| `AscensionWarcraftReborn*` (24) | Reborn rules, trainers, auto-learn, twins, per-class scripts, conditions, scroll shops | BB-NEEDED | A02, A03, A05, A06, A07, B02; A00-wcr-map §3-4 | the whole realm |
| `AscensionFreepick`, `AscensionFreepickRules` | Parses `CoA.ClassModel`/`RealmType` (`AscensionFreepick.cpp:35-56`), CA catalog, Mystic-altar flag, CA build UI (also Hero free-pick) | BB-NEEDED | A02; `AscensionFreepick.cpp:566-583` | realm model; Mystic Enchants |
| `AscensionCoATalentData`, `AscensionCoATalentState`, `AscensionSpecialization`, `AscensionBuildCreator*` | Talent/spec state from CharacterAdvancement.dbc; spec slots; build creator | SHARED | A05, A11 (Reborn spec slots, `CoAPrestige.cpp:1045-1047`); `AscensionBuildCreator.cpp:419` (`HasFreepickBuild`) | talents, prestige lock |
| `AscensionHero*` (22) | Hero class (10) ability scripts + `ApplyAscensionHero*Contracts` | UNKNOWN | contracts edit stock IDs (`AscensionHeroWarrior.cpp:298-306`); called for every spell (`AscensionClassMechanics.cpp:1113,1122-1123`) | stock-spell behaviour on every realm would change |
| `AscensionRulesets` | PvE / War Mode / High-Risk ruleset auras at login | BB-NEEDED | E04; `coa.conf.dist:205-216` | E04 |

### 2.2 CoA custom classes 12–32 (COA-ONLY)
Each row is gated by class ID 12–32 (`SharedDefines.h:138-158`; `IsAscensionCustomClassId` `AscensionCompat.cpp:11636-11639`). A wcr realm never
offers these classes (`AscensionTamingData.h:138-140`). Common removal risk: see Summary (a)–(c).

| Area | Class ID | Files / lines | Used by BB? | Evidence / extra risk |
|---|---|---|---|---|
| `AscensionBarbarian*` | 12 | 8 / 1.5k | COA-ONLY | `AscensionClassMechanics.cpp:1111` (`ApplyAscensionBarbarianSpellChanges` runs for every spell; UNVERIFIED that it only touches custom IDs) |
| `AscensionWitchDoctor*` | 13 | 8 / 3.4k | COA-ONLY | `docs/coa/witch-doctor-completion.md` |
| `AscensionFelsworn*` | 14 | 8 / 2.3k | COA-ONLY | |
| `AscensionWitchHunter*` | 15 | 20 / 3.8k | COA-ONLY | |
| `AscensionStormbringer*` | 16 | 15 / 2.5k | COA-ONLY | |
| `AscensionXoroth*` | 17 | 8 / 2.7k | COA-ONLY | |
| `AscensionGuardian*` (class, **not** Guardian of Time) | 18 | 11 / 1.9k | COA-ONLY | `ApplyAscensionGuardianResourceContracts` runs for every spell (`AscensionClassMechanics.cpp:1105`) |
| `AscensionTemplar*` | 19 | 12 / 2.2k | COA-ONLY | |
| `AscensionBloodmage*` | 20 | 10 / 3.9k | COA-ONLY | |
| `AscensionRanger*` | 21 | 16 / 3.1k | COA-ONLY | |
| `AscensionChronomancer*` | 22 | 7 / 2.2k | COA-ONLY | |
| `AscensionNecromancer*` | 23 | 8 / 3.3k | COA-ONLY | |
| `AscensionPyromancer*` | 24 | 8 / 2.2k | COA-ONLY | also referenced by `mod-spellbook` (`src/spellbook.cpp:244-250`) |
| `AscensionCultist*` | 25 | 8 / 2.5k | COA-ONLY | |
| `AscensionStarcaller*` | 26 | 8 / 2.2k | COA-ONLY | |
| `AscensionSunCleric*` | 27 | 15 / 2.7k | COA-ONLY | |
| `AscensionTinker*` | 28 | 19 / 4.1k | COA-ONLY | `ApplyTinkerScrap*Contract` runs for every spell (`AscensionClassMechanics.cpp:1124-1125`) |
| `AscensionVenomancer*` | 29 | 21 / 3.8k | COA-ONLY | |
| `AscensionReaper*` | 30 | 26 / 2.9k | COA-ONLY | |
| `AscensionPrimalist*` | 31 | 75 / 6.3k | COA-ONLY | |
| `AscensionRunemaster*` | 32 | 26 / 4.9k | COA-ONLY | |
| `AscensionClassMechanics12To17/19To25/26To32`, `AscensionClassContracts19To25Data/26To32Data` | 12–32 | 5 | COA-ONLY | dispatched from `AscensionClassMechanics.cpp:1110` |
| `AscensionCustomClassData.h`, `AscensionCustomResourceData` | 12–32 | 3 | COA-ONLY | headers used by Compat (compile risk) |
| `AscensionTrainerProficiency` | 12–32 | 2 | COA-ONLY | `AscensionTrainerProficiency.h:16` (custom class only) |
| `AscensionResourceTalents` | custom resources | 1 | UNKNOWN | not verified to be custom-only |

### 2.3 Wildcard (Darkmoon Season 10)
| Area | What it does | Used by BB? | Evidence | Removal risk |
|---|---|---|---|---|
| `AscensionWildcard*` (27), `AscensionSkillcardProcRules` | Wildcard skill cards, synergy, reconstruction, Wildcard hero abilities | COA-ONLY | gate `AscensionWildcard.cpp:3417-3429`; Mystic altars off under Wildcard (`AscensionFreepick.cpp:576-577`) | `PlaysWildcard`/`IsWildcardHero` called from Freepick, Compat (35 refs), Prestige (`CoAPrestige.cpp:1058`), RAF; needs stubs |

### 2.4 Power systems, items, economy
| Area | What it does | Used by BB? | Evidence | Removal risk |
|---|---|---|---|---|
| `AscensionMysticEnchant*` (8) | Mystic Enchants: catalog (MysticEnchant.dbc), Reborn quality, procs, scripts, altars | BB-NEEDED | B01, B02; `AscensionMysticEnchantRules.cpp:376-389`; gate `AscensionMysticEnchant.cpp:1115` | B01/B02 |
| `AscensionItemScaling*`, `AscensionNativeItemScaling`, `AscensionScalingBase*`, `AscensionItemLadder`, `AscensionItemStatData`, `AscensionItemPower*`, `AscensionQuestScaling`, `AscensionAverageItemLevel` | Item/quest level scaling, item ladders, item power | BB-NEEDED | B05; `coa.conf.dist:232-262` | B05; RebornArmor |
| `AscensionHeirloomWeaponStore` | Heirloom weapons | BB-NEEDED | B04 | B04 |
| `AscensionUpgradeKits`, `AscensionProfessionRanks`, `AscensionProfessionSpellAffect`, `AscensionBushcraft` | Crafting upgrade kits, profession ranks | BB-NEEDED | F01; `CoA.Crafting.MaxUpgradeSteps` (`coa.conf.dist:18`) | F01 |
| `AscensionPersonalBank`, `AscensionBankVoucher`, `AscensionAccountReputation*`, `AscensionAccountProgress`, `AscensionAccountInfo` | Realm-wide bank, account reputations/progress | BB-NEEDED | F05 | F05 |
| `AscensionBazaarToken*` (3) | Bazaar Token caps/reserve | SHARED | used with `mod-ethereal-bazaar`; `coa.conf.dist:50-53` | G04 economy |
| `AscensionBloodforged*`, `AscensionBloodforging` | Bloodforged drops (disabled by default) | UNKNOWN | `Bloodforged.Enable = 0` (`coa.conf.dist:544`) | UNVERIFIED: whether it is a BB feature |
| `AscensionPvpPower*`, `AscensionPvePower*` | PvP/PvE power stats | UNKNOWN | `PvpPower.Enable`/`PvePower.Enable = 1` (`coa.conf.dist:522,532`) | UNVERIFIED: whether BB had them |
| `AscensionTierSetHarvest`, `AscensionTierTokenVendor`, `AscensionClassBundleStore`, `AscensionSpecLoot` | Tier tokens, class bundles, spec loot | UNKNOWN | no inventory row | |
| `AscensionGoldSatchels`, `AscensionRunePouches`, `AscensionConvenienceItems`, `AscensionAmmunitionData`, `AscensionBarnabusWhistle`, `AscensionFeatherOfAncients`, `AscensionThunderkeg`, `AscensionTravelPermit`, `AscensionExperimentalTeleporter` | Item scripts (gadgets, consumables, teleports) | SHARED | G04 (gadgets); not proven CoA-only | item scripts referenced by DB |
| `AscensionAdventurerCache*`, `AscensionPrestigiousCache`, `AscensionCacheRewards`, `AscensionFireLordCache`, `AscensionWelcomeWarchest`, `AscensionDailyLogin` | Caches, login rewards | UNKNOWN | `AscensionAdventurerCache.cpp:361` has a custom-class branch; `Ascension.PrestigiousCache.*` (`coa.conf.dist:827-876`) | |
| `AscensionCallboardCache`, `AscensionCallboardContracts*` | Call Board caches/contracts | BB-NEEDED | G04; `rev_20261006_40_ascension_callboard_cache_points.sql:2-4` (Bronzebeard captures) | G04 |

### 2.5 Collections, cosmetics, client protocol
| Area | What it does | Used by BB? | Evidence | Removal risk |
|---|---|---|---|---|
| `AscensionCompat` (11.8k lines), `AscensionCompatOpcodes`, `AscensionCoAConfig` | Ascension client protocol: extension opcodes, realm info (flag 7 for wcr), collections, vanity, display patches | BB-NEEDED | A01, A02, G01; `AscensionCompat.cpp:8380-8414` | the client stops working; mixed with custom-class/Wildcard code (67 refs) |
| `AscensionCollectionModelData.h`, `AscensionItemAppearanceAliases`, `AscensionCosmeticVisualRefresh`, `AscensionPepeVanity`, `AscensionCollectibleSpellData`, `AscensionTransformPresets` | Collections, transmog, vanity | BB-NEEDED | G01 | G01 |
| `AscensionClientDbcStream`, `AscensionClientHotPatch`, `AscensionClientLua`, `AscensionClientSpellPatches`, `AscensionItemAddonFile`, `AscensionChangelogCompat/Data`, `AscensionRemovedSpellActionBars` | Streams DBC rows / Lua / spell patches to the client | SHARED | `docs/coa/client-dbc-stream.md`, `client-hot-patch.md`; `CoA.SendDisplayPatches` (`coa.conf.dist:274`) | client display / tooltips |
| `AscensionCharacterSelection`, `AscensionRealmClock` | Character-select extensions, realm clock | SHARED | `CoA.CharacterSelectionEnable` (`coa.conf.dist:71`) | char select |
| `CoASpellbook` | Spellbook protocol helpers | SHARED | UNVERIFIED purpose (file has no description) | |

### 2.6 Class mechanics shared by all classes
| Area | What it does | Used by BB? | Evidence | Removal risk |
|---|---|---|---|---|
| `AscensionClassMechanics` (main), `AscensionClassTuning`, `AscensionStockCoefficients/Data`, `AscensionStockScriptShapes`, `AscensionSpellProgressionData`, `AscensionTaughtAbilityData`, `AscensionTalentReplacementData`, `AscensionTalentDataProcs`, `AscensionAuraAmounts`, `AscensionHealingStatSelectors`, `AscensionPowerTooltips`, `AscensionLiveBaselineData` | Spell parity, coefficients, contract dispatch for every class | SHARED | dispatcher `AscensionClassMechanics.cpp:1100-1125` (calls the Reborn contracts); `.agents/docs/systems/ascension-spell-parity.md` | Reborn contracts are dispatched here |
| `AscensionRacialAbilities`, `AscensionGreaterClassBuffs`, `AscensionResilientConstitution`, `AscensionConditionalCombat*`, `AscensionThreatRedirect`, `AscensionSummon{Avoidance,Damage,edEffects}`, `AscensionPerforatingShots`, `AscensionShadowfuryShadowCrash`, `AscensionTreeOfLife`, `AscensionThreeTotems`, `AscensionMercenary`, `AscensionWoollyPride`, `AscensionCreaturePreset` | Spell/aura scripts not tied to one custom class | UNKNOWN | not verified per file; `CoA.ResilientConstitution.*` (`coa.conf.dist:149-151`) | possible stock-class effects |
| `AscensionTaming*` | Taming rules + `RealmClassMask` | BB-NEEDED | `AscensionTamingData.h:132-145` (wcr mask); hunter taming | wcr pet tokens |

### 2.7 World, creatures, dungeons
| Area | What it does | Used by BB? | Evidence | Removal risk |
|---|---|---|---|---|
| `CoACreatureScaling*`, `AscensionRoamingCreatureGrids`, `CoAGuardLevel*`, `CoAGameObjectScale` | Creature health/damage scaling, monster resistance | BB-NEEDED | C03; `coa.conf.dist:101-136` | C03 |
| `AscensionEquippedGearLoot` | Creatures drop gear they wear | BB-NEEDED | C04; `docs/coa/README.md:81-121`; `coa.conf.dist:86-87` | C04 |
| `CoADungeon*` (Boss kit/spells, Completion, Loot, Normal, SpellDamage, Spoils, Tuning), `CoADungeonLoot`, `DungeonLoot`, `AscensionDungeonRelease`, `AscensionDifficultyRelease`, `AscensionRaidRelease*`, `AscensionBossControlRoles*`, `CoABossLeash`, `AscensionRaidDamageAuras`, `AscensionRaidGearData`, `AscensionRaidMarkers`, `CoAFierceBlow`, `AscensionDeadminesBosses` | Dungeon/raid difficulty, loot, tuning | BB-NEEDED | E02, E03; `coa.conf.dist:1010-1047` | E02/E03 |
| `AscensionHighRisk*`, `AscensionFelCommutation*`, `AscensionHonorableCombat*`, `AscensionGlory` | High-Risk PvP, death chests, honorable combat | BB-NEEDED | E04; `HighRisk.*` (`coa.conf.dist:364-558`) | E04 |
| `AscensionCrowsCache*` + `client-addons/CoACrowsCache` | Level-60 High-Risk event (disabled by default) | UNKNOWN | `CrowsCache.Enable = 0` (`coa.conf.dist:1068`) | |
| `AscensionArenaQueue`, `AscensionBattlegroundSpiritQueue`, `AscensionPvPVendorRelease`, `AscensionPvpTrinketHealth` | Rated solo arena, BG queue, PvP vendors | SHARED | E06; `RatedSoloArena.*` (`coa.conf.dist:387-447`) | E06 |
| `AscensionLfg*` (3), `CoALfgStartPoint`, `AscensionBotParachute` | LFG classic dungeon list, LFG objectives | SHARED | E03/E06 (LFG); UNVERIFIED BB specifics | |
| `AscensionAdventureModeRandomAggro` | Adventure Mode aggro | BB-NEEDED | D03 | D03 |
| Zone/quest content: `AscensionCainManor`, `AscensionNorthshireRuins`, `AscensionBlackwoodRifts`, `AscensionStormwindKeepDoor`, `AscensionVultureCultQuests`, `AscensionIdealsArePoisonClues`, `AscensionShadewellClues`, `AscensionQuestClues`, `AscensionCardensDiary`, `AscensionKeepersScrollZoneBuff`, `AscensionCaravanCarts`, `AscensionProvisionsSeating`, `AscensionVoidPortal*`, `AscensionAetherialReliquary*`, `AscensionWisdomball`, `AscensionRenewalContributions`, `CoAContainerTrigger` | Expanded-Azeroth scripted objects, quests, NPCs | SHARED | C01 (world package shared by all realms); Bronzebeard capture notes in `rev_20261010_98_coa_redridge_restore.sql:320-323` | C01. UNVERIFIED per item which ones BB had |
| `AscensionQuestLog*`, `AscensionQuestMarkers`, `AscensionAreaQuestOffers`, `AscensionAchievementConditions` | Quest log/markers, achievements | SHARED | QoL; F05 (achievements) | |
| `AscensionMountSpeed`, `AscensionRunSpeed`, `AscensionInnRest`, `AscensionRestingBuff`, `AscensionFlightMasters`, `AscensionTaxiGuardians`, `AscensionClosestResurrection`, `AscensionBattleResurrection` | Movement, rest, travel, resurrection QoL | SHARED | `Ascension.RunSpeedAura.Enable = 0` "opt in for Area 52" (`coa.conf.dist:316-320`); `docs/coa/battle-resurrection.md` | |
| `CoAOtherSide*` (5), `CoAVaults`, `CoABlackrockCaverns` | Custom instances / bosses (Drakmath, Embryo, Muzah; Vaults; Blackrock Caverns) | UNKNOWN | no inventory row | UNVERIFIED: whether BB had them |
| `XPHotspots*` (3) + `client/Interface/FrameXML/XPHotspots.lua` | XP hotspots (disabled by default) | UNKNOWN | `XPHotspots.Enable = 0` (`coa.conf.dist:1108-1119`); maybe A09 "Aura of Experience" (UNVERIFIED) | |
| `CoATestZoneBonus` | Test-zone XP bonus announcements | UNKNOWN | `coa.conf.dist:1056` | |
| `AscensionManastorm*` (7) | Manastorm core side | UNKNOWN | G06 open; `Ascension.Manastorm.Enable = 0` | |
| `AscensionPrestigeReset` | Prestige reset plans | BB-NEEDED | A11 | A11 |
| `AscensionFreshCharacter*` | Fresh-character checks/expectations | SHARED | used by tests/gameplay | |

### 2.8 Operations, testing, misc
| Area | What it does | Used by BB? | Evidence | Removal risk |
|---|---|---|---|---|
| `CoAScriptLoader` | Registers every CoA script (`AddCoAScripts`) | BB-NEEDED | `CoAScriptLoader.cpp:147-156,812-821` | everything; must be edited on each strip |
| `CoAGameplayTest*`, `CoAGameplay{Clock,Isolation,Placement,RaidBots,Timeline}`, `CoAProbeRelay*`, `CoABossProbe`, `CoAStatisticQuery`, `AscensionPendingStatQueries` (18 files) | Gameplay-test runtime and lab probes (disabled by default) | SHARED | `apps/coa-gameplay-test/README.md`; `CoA.ProbeRelay.Enable = 0` (`coa.conf.dist:35`) | `verify_all.py` gameplay stage (GOAL §1 harness) |
| `CoABugReport*`, `CoAPlayerTicket*` + `coa_bugreport.conf.dist` | GitHub bug-report relay, player tickets | UNKNOWN | `CoABugReport.Enable = 0`; `docs/coa/github-bug-reports.md` | ops choice |
| `CoAPtrCharacterCopy` | Live → PTR character copy over a shared auth DB | UNKNOWN | `coa.conf.dist:55-65` (off when TargetRealmID 0) | not needed for a single realm (D-001); infrastructure, not CoA content |
| `CoALevelBoostNpc` | Level-boost NPC (disabled) | UNKNOWN | `coa.conf.dist:38-41` | |
| `CoARotationAssist`, `CoARotationData.h` | `/s .rotation` assist | BB-NEEDED | G05; `coa.conf.dist:12` | G05 |
| `conf/coa.conf.dist` | All CoA keys (§5) | BB-NEEDED | | configuration |
| `conf/wildcard.conf.dist` | Wildcard synergy keys | COA-ONLY | `wildcard.conf.dist:9,32-116` | goes with Wildcard |

## 3. `apps/coa-*`

| Area | What it does | Used by BB? | Evidence | Removal risk |
|---|---|---|---|---|
| `apps/coa-tests` (198 suites) | Focused harnesses run by `verify_all.py` | SHARED | 10 wcr suites (A00-wcr-map §9) | verification; prune per strip |
| `apps/coa-gameplay-test` (4,498 scenarios) | Gameplay scenario runner + scenarios | SHARED | 25 Reborn scenarios; GOAL §1 soak/harness | verification |
| `apps/coa-dbc` | `coa-dbc-viewer`, read-only DBC JSON CLI | SHARED | CLAUDE.md inventory A03 proof uses it; `apps/coa-dbc/README.md` | A03 proof tooling |
| `apps/coa-mechanics` | Spell/quest mechanic maps | SHARED | `apps/coa-mechanics/README.md` | agent tooling |
| `apps/coa-world` | World package import/audit | BB-NEEDED | C01 proof ("world_data.py audit"); `data/coa-world/README.md` | world DB import |
| `apps/coa-world-content` | Validate/archive world content | SHARED | `apps/coa-world-content/validate_content.py` | |
| `apps/coa-spells` | Client DBC candidate generators: Ranger, Runemaster, Venomancer, Primalist, Stormbringer (wind gate, raging zephyr), plus scarlet crusader tooltip, secondary appearances | UNKNOWN | file names; most are custom-class tools, 2-3 are not | split before removal |
| `apps/coa-wildcard` | Generators for Darkmoon S10 Wildcard data | COA-ONLY | `apps/coa-wildcard/README.md:1-3` | none at runtime |
| `apps/coa-bugreport` | `relay.py` for bug reports | UNKNOWN | goes with `CoABugReport` | |

## 4. `client/`, `client-addons/`, `data/coa-world`

| Area | What it does | Used by BB? | Evidence | Removal risk |
|---|---|---|---|---|
| `client/AncientEnchantingAltars` | Addon: Outland altar map markers | BB-NEEDED | B03; `client/README.md:20` ("Altars primarily serve Free Pick and Bronzebeard") | B03 markers |
| `client/Interface/FrameXML/CoAHeirloomArmorTooltip.lua`, `CoAIntellectTooltip.lua`, `CoANamePlateCombat.lua`, `CoASpecBuildMemory.lua`, `CoASpellbookHighlight.lua` | FrameXML client fixes (+ `client/test_*.py`) | SHARED | `docs/coa/client-heirloom-armor-tooltip.md`, `client-spec-build-memory.md` | B04 tooltip, spec memory. Must ship via our feed (D-011) |
| `client/Interface/FrameXML/XPHotspots.lua` | Hotspot map display | UNKNOWN | goes with `XPHotspots*` | |
| `client-addons/CoACrowsCache` | Crow's Cache addon | UNKNOWN | `client-addons/CoACrowsCache/README.md:1-12` | |
| `data/coa-world` (`coa-world-20260912.zip` 93 MB, `baseline.json`) | World DB package: all world templates incl. Reborn data | BB-NEEDED | C01, A04 (`playercreateinfo.sql` inside); `docs/coa/README.md:75-79` | an empty world DB cannot be built. Holds CoA-class rows too; strip with migrations, not by editing the package (hashes) |

## 5. CoA-specific config keys (`src/server/coa/conf/coa.conf.dist`, 1,119 lines)

| Key group (line) | What | Used by BB? | Evidence |
|---|---|---|---|
| `CoA.Enable` (8), `CoA.AllowRemoteClients` (24), `CoA.FirstExtensionOpcode/LastExtensionOpcode` (284-285), `CoA.LogConsumedPackets` (44), `CoA.SendDisplayPatches` (274), `CoA.ClientDbcDirectory` (280), `CoA.ClientBooleanConfigs/IntegerConfigs` (350-351) | Client protocol | BB-NEEDED | CLAUDE.md §7 (remote clients) |
| `CoA.ClassModel` (314), `CoA.RealmType` (302), `CoA.GameModeMask` (338), `CoA.MapClass10ToWarrior` (29) | Realm model | BB-NEEDED | A02, G01; A00-wcr-map §1 |
| `CoA.RotationAssist.Enable` (12) | Rotation assist | BB-NEEDED | G05 |
| `CoA.Crafting.MaxUpgradeSteps` (18) | Upgrade kits | BB-NEEDED | F01 |
| `CoA.CreatureScaling.*` (101-123), `CoA.MonsterResistance.*` (133-136), `CoA.EquippedGearLoot*` (86-87) | Creature overhaul | BB-NEEDED | C03, C04 |
| `CoA.QuestLevelScaling*` (232-236), `CoA.ItemScaling*` (244-262 incl. `RebornArmor`) | Scaling | BB-NEEDED | B05 |
| `CoA.RulesetLoginDefault`, `CoA.Ruleset.DisableLevelScaling` (211-216), `HighRisk.*` (364-376, 474-558) | Hybrid Risk | BB-NEEDED | E04 |
| `CoA.CharacterSelection*` (71-76), `CoA.AutoCollectAppearances` (79), `CoA.UnlockLocalAppearanceCatalog`, `CoA.AppearanceCatalogPerCategory`, `CoA.UnlockAllVanity`, `CoA.StarterVanityItems` (166-179), `CoA.CollectionsForBots`, `CoA.RandomBotAccountPrefix` (160-161) | Collections | SHARED | G01 |
| `CoA.AllowLearnedSpellDelivery` (183), `CoA.LearnOwnedCompanions` (187), `CoA.MaxRidingFromStart` (191), `CoA.LegacyMountFlight` (203), `CoA.GatherNodes.*` (222-225), `CoA.AutoProgression` (269) | QoL / progression | SHARED | A07 (auto-progression interplay UNVERIFIED) |
| `CoA.ClassLevelSixtyStats.Enable` (143) | Base stats for classes 12-32 | COA-ONLY | comment at `coa.conf.dist:138-142` |
| `CoA.ResilientConstitution.*` (149-151) | Class passive 552011 | UNKNOWN | |
| `CoA.BazaarTokens.*` (50-53) | Token caps | SHARED | G04 economy |
| `CoA.PtrCopy.*` (63-65) | PTR copy | UNKNOWN | single realm (D-001) |
| `CoA.LevelBoostNpc.*` (38-41), `CoA.ProbeRelay.*` (35-36), `CoA.TestZoneBonus.*` (1056) | Lab / dev | UNKNOWN | |
| `Ascension.Manastorm.Enable` (290) | Manastorm | UNKNOWN | G06 |
| `Ascension.RunSpeedAura.Enable` (320) | 15% run speed, "opt in for Area 52" | UNKNOWN | comment at `coa.conf.dist:316-319` |
| `RatedSoloArena.*` (387-447), `Ascension.PvPVendors.ReleaseStage` (461) | Arena/PvP | SHARED | E06 |
| `PvpPower.Enable`, `PvePower.Enable` (522, 532) | Power stats | UNKNOWN | |
| `Bloodforged.*` (544-817) | Bloodforged drops | UNKNOWN | |
| `Ascension.PrestigiousCache.*` (827-876), `Ascension.CallboardCache.*` (904-945), `CoA.CallboardContracts.*` (957-1000) | Caches / Call Board | SHARED | G04 |
| `CoA.DungeonTuning/DungeonNormal/FierceBlow.*` (1010-1047) | Dungeons | BB-NEEDED | E03 |
| `CrowsCache.*` (1068-1107) | Crow's Cache | UNKNOWN | |
| `XPHotspots.*` (1114-1119) | Hotspots | UNKNOWN | |
| `wildcard.conf.dist` `Wildcard.*` | Wildcard | COA-ONLY | §2.3 |
| `coa_bugreport.conf.dist` `CoABugReport.*` | Bug reports | UNKNOWN | |

## 6. Inventory row → owning areas

| Row | Owning areas (this file) | Note |
|---|---|---|
| A01 | authserver realm card from `RealmCards.*` (`src/server/apps/authserver/authserver.conf.dist:287-`, set via `server/conf/authserver.overrides.conf`); `AscensionCompat` SendRealmInfo; `src/test/server/shared/Realms/RealmCardTest.cpp:44-46` | |
| A02 | `AscensionFreepick` (`ReadRealm`), `AscensionCompat` flag 7, `CoA.ClassModel` | |
| A03 | `AscensionWarcraftReborn*`, SpellMgr twin helpers (core), `data/coa-world`, wcr SQL | DataDir/dbc must be the Ascension set |
| A04 | `data/coa-world` `playercreateinfo` + `rev_20260917_02` | not realm-gated |
| A05 | `AscensionWarcraftReborn<Class>`, `AscensionCoATalentData/State`, `AscensionSpecialization` | |
| A06 | `AscensionWarcraftReborn.cpp` (`BuildTrainers`), `mod-spellbook` | spellbook stock-class coverage UNVERIFIED |
| A07 | `AscensionWarcraftReborn.cpp:395-401` | `CoA.AutoProgression` interplay UNVERIFIED |
| A08 | **no owner**: needs a config/code decision (`CharacterCreating.Disabled.ClassMask`) | surprise |
| A09 | `mod-dynamic-xp`, `mod-destiny-weaver`; maybe `XPHotspots*` | UNVERIFIED Aura-of-Experience owner |
| A10 | core `MaxPlayerLevel` → `Realm.Ruleset` (`AscensionFreepick.cpp:52-53`) and realm-info ruleset (`AscensionCompat.cpp:8399-8401`) | |
| A11 | `mod-coa-prestige`, `AscensionPrestigeReset`, `AscensionWarcraftReborn` (`ResetActiveTalents`, `ForgetClassSpellsAbove`) | |
| B01 | `AscensionMysticEnchant*`, `AscensionFreepick` (altar flag), `mod-worldforged-upgrades`, wcr ME SQL | |
| B02 | `AscensionMysticEnchant*`, `AscensionWarcraftRebornScrollShops`, `mod-worldforged-upgrades` | |
| B03 | `client/AncientEnchantingAltars`, `rev_20261006_00_ancient_enchanting_altars.sql` | |
| B04 | `AscensionHeirloomWeaponStore`, `CoAHeirloomArmorTooltip.lua` | |
| B05 | `AscensionItemScaling*` group, `AscensionQuestScaling` | |
| B06 | `mod-destiny-weaver` | |
| C01 | `data/coa-world`, zone/quest content group, `apps/coa-world` | |
| C02 | `mod-worldforged-pickups`, `mod-worldforged-upgrades` | |
| C03 | `CoACreatureScaling*`, `CoA.MonsterResistance.*` | |
| C04 | `AscensionEquippedGearLoot` | |
| C05 | `mod-coa-raid-difficulty` (`boss_world_coa.cpp`, `boss_world_custom_coa.cpp`), world DB | |
| D01–D03, D05 | `mod-coa-challenges`; D03 also `AscensionAdventureModeRandomAggro`; D05 also `mod-coa-raid-difficulty` | |
| D04 | `CoAChallenges.ChallengeCreatorEnabled` (client flag) | UNVERIFIED server side |
| E01 | `mod-coa-mythic-plus` | |
| E02 | `mod-coa-raid-difficulty`, `CoADungeon*`/raid group | |
| E03 | `CoADungeon*`, `AscensionLfg*` | |
| E04 | `AscensionHighRisk*`, `AscensionRulesets`, `AscensionFelCommutation*`, `mod-ascension` (high-risk chests SQL) | |
| E05 | `mod-cfbg` + core `AllowTwoSide.*` | |
| E06 | core BG/arena, `AscensionArenaQueue`, `mod-war-games` | |
| E07 | **none found**: MISSING | |
| F01 | `AscensionUpgradeKits`, `AscensionProfessionRanks`, `CoA.Crafting.MaxUpgradeSteps` | |
| F02 | `mod-woodworking`, `mod-portable-sawmill` | |
| F03 | `mod-book-of-artisans`, `mod-craftsmans-codex` | |
| F04 | `mod-item-recovery` | |
| F05 | `AscensionPersonalBank`, `AscensionAccountReputation*`, `AscensionAccountProgress`, `mod-ascension` SQL | |
| G01 | `AscensionCompat`, collections group, `CoA.RealmType` | |
| G02 | **none found** (client option?) | UNVERIFIED |
| G03 | `mod-path-to-ascension` | |
| G04 | `mod-portablemail`, `mod-scrolls-of-retreat`, `mod-teleport-actionbar`, `mod-treasure-keeper`, `mod-hero-call-board`, `mod-battlehorn` (+ `mod-ethereal-bazaar`), `mod-coa-change-potions`, `mod-coa-titan-scrolls`, Call Board group, item-script group | |
| G05 | `CoARotationAssist` | |
| G06 | `mod-manastorm-endless`, `AscensionManastorm*` | decision open |

## 7. Other areas that differ from stock AC (not classified as removal units)

These areas differ from stock but are not removal units. They are SHARED framework.
`src/server/game` + `src/server/scripts` (twin helpers, Reborn special cases, CoA class IDs in `SharedDefines.h`), `src/test/`, `tools/` (`verify_all.py`,
`check_*.py`), `docs/coa/` (44 docs: 17 `*-completion.md` are custom-class only), `.agents/`, `changelog.d/`, `env/`, `data/sql/updates/pending_db_*` (2,643 world files).
UNVERIFIED: the size of the diff against upstream AzerothCore. The local clone has no `upstream` refs fetched, so that diff was not measured.

## Verification/Fix (batch 8, 2026-11-12)
- `mod-skinpeelerquest` (row above, UNKNOWN): evidence says it did not exist on live Bronzebeard. First commit
  e9a2ad7b1 on 2026-10-28 ("feat(CoA/Quests): ship the apex boss scripts", CoA #9758), after the 2026-09-04 shutdown;
  none of its creatures 9916211-9916224, quests 17839/17844, hide items 1009302-1009304 or the names Skinpeeler,
  Nytharos, Vaelthara is in the warcraft-reborn client caches or refs/bronzebeard-live. Proposed **N/A-BB** (owner to
  confirm); its 109 scenarios moved to the scope group `na-bb` (`docs/evidence/P10-batch8-skinpeeler.txt`).
- `mod-manastorm-endless` (OFF on Bronzebeard): with `Manastorm.ClientMode = 2` the bridge resent SMSG_COA_CONFIG at
  every login although Manastorm is disabled. Fixed in core 4e85c394e (resend only while native Manastorm is enabled;
  the login snapshot still carries the false CONFIG_MANASTORM_* flags, so mode 2 hides the same UI). Proven by
  `login-native-account-state` and `auction-deposit-rate-7446` (`docs/evidence/P10-batch8-triage.txt`).
