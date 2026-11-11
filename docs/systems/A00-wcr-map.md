# A00 — Warcraft Reborn (wcr) code map

Every place in the core that branches on Warcraft Reborn, at `bronzebeard/main` = `4c4549305` (CoA main, D-013).
All paths are relative to `core/azerothcore-wotlk-coa/`. Method: `git grep` / Read only (nothing built or run).
Search terms: `WarcraftReborn`, `IsRebornPlayer`, `IsRebornCharacter`, `ClassModel`, `wcr`, `RebornSpell`,
`SpellTwin*`, `*OrTwin`, `REBORN_*_OFFSET`, `Reborn`, `Bronzebeard`.

## Summary

- **One switch.** `CoA.ClassModel` is read as an exact, case-sensitive string in **five** independent places
  (§1). `"wcr"` is the only value that turns on Warcraft Reborn. Any other value (`"WCR"`, a typo, an empty string)
  quietly gives a non-Reborn realm.
- **Two runtime flags, and they can disagree.** `AscensionFreepick::Reborn` (set from the config alone) and
  `AscensionWarcraftReborn::RebornRealm` (set from the config, then cleared when the Reborn DBC data fails to
  load). Mystic Enchants, the Guardian scroll stores and Prestige use the first flag. Trainers, auto-learn and
  scroll shops use the second. If the DBCs fail, the realm is half Reborn (§3.3).
- **Reborn spells are ordinary `Spell.dbc` rows** (stock ID + 1,100,000) loaded by the stock DBC loader. The wcr
  code adds: rank ladders, trainer lists, auto-learn, the "twin" mapping (so stock scripts and DB rows apply to
  Reborn copies), class contracts and per-class spell scripts. If the client DBC tables the wcr code reads are
  missing, the log has `Warcraft Reborn class spells are unavailable: their client DBCs did not load`.
- **Death Knight (class 6) is treated as a Reborn class everywhere in code** (§5). Nothing on the server stops a DK
  from being created on a wcr realm. Inventory row A08 ("DK not creatable") is **not enforced by the server**.
- **Race/class combos are not wcr-specific** (§6). The server allows exactly what is in `playercreateinfo`: the
  stock 3.3.5a pairs plus 12 extra stock-class pairs from `rev_20260917_02`, the same on every realm type.
- About 95 SQL migrations are wcr-specific (§7). They are all in `data/sql/updates/pending_db_world/` and all
  keyed to Reborn spell/creature IDs, so they do nothing on a coa realm.

---

## 1. Where `CoA.ClassModel` is read

| # | path:line | Reads | wcr realm | coa realm (default `"coa"`) |
|---|---|---|---|---|
| 1 | `src/server/coa/AscensionFreepick.cpp:35-56` `ReadRealm()` | `CoA.RealmType` (space-separated `live/seasonal/league/ptr/development`, default live; line 38-48) and `CoA.ClassModel` (line 49-51) | `Realm.WarcraftReborn = true`, `ConquestOfAzeroth = false` | `ConquestOfAzeroth = true` |
| | same, line 52-53 | `MaxPlayerLevel` → `Ruleset` 0 (≤60) / 1 (≤70) / 2 | same | same |
| 2 | `src/server/coa/AscensionFreepick.cpp:566-583` `AscensionFreepickWorld::OnStartup` | `ReadRealm()` + a second read of `CoA.ClassModel == "hero"` (line 574) | `Reborn = true` (575); `MysticAltars = true` unless `CoAChallenges.GameModes.Realm` contains `WildCard` (576-577); loads the free-pick catalog (580) | game event **195** "CoA class trainers" starts (578-579); no catalog load; `MysticAltars = false` |
| 3 | `src/server/coa/AscensionCompat.cpp:544-545` (config cache `CLASS_MODEL`) → `SendRealmInfo` `:8380-8414` | `CLASS_MODEL` | `SMSG_REALM_INFO` creation flag byte **7** = 1 (`REALM_CREATION_FLAG_WARCRAFT_REBORN`, `:240`; set at `:8396-8397`). This is what makes the client show the 9-class picker. Ruleset sent from MaxPlayerLevel (`:8399-8401`). Log line `Realm info sent to …: type …, class model wcr` (`:8412-8414`) | flag byte **6** = 1 (`:8394-8395`) → CoA 21-class picker |
| 3b | `src/server/coa/AscensionCompat.cpp:8149-8152` `RealmClassMask()` → `AscensionTamingData.h:132-145` | `CLASS_MODEL` | mask = classes 1-9 + 11 (**includes 6, DK**). Used to decide which cosmetic pet tokens are available here (`AscensionCompat.cpp:8158-8166`) | classes 12-32 |
| 4 | `src/server/game/Handlers/ReferAFriendHandler.cpp:451-466` `RecruitRewardRealmMask()` | `CoAChallenges.GameModes.Realm` then `CoA.ClassModel` | RAF reward mask **4** (matches `recruit_rewards.realm_mode_mask`, `data/sql/updates/pending_db_world/rev_1792421272479435400.sql:4`) | mask 1 |
| 5 | `src/server/coa/AscensionWarcraftReborn.cpp:110,120,154` (via `AscensionFreepick::ReadRealm()`) | `ReadRealm().WarcraftReborn` | loads twins, namesakes, rank chains (§3) | returns empty lists; Reborn code is off |

Config template: `src/server/coa/conf/coa.conf.dist:304-314` (`"coa"` default, `"wcr"` = Warcraft Reborn, `"hero"` = free-pick
Hero). Related keys: `CoA.MapClass10ToWarrior = 1` (`coa.conf.dist:26-29`, used at
`src/server/game/Handlers/CharacterHandler.cpp:283-290`: client class 10 becomes a warrior shell. A Reborn client never sends
class 10, so this does nothing on wcr). `CoA.RealmType` (`coa.conf.dist:292-302`): the vanity catalogue needs at least one
active realm type (G01).

**Unknown values:** `Visible()` (`AscensionFreepickRules.cpp:225-238`) treats a realm that is neither coa nor wcr as a
Hero realm (`heroRealm`, line 231). `RealmClassMask` falls back to Hero only (`AscensionTamingData.h:141-142`).
`SendRealmInfo` sets neither flag 6 nor flag 7.

## 2. The realm flags and the "is this a Reborn character" predicates

| Predicate | path:line | True when | Notes |
|---|---|---|---|
| `AscensionFreepick::IsRebornCharacter` | `AscensionFreepick.cpp:265-269` | `Reborn` (config only) and class 1..11, not 10 | includes DK (6). Not cleared when the Reborn DBCs fail |
| `AscensionFreepick::HasFreepickBuild` | `AscensionFreepick.cpp:271-274` | free-pick Hero, **or** the above | gates the CA build/spec UI: `AscensionCompat.cpp:1800,1833,2419,2451`, `AscensionBuildCreator.cpp:419`, `modules/mod-coa-prestige/src/CoAPrestige.cpp:529,1058` |
| `AscensionFreepick::RealmOffersMysticAltars` | `AscensionFreepick.cpp:255-258` | (`hero` or `wcr`) and not Wildcard | gates Mystic Enchants (B01/B02): `AscensionMysticEnchant.cpp:1010,1115,1161`, vanity withholding `AscensionCompat.cpp:6596-6600`, Guardian altar store `modules/mod-worldforged-upgrades/src/WorldforgedGuardian.cpp:105` |
| `AscensionWarcraftReborn::IsRebornPlayer` (internal) | `AscensionWarcraftReborn.cpp:30-38` | `RebornRealm` (config, cleared on DBC failure) and `StockClass` = class 1..11, not 10 | includes DK (6) |
| `AscensionWarcraftReborn::IsRebornCharacter` (public) | `AscensionWarcraftReborn.cpp:429-432`, declared `AscensionWarcraftReborn.h:13` | non-null player and `IsRebornPlayer` | callers: `AscensionWarcraftRebornScrollShops.cpp:42`, `CoAPrestige.cpp:526`, `WorldforgedGuardian.cpp:100,125,200` |
| `AscensionFreepickRules` `StockClass` | `AscensionFreepickRules.cpp:99-102` | class 1-9 or 11 | used by `ClassAdmits` (`:240-253`): catalog rows of a "Stock" class type admit these classes |
| `AscensionMysticEnchantRules` `IsStockClass` / `IsConquestOfAzerothClass` | `AscensionMysticEnchantRules.cpp:376-384` | 1-9,11 / 12-32 | `QualityOf` (`:386-389`): stock classes use `MysticEnchant.dbc` field 4 **RebornQuality**, CoA classes use field 3 (`:91-92,120-121`) |

Catalog visibility (`AscensionFreepickRules.cpp:225-238`): a row is hidden only when **all three** class-type checks
(Hero, CoA, Stock) mismatch the realm (line 232-234). Then it is shown if one of its realm columns (live/seasonal/league/ptr/
dev) matches `CoA.RealmType`. UNVERIFIED: whether this "all three must mismatch" condition is intended. As written, a CoA-class
row whose `ConquestOfAzeroth` flag is false would be visible on wcr. `ClassAdmits` still filters by class, so the effect is
probably nil.

## 3. Loading Reborn data (startup order)

### 3.1 Where the spell records come from
Reborn spells are stock IDs + `REBORN_SPELL_OFFSET = 1100000` (`AscensionWarcraftRebornRules.h:19`). Crossover Mystic
Enchants are at + `1300000` (`:20`). They are rows of the server's `DataDir/dbc/Spell.dbc` and enter `sSpellMgr`
through the stock `LoadSpellInfoStore` (`src/server/game/World/World.cpp:406-407`). The wcr code adds no spell loader of its own.
If the DBC set is stock, the Reborn spell IDs simply don't exist: `RebornSpell()` (`AscensionWarcraftRebornRules.cpp:252-256`)
and `Exists()` (`AscensionWarcraftReborn.cpp:40-43`) then fall back to the stock ID. **No error is logged for this case.**
Only the wcr tables below log an error.

### 3.2 Hook order in `World::SetInitialWorldSettings` (`src/server/game/World/World.cpp:406-421`)
1. `LoadSpellInfoStore` (407)
2. `LoadSpellTwins(false)` (412) → callback `AscensionWarcraftReborn::LoadTwins(false)` (`AscensionWarcraftReborn.cpp:115-127`):
   on wcr, `SpellTwins()` (`AscensionWarcraftRebornRules.cpp:329-346`) pairs every stock spell with the +1.1M (and +1.3M crossover)
   record that has the same name, effects and auras. On a **seasonal** realm it also adds Mystic Enchant twins (`EnchantTwins`, `:71-106`).
   Namesakes (same name, different layout, `SpellNamesakes` `:348-359`) come from `LoadNamesakes` (`AscensionWarcraftReborn.cpp:108-113`).
3. `LoadSpellInfoCorrections` (415). Note `SpellInfoCorrections.cpp:25-26`: crossover enchants are skipped so stock corrections don't undo them.
4. `LoadSpellRanks` (418), then `LoadAddedSpellRanks` (419) → callback `LoadRankChains` (`AscensionWarcraftReborn.cpp:152-166`):
   - sets `CurrentRealm`/`RebornRealm` (154-155); on a non-wcr realm, returns at once (156-157).
   - `LoadData` (`AscensionWarcraftRebornRules.cpp:153-214`) reads, through `ClientDBC` from `GetClientDBCPath()` = `sDBCPath` =
     `DataDir/dbc/` (`src/server/game/DataStores/DBCStores.cpp:729-732`):
     `CharacterAdvancement.dbc`, `CharacterAdvancementClassTypes.dbc`, `CharacterAdvancementEssence.dbc` (via
     `AscensionFreepick::LoadCatalog`, `AscensionFreepickRules.cpp:182-222`), `SpellRank.dbc`, `NPCTrainer.dbc`, `SkillLineAbility.dbc`.
     Success logs `Warcraft Reborn: N rank ladders, M trainer spells` (`:212`).
   - **On failure:** `LOG_ERROR("coa", "Warcraft Reborn class spells are unavailable: their client DBCs did not load")`
     (`AscensionWarcraftReborn.cpp:160`), and `RebornRealm = false` (161).
   - On success: `ApplyStockProficiencies()` (`:142-150`) rewrites the `SkillLineAbility`/`SkillRaceClassInfo` class masks of 21 weapon/armor
     proficiencies for the 9 original classes (`AscensionWarcraftRebornRules.cpp:66-126`; `ORIGINAL_CLASSES` at `:75` excludes DK).
5. `LoadSpellTwins(true)` (420) → `LoadTwins(true)`: later-rank twins (`RankTwins`, `AscensionWarcraftRebornRules.cpp:361-384`), only if `RebornRealm`.
6. Then twin data is copied in `SpellMgr` (`CopyToSpellTwins`, `src/server/game/Spells/SpellMgr.cpp:1547`, used at `:1605` cooldown overrides,
   `:2030` cones, `:2526` spell_proc, `:2724` bonus data, `:2775` threat, `:2813` mixology; pet auras `:2903-2905`; spell requirements `:1755-1768`).
7. WorldScript `OnStartup`: `AscensionWarcraftRebornWorld` (`AscensionWarcraftReborn.cpp:416-426`) runs `BuildTrainers()` (`:192-224`) when `RebornRealm`
   → log `Warcraft Reborn: N class trainers teach Reborn spells`. `AscensionFreepickWorld` (`AscensionFreepick.cpp:571-582`) loads the catalog a second time
   and on failure logs `Free-pick Character Advancement is unavailable: its client DBCs did not load` (`:581`).

### 3.3 Failure modes (what the log shows)
| Situation | Log | Effect |
|---|---|---|
| wcr, full Ascension DBC set | `Loaded N free-pick advancement entries…` (`AscensionFreepickRules.cpp:217-218`), `Warcraft Reborn: N rank ladders…`, `…class trainers teach Reborn spells` | full Reborn |
| wcr, CA/SpellRank/NPCTrainer/SkillLineAbility missing | **`Warcraft Reborn class spells are unavailable…`** and `Free-pick Character Advancement is unavailable…` | `RebornRealm=false`: no Reborn trainers, no auto-learn, no scroll shops. **But** `AscensionFreepick::Reborn` stays true, so the CA build UI, Mystic Altars and Prestige still treat characters as Reborn. Twins from step 2 are still loaded (they use `ReadRealm()`, not `RebornRealm`) |
| wcr, `CharacterAdvancementEssence.dbc` has no Hero (class 10) rows | same two errors | `LoadCatalog` returns false unless the **Hero** essence budget is present (`AscensionFreepickRules.cpp:221`). Even a pure-Reborn realm needs the Hero rows |
| wcr, stock `Spell.dbc` | no wcr error | Reborn IDs don't exist; trainers fall back to stock IDs. UNVERIFIED: whether other code logs errors for missing 11xxxxx IDs in SQL (`spell_script_names`, `spell_proc` …). Stock AC normally does |

## 4. Runtime behaviour on a wcr realm

### 4.1 `AscensionWarcraftReborn.cpp` (registered by `AddAscensionWarcraftRebornScripts`, `:523-537`, called from `CoAScriptLoader.cpp:812`)
| Function | Lines | wcr | coa |
|---|---|---|---|
| `AscensionWarcraftRebornPlayer::OnPlayerLogin` | 382-393 | learns class skill lines ≥ 11000 (`LearnClassSkills` 248-256), outfit weapon skills (258-272), starting spells, automatic spells for the level, granted spells (Dark Apotheosis etc., `Grants()` `AscensionWarcraftRebornRules.cpp:136-145`). On first login it swaps action-bar spells to Reborn IDs (`UseRebornSpellsOnActionBars` 280-296) | return |
| `OnPlayerLevelChanged` | 395-401 | learns automatic spells up to the new level (A07) | return |
| `OnPlayerLearnSpell` / `OnPlayerForgotSpell` | 403-413 | grant/remove linked spells | return |
| `TrainerFor` → `Trainer::SetClassTrainerFor` | 226-232, 536 | class trainers serve the Reborn list built by `TrainerSpells` (`AscensionWarcraftRebornRules.cpp:258-327`: stock rows retargeted to +1.1M, plus missing Reborn abilities of the class skill lines, priced from the trainer's own level bands; A06) | stock trainer |
| `StartLevel` | 274-278 | DK uses `StartHeroicPlayerLevel`, others `StartPlayerLevel` | n/a |
| `ResetActiveTalents`, `ForgetClassSpellsAbove` | 434-479 | used by Prestige (A11) | return 0 / empty |
| `AscensionWarcraftRebornScriptTwinCasts::ResolveSpellCast` | 501-521 | while a stock script runs for a Reborn twin, a cast of a stock ID is redirected to its twin | no twins loaded → no-op |
| `spell_ascension_reborn_proc_trigger_spell`, Dark Apotheosis scripts | 331-374, 482-499 | bound by `spell_script_names` (§7) | Reborn IDs absent/unused |

### 4.2 Other wcr files in `src/server/coa/`
| File | What | Realm gate |
|---|---|---|
| `AscensionWarcraftRebornRules.{h,cpp}` | pure rules: offsets, proficiencies, ladders, trainer lists, twins/namesakes | `TrainedAbility` checks `realm.WarcraftReborn` (`.cpp:43-50`) |
| `AscensionWarcraftRebornConditions.cpp` | `UnitScript`/`AllSpellScript` for Reborn talents whose condition is not in the DBC (Molten Fury, Hunting for Sport, Rend and Tear, Noxious Stings, Improved Insect Swarm, Point of No Escape, Improved Blizzard; `:12-26`, `:55-111`) | none. They look for Reborn aura IDs, so they do nothing on coa. They run on every damage event on every realm (cost only) |
| `AscensionWarcraftReborn{Warrior,Paladin,Hunter,Rogue,Priest,Shaman,Mage,Warlock,Druid}.{h,cpp}` | per-class `SpellScript`s/`AuraScript`s (e.g. Warrior `:245-255`, Shaman `:326-337`) and `Apply…Contracts(SpellInfo*)`, which fix Reborn SpellInfo at load. Each contract returns early when `Id < REBORN_SPELL_OFFSET` (e.g. `AscensionWarcraftRebornWarrior.cpp:223-227`) | ID-gated, so a no-op on coa. Contracts are called from `ApplyAscensionClassMechanics` (`AscensionClassMechanics.cpp:1100-1121`), which runs for every spell (`AscensionCompat.cpp:10501`). Script registrations are in `CoAScriptLoader.cpp:147-156,812-821` |
| `AscensionWarcraftRebornScrollShops.cpp` | adds a "Mystic Scrolls" gossip option to the player's own class trainer → vendor 9781022-9781030 (`:28-38`, `:40-51`, `:59-86`). Registered at `CoAScriptLoader.cpp:388,695` | `AscensionWarcraftReborn::IsRebornCharacter` (`:42`) |
| `AscensionMysticEnchantScripts.cpp:58,196,757-810,902`, `AscensionMysticEnchantMechanics.cpp:642,773,808,930` | Mystic Enchant effects that name Reborn spells (Reborn Clearcasting 1116870, Reborn Sprint ranks) or use twin lookups | ID-gated |
| `AscensionHero{Warrior,Rogue,Hunter,BloodlettersRhythm}.cpp` (`:49`, `:89`, `:48`, `:30`) | Hero (class 10) scripts that call `GetSpellTwinSource` so they also match twins | ID-gated |
| `AscensionWildcardDeconstruct.cpp:31`, `AscensionWildcardReconstruction.cpp` (7 twin calls) | Wildcard scripts that use twin lookups | Wildcard only |
| `AscensionCompat.cpp:240,8396-8397` | realm-info flag 7 (§1) | config |
| `AscensionCollectionModelData.h:4038,4515` | "Reborn Book of Ascension" 80054 and "Warcraft Reborn Book of Ascension" 108586 collectible models | data only |

### 4.3 Core (`src/server/game`, `src/server/scripts`): the spell-twin helpers
These are general mechanisms. They work only when twins were loaded (wcr, or seasonal for enchant twins). With no twins they return the stock ID, so coa behaves like stock.
| Helper | Defined | Behaviour |
|---|---|---|
| `SpellMgr::SetAddedSpellRanks / SetSpellTwins / SetSpellNamesakes` | `src/server/game/Spells/SpellMgr.h:863-872` | callback slots the wcr code fills (`AscensionWarcraftReborn.cpp:533-535`) |
| `SpellMgr::LoadSpellTwins`, `LoadAddedSpellRanks` | `SpellMgr.cpp:1561`, `:1514` | §3.2 |
| `SpellMgr::GetSpellTwinSource(id)` | `SpellMgr.cpp:1611` (two hops: crossover → Reborn → stock, `:1613`) | stock ID behind a twin/namesake |
| `SpellMgr::GetSpellTwinFor(stock, related)` | `SpellMgr.cpp:1666` (Reborn fallback `+REBORN_TWIN_OFFSET` at `:1675-1676`; `REBORN_TWIN_OFFSET` `:44`) | the twin of `stock` that goes with `related` |
| `Push/PopScriptTwin`, `GetRunningScriptTwin`, `GetScriptTwinOf` | `SpellMgr.h:882-885`; pushed in `SpellScript.cpp:367-375,974-984` | records which twin a stock script runs for |
| `Unit::HasAuraOrTwin`, `GetAuraOfRankedSpellOrTwin`, `GetAuraEffectOfRankedSpellOrTwin`, `RemoveAurasDueToSpellOrTwin` | `src/server/game/Entities/Unit/Unit.h` (4 decls), `Unit.cpp` (27 uses) | aura lookups that match any relative |
| `Player::HasSpellOrTwin` | `src/server/game/Entities/Player/Player.cpp:4345` | |
| `REBORN_CREATURE_OFFSET` / `GetStockPetEntry` | `src/server/game/Entities/Pet/PetDefines.h:135-143` | Reborn summons (creature 1100000+entry) behave as the stock pet |
| Reborn-specific comments/special cases | `Unit.cpp:2102` (Iron Guard), `:5002` (Fire Walk With Me), `:9543`, `:17833`; `SpellInfo.cpp:3059`; `SpellAuras.cpp:1868,1987`; `SpellEffects.cpp:4215`; `Player.cpp:7338`; `LocalLevelScaling.h:397` (RebornArmor) | Reborn Mystic Enchant / talent special cases, mostly ID-gated |

Twin-helper call counts outside `src/server/coa` (`git grep -c`): `Unit.cpp` 27, `SpellMgr.cpp` 25, `SpellEffects.cpp` 20, `SpellAuras.cpp` 19, `Spell.cpp` 10,
`SpellAuraEffects.cpp` 7, `spell_shaman.cpp` 19, `spell_warrior.cpp` 18, `spell_paladin.cpp` 12, `spell_warlock/priest/mage.cpp` 9 each,
`spell_hunter/druid.cpp` 8 each, `spell_rogue.cpp` 5, `spell_dk.cpp` 5. Reborn-only script: `spell_warl_drain_soul_reborn` (`spell_warlock.cpp:1282-1305,1877`).
Background doc: `.agents/docs/systems/warcraft-reborn-spell-twins.md`.

**False positives** (Bronzebeard = NPC family name, not the realm): `boss_moira_bronzebeard.cpp`, `HallsOfStone/brann_bronzebeard.cpp`, ICC gunship/Saurfang (Muradin),
`zone_ironforge.cpp`, Ulduar Algalon/Brann, and most `bronzebeard` hits in `data/sql/archive` and `updates/db_world`.

### 4.4 Config keys that matter for wcr
| Key | path:line | wcr effect |
|---|---|---|
| `CoA.ClassModel` | `coa.conf.dist:314` | §1 |
| `CoA.ItemScaling.Native.RebornArmor = 1` | `coa.conf.dist:258-262` | every class except Hero gets the ladder's "reborn armor" column / `ItemAddon.dbc` reborn armor. **Not** realm-gated |
| `CoA.AutoProgression = 0` | `coa.conf.dist:264-269` | UNVERIFIED how it interacts with the wcr auto-learn in `OnPlayerLevelChanged` (that code does not read it) |
| `CoAChallenges.GameModes.Realm` | `modules/mod-coa-challenges/conf/mod-coa-challenges.conf.dist:84` | containing `WildCard` turns Mystic Altars off (`AscensionFreepick.cpp:576-577`) and switches the RAF mask to 8 |
| `CoA.MapClass10ToWarrior` | `coa.conf.dist:29` | harmless on wcr (no class-10 creation) |
| `wildcard.conf.dist:9` | comment: Wildcard uses `CoA.ClassModel = "hero"` | n/a |

## 5. Death Knight (class 6) handling

| Place | path:line | DK treatment |
|---|---|---|
| `AscensionWarcraftReborn` `StockClass` | `AscensionWarcraftReborn.cpp:30-33` | 1..11 except 10 → **DK is a Reborn player** (auto-learn, Reborn trainers, Prestige reset) |
| `StartLevel` | `AscensionWarcraftReborn.cpp:274-278` | DK starting spells use `StartHeroicPlayerLevel` (default 55, `worldserver.conf.dist:2094`) |
| `AscensionFreepick::IsRebornCharacter` | `AscensionFreepick.cpp:265-269` | includes DK |
| `AscensionFreepickRules` `StockClass` | `AscensionFreepickRules.cpp:99-102` | includes 6 |
| `RealmClassMask(wcr)` | `AscensionTamingData.h:138-140` | includes 6 |
| `ORIGINAL_CLASSES` proficiency mask | `AscensionWarcraftRebornRules.cpp:66-75` | **excludes** DK (0x20). DKs keep stock proficiency masks |
| Scroll shops | `AscensionWarcraftRebornScrollShops.cpp:28-38` | 9 entries, none for DK → no shop |
| Guardian Reborn scroll stores | `WorldforgedGuardian.cpp:76` | 9 stores, none for DK |
| Character creation | `CharacterHandler.cpp:377-390,469-540` | **only stock AC heroic-class rules**: `HeroicCharactersPerRealm` (default 1) and `CharacterCreating.MinLevelForHeroicCharacter` (default 55, `worldserver.conf.dist:2078`; skipped when it exceeds `MaxPlayerLevel`, `:385-387`). No class-model check exists |
| `playercreateinfo` | `data/coa-world/coa-world-20260912.zip` → `playercreateinfo.sql` | DK rows exist for races 1,2,3,4,5,6,7,8,10,11 |

**Consequence:** a wcr realm hides the DK only if the client's class picker hides it (UNVERIFIED: the client `CanCreateClass`/flag-7 picker,
see `.agents/docs/systems/ascension-character-creation.md`) or if the server is configured to block it, e.g.
`CharacterCreating.Disabled.ClassMask = 32` (`worldserver.conf.dist:2025-2040`, enforced at `CharacterHandler.cpp:343-351`). A crafted
packet can create a DK otherwise. Fixing A08 needs a config or code decision.

## 6. Race/class combos (server side)

The server allows a pair when it has a `playercreateinfo` row (`ObjectMgr::LoadPlayerInfo`). The client's own gate is `CharBaseInfo.dbc`
(`.agents/docs/systems/ascension-character-creation.md`). **No combo rule depends on `CoA.ClassModel`.**

Stock-class (1-9, 11) pairs in the world package (`playercreateinfo.sql` in `data/coa-world/coa-world-20260912.zip`, read with `unzip -p`), race/class:

| Class | Races in package |
|---|---|
| 1 Warrior | 1,2,3,4,5,6,7,8,11 |
| 2 Paladin | 1,3,10,11 |
| 3 Hunter | 2,3,4,6,8,10,11 |
| 4 Rogue | 1,2,3,4,5,7,8,10 |
| 5 Priest | 1,3,4,5,8,10,11 |
| 6 Death Knight | 1,2,3,4,5,6,7,8,10,11 |
| 7 Shaman | 2,6,8,11 |
| 8 Mage | 1,5,7,8,10,11 |
| 9 Warlock | 1,2,5,7,10 |
| 11 Druid | 4,6 |

That is stock 3.3.5a. Added by `data/sql/updates/pending_db_world/rev_20260917_02_coa_race_class_starts.sql:1-29` ("the CoA client's CharBaseInfo.dbc offers these
stock-class pairs, but the server had no start for them"): **Human Hunter (1,3), Undead Hunter (5,3), Orc Mage (2,8), Dwarf Mage (3,8), Night Elf Mage (4,8),
Dwarf Shaman (3,7), Undead Paladin (5,2), Tauren Paladin (6,2), Gnome Priest (7,5), Troll Warlock (8,9), Troll Druid (8,11), Blood Elf Warrior (10,1).**
That covers the four combos named in inventory A04 (Undead Paladin, Undead Hunter, Troll Warlock, Gnome Priest). UNVERIFIED: that the updater applies this
pending file after the package import. The package baseline lists migrations up to `rev_20260911_01` (`data/coa-world/baseline.json`), so this one is not in the package.

Related: `rev_20261003_30_blood_elf_draenei_start_zones.sql:1-2` (Blood Elves start at Deathknell, Draenei at Shadowglen; DKs keep Ebon Hold),
`rev_20261102_17_coa_draenei_stock_class_racials.sql` (stock-class Draenei get Reborn racial skill 11760), `rev_20260906_03_any_race_class.sql` (custom classes 12-32 only).
UNVERIFIED: live Bronzebeard's exact combo list vs this one (A04).

## 7. SQL that is wcr-specific

All are in `data/sql/updates/pending_db_world/` (none in characters/auth). They are keyed to Reborn spell IDs (11xxxxx), Reborn creatures (1100000+entry) or
wcr vendors, so they do nothing on a coa realm.

| Group | Files |
|---|---|
| Reborn spell data: coefficients, procs, scripts, bonus | `rev_20261008_20_coa_reborn_spell_coefficients`, `rev_20261008_21…30_coa_reborn_{warrior,paladin,hunter,rogue,priest,shaman,mage,warlock,druid}_spells`, `rev_1791849165631624125` (Reborn Paladin), `rev_20261018_92_reborn_mirror_image`, `rev_20261019_93_glyph_of_life_tap_dark_pact`, `rev_20261019_94_coa_reborn_deep_freeze_immunity_state`, `rev_20261027_70_coa_reborn_drain_soul_shard`, `rev_20261028_03_coa_reborn_shaman_weapon_imbue_procs`, `rev_20261030_60…63`, `rev_20261031_64…69`, `rev_20261101_71…87` (Maelstrom, namesake procs, Blazing Speed, Seal of Command trainer, Mana Gem, Astral Shift, Spirit Guard, spell bonus, Dual Wield Spec, Savage Defense, Moonkin, Seal of Justice, Blade Twisting, Nature's Guardian, Lightning Overload, Totemic Bond, Fire/Frost Ward, Arcane Momentum, Soul Link, Taste for Torment, Setup, Dark Fixation, Frost Mastery pet aura, Hunting for Sport) |
| Reborn tooltips (spell_dbc text fixes) | `rev_20261012_10_coa_reborn_warrior_tooltips`, `rev_20261014_04_reborn_hunter_tooltips`, `rev_20261014_21_reborn_rogue_tooltips`, `rev_20261015_10_reborn_priest_tooltips`, `rev_20261015_30_reborn_shaman_tooltips`, `rev_20261016_30_reborn_warlock_tooltips`, `rev_20261016_40_reborn_druid_tooltips` |
| Reborn summons + Dark Apotheosis | `rev_20261005_30_coa_warcraft_reborn_summons` (creature copies at 1100000+entry), `rev_20261005_31_coa_warcraft_reborn_dark_apotheosis` (binds `spell_ascension_reborn_dark_apotheosis_only`, `aura_ascension_reborn_dark_apotheosis`), `rev_20261010_29_reborn_dark_apotheosis_passives` |
| WCR Mystic Enchants (B01) | `rev_20261018_90_wcr_mystic_enchant_procs`, `rev_20261018_91_wcr_mystic_enchant_scripts`, `rev_20261029_50…66_wcr_*` (bonus, procs, pet auras, dummy procs, feral swiftness, trigger procs, ruthlessness, water shield, mechanics, aura links, impeccable timing, marks, taught AP scaling, blade vortex, one-offs ×2), `rev_20261103_99_wcr_murder_rush_rush_of_blood_10890` |
| WCR Mystic Scroll stores (B02) | `rev_20261110_97_wcr_trainer_mystic_scroll_shops` (vendors 9781022-30), `rev_20261021_03_coa_guardian_reborn_mystic_scrolls` (from the "Bronzebeard Mystic Enchants Tracker"), `rev_20261007_99_coa_unimbued_mystic_scroll_altars_store` (altar store only where Mystic Enchants are played) |
| Race/class/racials | `rev_20260917_02_coa_race_class_starts`, `rev_20261102_17_coa_draenei_stock_class_racials` |
| Realm-mode tables | `rev_1792421272479435400` (`recruit_rewards.realm_mode_mask`, 4 = Warcraft Reborn) |
| Mentions only (ID ranges / comments) | `rev_20260831_00_local_collectible_creatures`, `rev_20260919_21_coa_creature_health_parity`, `rev_20260921_10_descension_item_names`, `rev_20261009_63_pale_reach_scripts_texts_loot`, `rev_20261010_21_coa_hero_talent_proc_flags`, `rev_20261010_28_coa_hero_dark_apotheosis`, `rev_20261010_97_coa_item_portals`, `rev_20261014_90_coa_quest_365_fel_cone_split`, `rev_20261021_02_enchant_consumable_levels`, `rev_20261023_03_vanity_store_prices` |

**Bronzebeard-realm evidence in SQL/docs** (data captured on live Bronzebeard, so it's useful provenance):
`modules/mod-worldforged-pickups/data/sql/db-world/2026_09_22_02_worldforged_crossrealm_spawns.sql:1-15` (30 positions "on Bronzebeard - Warcraft Reborn"),
`rev_20260923_00_coa_goldshire_quests.sql:18`, `rev_20261001_00_molten_core_flamewaker_hp.sql:4,10`, `rev_20261006_00_ancient_enchanting_altars.sql:2`,
`rev_20261006_40_ascension_callboard_cache_points.sql:2-4`, `rev_20261010_98_coa_redridge_restore.sql:320-323`, `docs/coa/molten-core.md:239,466,881,1067`,
`docs/coa/vanilla-dungeon-difficulties.md:53`, `modules/mod-worldforged-pickups/README.md:92,351,1276`, `client/README.md:20`.

## 8. Modules that branch on wcr

| Module | path:line | wcr | coa |
|---|---|---|---|
| `mod-coa-prestige` | `src/CoAPrestige.cpp:526-599` (Reborn: reset talents 587-588, clear Mystic Enchant preset 595, forget class spells above level 1 598-599); `:1045-1058` (spec lock); `CoAPrestigeRules.h:172` | Prestige keeps the WCR spec locked (A11) | stock/custom-class path |
| `mod-worldforged-upgrades` | `src/WorldforgedGuardian.cpp:5-6,76-128,198-203` | Guardian of Time sells Mystic Enchanting altars (`RealmOffersMysticAltars`, :105) and 9 Reborn Mystic Scroll stores (:125-128) | no altars/scroll stores |
| `mod-manastorm-endless` | `src/ManastormModuleConfig.cpp:31-33` | CoA loot mode forced off | allowed |
| `mod-worldforged-pickups` | data only (crossrealm spawns above) | same on all realms | same |

## 9. Tests and tooling that cover wcr

- Harness suites `apps/coa-tests/{warcraft_reborn, warcraft_reborn_summons, reborn_{druid,hunter,mage,paladin,priest,rogue,shaman,warlock}_tooltips}` (10 dirs).
- 25 gameplay scenarios in `apps/coa-gameplay-test/scenarios/` with `reborn`/`wcr` in the name (e.g. `warcraft-reborn-guardian-mystic-scrolls.json`, `reborn-shaman-rockbiter-weapon-both-7834.json`).
- `src/test/server/shared/Realms/RealmCardTest.cpp:44-46`: unit test for the realm card name `Bronzebeard - Warcraft Reborn!0!12!Bronzebeard!1!1!3!1397607` (A01).
- `apps/coa-tests/extension_packets/harness.cpp` (6 hits): realm-info flag packet checks.
