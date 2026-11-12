# Bronzebeard feature inventory — the definition of "fully restored"

Every live Bronzebeard system and map, the code that should own it, how to prove it, and its status.
**Status values:** `UNTESTED` → `LOADS` (server-side present, no errors) → `AUTO-VERIFIED` (a scripted or gameplay-harness
check passed) → `VERIFIED` (in-game acceptance with the client) | `NEEDS-HUMAN` (server-side proven; on-screen check queued in HUMAN_GATES H5) | `MISSING` (no owner found) | `PARTIAL` | `N/A-BB` (did not exist on Bronzebeard).
**Evidence** = log excerpt path, `verify_all` report path, SQL output, or screenshot file in `docs/evidence/`.
Owners are relative to `core/azerothcore-wotlk-coa/`. "UNVERIFIED owner" means the owner is a best guess from file names; confirm it by reading the code.

## A. Realm & character

| ID | Feature (live behaviour → source) | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| A01 | Realm card "Bronzebeard - Warcraft Reborn", mode 12, art "Bronzebeard" (rig guide §2.4) | auth `realmlist` rows (server/sql) | 70-verify card checks; client screenshot of realm select | VERIFIED | docs/evidence/P16.4-launch.png (2026-11-11: real client at realm select — card "BRONZEBEARD / Warcraft Reborn", Bronzebeard art, live description spell 1397607, Game Mode: Warcraft Reborn, Expansion: Vanilla (Progressive), Realm is Online); audit systems/A01.md |
| A02 | Only the original 9 classes at creation; no CoA 21-class picker (features.ascension.gg) | `CoA.ClassModel=wcr` → `src/server/coa/AscensionFreepick.cpp` | env line in log; create one of each class | VERIFIED | audit systems/A02.md; fix1 merged d5c5057e9 (docs/evidence/P10-A02-fix-verify.txt), merged verify 18/18 + live VERIFY PASSED; in-game 2026-11-11: character creation shows exactly the 9 original classes (docs/evidence/private/Z03-06-character-create.png, local) + server gate scenarios bb-A02/A08 |
| A03 | Reborn class spells/tooltips (stock ID + 1,100,000) loaded from client DBCs | `src/server/coa/AscensionWarcraftReborn*.cpp` | no "class spells are unavailable" line; `coa-dbc-viewer record --id 1101454`; learn a spell, check its ID | PARTIAL | audit systems/A03.md; fix1 merged d5c5057e9 (docs/evidence/P10-A03-fix-verify.txt), merged verify 18/18 + live VERIFY PASSED |
| A04 | New race/class combos: Undead Paladin, Undead Hunter, Troll Warlock, Gnome Priest (+ others) (ascension.gg news 497) | pending migration `rev_20260917_02` (all realms, not wcr-specific) — see docs/systems/A00-wcr-map.md | SQL: `playercreateinfo` rows for each combo; create each combo | PARTIAL | audit systems/A04-race-class-combos.md; in-game: Undead shows Paladin + Hunter available (Z03-06); fix5: all 64 race/class combos created + logged in, Reborn Warhorse/Charger fixed, Undead Paladin mounts at trainers (INFERRED route) (docs/evidence/P10-A04-fix-verify.txt); open: Undead Paladin class quests, Tauren paladin mount; deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| A05 | WotLK talent trees from level 10, plus new talents (e.g. melee Survival Hunter) | `AscensionWarcraftReborn<Class>.cpp`, Talent.dbc | gameplay harness: talent learn scenarios; talent UI check | AUTO-VERIFIED | audit systems/A05.md; fix1 merged d5c5057e9 (docs/evidence/P10-A05-fix-verify.txt), merged verify 18/18 + live VERIFY PASSED; fix5: talent budget/tier/level-60 gates (docs/evidence/P10-A05-fix5-verify.txt); deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| A06 | All class skills trainable at the class trainer; class quests repurposed (news 497) | `AscensionWarcraftReborn.cpp` (`FromTrainer`), `mod-spellbook` | trainer list for each class at levels 10/20/40/60 | PARTIAL | audit systems/A06.md; fix1 merged d5c5057e9 (docs/evidence/P10-A06-fix-verify.txt), merged verify 18/18 + live VERIFY PASSED |
| A07 | "Essential spells unlocked while leveling" (features page) | WCR rules | level-up learn events in harness | AUTO-VERIFIED | audit systems/A07.md; fix5: level-1 spells for all 9 classes, Judgements 4/12/28, trainer unlocks (docs/evidence/P10-A07-fix-verify.txt); deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| A08 | Death Knight not creatable on Bronzebeard (9 classes only) | `CharacterCreating.Disabled.ClassMask = 32` (D-015); server does not block class 6 on wcr (A00-wcr-map) | attempt to create a DK must fail/hidden | VERIFIED | audit systems/A08.md; fix1 merged d5c5057e9 (docs/evidence/P10-A02-A08-fix-verify.txt), merged verify 18/18 + live VERIFY PASSED; in-game: no Death Knight in character creation (Z03-06) + bb-A08-no-death-knight-login |
| A09 | XP: ×1.5 vanilla rate (alpha), optional ×1 (features page); "Aura of Experience" event (news 527) | `Rate.XP.*` in worldserver.conf, `mod-dynamic-xp` | compute XP for a fixed kill/quest vs the ×1 baseline | AUTO-VERIFIED | audit systems/A09.md; fix1 merged d5c5057e9 (docs/evidence/P10-A09-fix-verify.txt), merged verify 18/18 + live VERIFY PASSED; fix5: LFG completion XP paid per boss, equal split INFERRED (docs/evidence/P10-A09-fix5-verify.txt); deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| A10 | Progressive Vanilla → TBC → WotLK (level cap 60 first) | UNVERIFIED owner: `MaxPlayerLevel`, `Expansion`, content gating | decide the target phase (record in docs/DECISIONS.md), check cap | PARTIAL | audit systems/A10.md; fix1 merged d5c5057e9 (docs/evidence/P10-A10-fix-verify.txt), merged verify 18/18 + live VERIFY PASSED |
| A11 | Prestige Mode (reset to 1 at cap; WCR spec stays locked) | `modules/mod-coa-prestige` (WCR section) | harness/prestige scenario; Chromie gossip | PARTIAL | audit systems/A11.md; fix1 merged d5c5057e9 (docs/evidence/P10-A11-fix-verify.txt), merged verify 18/18 + live VERIFY PASSED |

## B. Power systems

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| B01 | Mystic Enchantments for the 9 classes: Legendary (1 active), Epic, Artifact (gold, **Bronzebeard-exclusive**), utility (fandom guide, features page) | `src/server/coa/AscensionMysticEnchant*.cpp` | apply one of each rarity; altar UI; proc scenarios in harness | PARTIAL | audit systems/B01.md; fix3 merged b1f23b6a5 (docs/evidence/P10-B01-fix-verify.txt), combined verify 24/24 + live VERIFY PASSED |
| B02 | Mystic scrolls, reforging, extraction into the collection | `AscensionMysticEnchant*.cpp`, `AscensionWarcraftRebornScrollShops.cpp` | reforge + extract flow; collection persists after relog | PARTIAL | audit systems/B02.md; fix3 merged b1f23b6a5 (docs/evidence/P10-B02-fix-verify.txt), combined verify 24/24 + live VERIFY PASSED |
| B03 | Mystic/Ancient Enchanting Altars + map markers | world SQL template 80148; `client/AncientEnchantingAltars` addon | `.go` to an altar; markers visible | AUTO-VERIFIED | audit systems/B03.md; fix6: 4 altars 5 yd/15 yd + portable altar (docs/evidence/P10-B03-verify-run.txt); NEEDS-HUMAN: map markers screenshot; deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| B04 | Heirlooms | `AscensionHeirloomWeaponStore.cpp` | buy/equip, scaling | AUTO-VERIFIED | audit systems/B04.md; fix6: token store + level-60 heirloom gate (docs/evidence/P10-B04-verify-run.txt); deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| B05 | Item/quest scaling | `AscensionItemScaling*.cpp`, `AscensionQuestScaling.cpp` | scaled item stats at 2 levels | AUTO-VERIFIED | audit systems/B05.md; fix3 merged b1f23b6a5 (docs/evidence/P10-B05-fix-verify.txt), combined verify 24/24 + live VERIFY PASSED; fix6: drop scales with creature level 16 vs 46 (docs/evidence/P10-B05-verify-run.txt); deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| B06 | Level scaling / "adjustable difficulty" (Expanded Azeroth update) | `modules/mod-destiny-weaver` | Weaver menu toggle | AUTO-VERIFIED | audit systems/B06.md; fix6: Galrin Olemar scaling + XP toggles survive relog (docs/evidence/P10-B06-verify-run.txt); NEEDS-HUMAN: creation-screen choice; deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |

## C. Open world & creatures

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| C01 | Expanded Azeroth: new POIs, rares, custom quests (e.g. Goldshire) | world DB package `data/coa-world`, `docs/coa/npc-restoration.md` | `world_data.py audit` clean; visit 5 POIs | PARTIAL | audit systems/C01.md; fix3 merged b1f23b6a5 (docs/evidence/P10-C01-fix-verify.txt), combined verify 24/24 + live VERIFY PASSED |
| C02 | 1,800+ Worldforged items, ground pickups | `modules/mod-worldforged-pickups` (has Bronzebeard evidence), `mod-worldforged-upgrades` | pickup + upgrade flows | PARTIAL | audit systems/C02.md; fix6: pickup once per character incl. relog, upgrades pass (docs/evidence/P10-C02-verify-run.txt); open: 126 pins without spawn, live rune costs; deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| C03 | Creature RPG overhaul: stats match role, updated creature classes, block chance/value, vulnerabilities/resistances | `docs/coa/monster-linear-resistance.md`, `captured-item-stats.md` (UNVERIFIED owner) | compare 10 creatures' stats with the source rules | PARTIAL | audit systems/C03.md |
| C04 | Creatures drop the gear they wear | `captured-item-stats.md` (UNVERIFIED owner) | kill a caster humanoid; loot table | PARTIAL | audit systems/C04.md; fix3 merged b1f23b6a5 (docs/evidence/P10-C04-fix-verify.txt), combined verify 24/24 + live VERIFY PASSED |
| C05 | Enhanced + custom world bosses; Heroic world bosses (e.g. Setis), Kaldros Depthbreaker | world DB | spawn present; kill loop in harness | PARTIAL | audit systems/C05.md; fix2 merged 7f48ae6ba (docs/evidence/P10-C05-fix-verify.txt), live deploy VERIFY PASSED |

## D. Challenge modes

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| D01 | 50+ Hardcore Trials, accepted at level 1 from the Challenger; stackable | `modules/mod-coa-challenges` | trial list; accept/stack two | PARTIAL | audit systems/D01.md; fix2 merged 7f48ae6ba (docs/evidence/P10-D01-fix-verify.txt), live deploy VERIFY PASSED |
| D02 | Hardcore Mode: 1 life; no AH/guild bank/realm bank/arena/BG/LFG/mail; hardcore-only trade/group | mod-coa-challenges (rules) | each restriction denied | AUTO-VERIFIED | audit systems/D02.md; fix6: every Hardcore lock + death/trial outcome (D-025) (docs/evidence/P10-D02-verify-run.txt); deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| D03 | Adventure Mode (raise world strength) | mod-coa-challenges (UNVERIFIED) | toggle | PARTIAL | audit systems/D03.md; fix2 merged 7f48ae6ba (docs/evidence/P10-D03-fix-verify.txt), live deploy VERIFY PASSED |
| D04 | Trial Architect | UNVERIFIED owner: client flag only, no server code found (A00-core-classification) | find; else MISSING | N/A-BB | audit systems/D04.md; D-025 |
| D05 | Raid Trials | mod-coa-challenges / mod-coa-raid-difficulty | trial activation in raid | PARTIAL | audit systems/D05.md; fix4 merged 9dd0fc6cc (docs/evidence/P10-D05-fix-verify.txt), combined verify 29/29 + live VERIFY PASSED; built (module, raid leader UI, unlock chain) and scenario-verified in the batch 4 combined gate 29/29, live since 9dd0fc6cc; per-level modifiers, rune rewards and the vendor are INFERRED (D-025) — open: live numbers |

## E. Dungeons, raids, PvP

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| E01 | Mythic+ dungeons | `modules/mod-coa-mythic-plus` | keystone start | PARTIAL | audit systems/E01.md; fix2 merged 7f48ae6ba (docs/evidence/P10-E01-fix-verify.txt), live deploy VERIFY PASSED |
| E02 | Ascended raids / raid difficulty; reimagined Onyxia; Molten Core; Zul'Gurub | `mod-coa-raid-difficulty`, `docs/coa/molten-core.md`, `zul-gurub.md` | instance enter + boss script loads | PARTIAL | audit systems/E02.md; fix7: Onyxia's Lair level-60 raid (Onyxia 63, classic loot; levels/loot counts INFERRED), Basalthane present (docs/evidence/P10-batch7-E02-research.txt, P10-batch7-verify-run.txt); open: lockout, BWL/AQ difficulties; deployed f4d16f911 (docs/evidence/P10-deploy-batch7.txt) |
| E03 | Vanilla dungeon difficulties | `docs/coa/vanilla-dungeon-difficulties.md` | difficulty selection | PARTIAL | audit systems/E03.md; fix6: normal/heroic/mythic + LFG scenarios pass (docs/evidence/P10-E03-verify-run.txt); open: Heroic/Mythic numbers from CoA data, maps 33/34/36 no Heroic row; deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| E04 | Hybrid Risk: PvE, PvP and opt-in High-Risk on one realm | `AscensionHighRisk*.cpp`, `HighRisk.*` keys | toggle; death → chest (HighRisk.Losses) | PARTIAL | audit systems/E04.md; fix4 merged 9dd0fc6cc (docs/evidence/P10-E04-fix-verify.txt), combined verify 29/29 + live VERIFY PASSED |
| E05 | Cross-faction grouping, guilds, auction house, battlegrounds | `mod-cfbg` + core config (`AllowTwoSide.*`) | cross-faction invite/guild/AH/BG | PARTIAL | audit systems/E05.md |
| E06 | Battlegrounds incl. Alterac Valley; arenas; War Games | core, `mod-war-games` | queue; War Games NPC 9990001 | PARTIAL | audit systems/E06.md; fix4 merged 9dd0fc6cc (docs/evidence/P10-E06-fix-verify.txt), combined verify 29/29 + live VERIFY PASSED |
| E07 | Blood Bowl event | UNVERIFIED owner | find; else MISSING | PARTIAL | audit systems/E07.md; fix4 merged 9dd0fc6cc (docs/evidence/P10-E07-fix-verify.txt), combined verify 29/29 + live VERIFY PASSED; built (game_event 199, area 2177 gladiators, scoring, crash-safe payout) and scenario-verified in the batch 4 combined gate 29/29, live since 9dd0fc6cc; schedule (weekly Sun 18:00, 60 min) and chest contents INFERRED — open: live schedule/rewards |

## F. Professions & economy

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| F01 | Crafting overhaul: upgrade kits (Refined/Superior/Masterwork), random affixes, buffed endgame crafting | `CoA.Crafting.MaxUpgradeSteps`, CoA crafting code | craft + upgrade one item | PARTIAL | audit systems/F01.md; fix6: Masterwork = 3 steps, 4th refused (docs/evidence/P10-F01-verify-run.txt); open: kits 41509/135078 no use spell, affix pools unaudited; deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| F02 | Woodcutting (732) + Woodworking (757), portable sawmill | `mod-woodworking`, `mod-portable-sawmill` | learn, gather, craft | AUTO-VERIFIED | audit systems/F02.md; fix6: Woodcutting 299→300 on Winterspring trees, trades at 60 (docs/evidence/P10-F02-verify-run.txt); deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| F03 | Book of Artisans, Craftsman's Codex (+1 primary profession) | `mod-book-of-artisans`, `mod-craftsmans-codex` | use items | PARTIAL | audit systems/F03.md; fix6: Beginner's Book stops at 15, Codex third profession (docs/evidence/P10-F03-verify-run.txt); open: no Alliance beginner-book spawns; deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| F04 | Recovery service (deleted/vendored items) | `mod-item-recovery` | delete → recover | NEEDS-HUMAN | audit systems/F04.md |
| F05 | Realm-wide bank, realm-wide achievements and reputations | UNVERIFIED owner (CoA account-wide collections) | alt sees bank/rep | PARTIAL | audit systems/F05.md; fix2 merged 7f48ae6ba (docs/evidence/P10-F05-fix-verify.txt), live deploy VERIFY PASSED |

## G. Cosmetics & quality of life

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| G01 | Transmogrification + Vanity collection (needs an active realm type) | CoA collections, `CoA.RealmType` | collection lists items | PARTIAL | audit systems/G01.md; fix3 merged b1f23b6a5 (docs/evidence/P10-G01-fix-verify.txt), combined verify 24/24 + live VERIFY PASSED |
| G02 | Toggle: hide other players' custom transmogs/spell effects | UNVERIFIED owner: no server code found; likely client-side (A00-core-classification) | option present | AUTO-VERIFIED | audit systems/G02.md; fix6: viewer-only hide, survives relog (docs/evidence/P10-G02-verify-run.txt); NEEDS-HUMAN: two-client screenshot; deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| G03 | Path to Ascension tutorial book | `mod-path-to-ascension` | opens | PARTIAL | audit systems/G03.md; fix3 merged b1f23b6a5 (docs/evidence/P10-G03-fix-verify.txt), combined verify 24/24 + live VERIFY PASSED |
| G04 | Portable mail/gadgets, Scrolls of Retreat, teleport action bar, Treasure Keeper, Hero's Call Board, Battle Horn, change potions, Titan scrolls | respective `mod-*` | use each once | PARTIAL | audit systems/G04.md; fix3 merged b1f23b6a5 (docs/evidence/P10-G04-fix-verify.txt), combined verify 24/24 + live VERIFY PASSED |
| G05 | Rotation assist (`/s .rotation`) | `CoA.RotationAssist.Enable` | works for 1 class | N/A-BB | audit systems/G05.md; D-024 (off) |
| G06 | Manastorm | `mod-manastorm-endless`, `Ascension.Manastorm.Enable=0` | decide N/A-BB vs enabled (docs/DECISIONS.md) | N/A-BB | D-020; refs/bronzebeard-live/G06.md |
| G07 | No CoA solo-server extras: no free riding at level 1, no daily login reward mail (Bazaar tokens themselves are Bronzebeard) | `CoA.MaxRidingFromStart = 0`, `CoA.DailyLogin.Enable = 0` (coa.overrides.conf) | new character: no riding ranks, no login mail | AUTO-VERIFIED | audit systems/G07.md; fix6 (docs/evidence/P10-G07-verify-run.txt, docs/evidence/P10-G07-verify-research.txt); NEEDS-HUMAN: new character 30 s mailbox check; deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |

## M. Maps (all of them)

| ID | Map(s) | Proof | Status | Evidence |
|---|---|---|---|---|
| M01 | Eastern Kingdoms (0) + Kalimdor (1): every zone 1–60 incl. expanded-world areas | DataDir has maps/vmaps/mmaps for 0 and 1; `.tele` to each zone capital and 3 new POIs; no "map file missing" log lines | AUTO-VERIFIED | P11: 89 stops EK+Kalimdor incl. Bronzebeard zones, ground checked (docs/evidence/P11-maps.txt); deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| M02 | All vanilla dungeons + raids (MC, Onyxia, BWL, ZG, AQ20/40, Naxx 40 if present) | instance enter for each; mmaps present | AUTO-VERIFIED | P11: 19 dungeons via 32 entrances, ZG/MC enter, BWL/AQ gated at stage 5 (docs/evidence/P11-maps.txt); open: Onyxia level-60 (fix7, not yet deployed), Naxx-40 entry; deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt); fix7: Onyxia level-60 entry proven (bb-E02-onyxia-level-60-raid), deployed f4d16f911 (docs/evidence/P10-deploy-batch7.txt); Naxx-40 not released (stage 5, Northrend-only entrances) |
| M03 | Battleground maps (WSG 489, AB 529, AV 30) | queue/enter | AUTO-VERIFIED | P11: WSG/AB/AV through the real queue, both teams (docs/evidence/P11-maps.txt); deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| M04 | Outland (530) / Northrend (571) — progression-gated | data present; gate behaves per A10 decision | AUTO-VERIFIED | P11: expansion-0 refused Outland/Northrend, expansion-2 control reaches both (docs/evidence/P11-maps.txt); deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| M05 | Custom/Ascension-only maps from the client chain | list map IDs in Map.dbc absent from stock 3.3.5a (`coa-dbc-viewer search --table Map`); extract and enter each | PARTIAL | P11: world boss maps 880-891, maps 936/937 enter+leave (docs/evidence/P11-maps.txt); open: Karazhan Crypts, Kaldros spawns, Twin Peaks/Kotmogu scripts; deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |
| M06 | Pathing: mmaps for every map in Map.dbc that has terrain | count `mmaps/*.mmap` vs `maps/*` IDs | AUTO-VERIFIED | P11: navmesh paths in 10 zones, detours up to 3.6x (docs/evidence/P11.2-pathing.txt); deployed 750669df9 2026-11-12 (docs/evidence/P10-deploy-batch5-6-p11.txt) |

## Z. Client

| ID | Feature | Proof | Status | Evidence |
|---|---|---|---|---|
| Z01 | Pristine profile logs in, creates a character, enters the world | `03-verify-client.ps1` PASSED + screenshot | UNTESTED | VERIFIED; pristine-derived profile logs in, creates a character, enters the world (Z03-02..09, 03-verify-client PASSED) |
| Z02 | Ultra-HD profile (pack v2.0, DXVK, optional ReShade, ultra CVars) runs, no DBC overrides | `03-verify-client.ps1 -Mpqcli` PASSED + screenshot | UNTESTED | |
| Z03 | Client UI = original Bronzebeard UI (login/realm select/char create, talents & Character Advancement, spellbook, Mystic Enchanting, collections, all Ascension panels), not CoA's client changes: identify every file CoA modified in its client releases (CLIENT-RELEASE.json history, e.g. patch-B.MPQ "Descension" login, two-word names) and restore/replace with Bronzebeard UI as our own feed release (D-011/D-012) | diff of client archives vs. documented Ascension originals; GlueXML/FrameXML review; screenshots vs. live references | UNTESTED | ; client patch 0.2.0 patch-ZYBB.MPQ: original Ascension UI restored, Bronzebeard login, no new Lua/XML errors, in-game tested (docs/systems/Z03-restore-plan.md); open: undocumented CoA edits in StaticPopup/UIParent, login label text |
