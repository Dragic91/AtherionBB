# Bronzebeard feature inventory — the definition of "fully restored"

Every live Bronzebeard system and map, the code that should own it, how to prove it, and its status.
**Status values:** `UNTESTED` → `LOADS` (server-side present, no errors) → `AUTO-VERIFIED` (a scripted or gameplay-harness
check passed) → `VERIFIED` (in-game acceptance with the client) | `NEEDS-HUMAN` (server-side proven; on-screen check queued in HUMAN_GATES H5) | `MISSING` (no owner found) | `PARTIAL` | `N/A-BB` (did not exist on Bronzebeard).
**Evidence** = log excerpt path, `verify_all` report path, SQL output, or screenshot file in `docs/evidence/`.
Owners are relative to `core/azerothcore-wotlk-coa/`. "UNVERIFIED owner" means the owner is a best guess from file names; confirm it by reading the code.

## A. Realm & character

| ID | Feature (live behaviour → source) | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| A01 | Realm card "Bronzebeard - Warcraft Reborn", mode 12, art "Bronzebeard" (rig guide §2.4) | auth `realmlist` rows (server/sql) | 70-verify card checks; client screenshot of realm select | UNTESTED | |
| A02 | Only the original 9 classes at creation; no CoA 21-class picker (features.ascension.gg) | `CoA.ClassModel=wcr` → `src/server/coa/AscensionFreepick.cpp` | env line in log; create one of each class | UNTESTED | |
| A03 | Reborn class spells/tooltips (stock ID + 1,100,000) loaded from client DBCs | `src/server/coa/AscensionWarcraftReborn*.cpp` | no "class spells are unavailable" line; `coa-dbc-viewer record --id 1101454`; learn a spell, check its ID | UNTESTED | |
| A04 | New race/class combos: Undead Paladin, Undead Hunter, Troll Warlock, Gnome Priest (+ others) (ascension.gg news 497) | pending migration `rev_20260917_02` (all realms, not wcr-specific) — see docs/systems/A00-wcr-map.md | SQL: `playercreateinfo` rows for each combo; create each combo | UNTESTED | |
| A05 | WotLK talent trees from level 10, plus new talents (e.g. melee Survival Hunter) | `AscensionWarcraftReborn<Class>.cpp`, Talent.dbc | gameplay harness: talent learn scenarios; talent UI check | UNTESTED | |
| A06 | All class skills trainable at the class trainer; class quests repurposed (news 497) | `AscensionWarcraftReborn.cpp` (`FromTrainer`), `mod-spellbook` | trainer list for each class at levels 10/20/40/60 | UNTESTED | |
| A07 | "Essential spells unlocked while leveling" (features page) | WCR rules | level-up learn events in harness | UNTESTED | |
| A08 | Death Knight not creatable on Bronzebeard (9 classes only) | `CharacterCreating.Disabled.ClassMask = 32` (D-015); server does not block class 6 on wcr (A00-wcr-map) | attempt to create a DK must fail/hidden | UNTESTED | |
| A09 | XP: ×1.5 vanilla rate (alpha), optional ×1 (features page); "Aura of Experience" event (news 527) | `Rate.XP.*` in worldserver.conf, `mod-dynamic-xp` | compute XP for a fixed kill/quest vs the ×1 baseline | UNTESTED | |
| A10 | Progressive Vanilla → TBC → WotLK (level cap 60 first) | UNVERIFIED owner: `MaxPlayerLevel`, `Expansion`, content gating | decide the target phase (record in docs/DECISIONS.md), check cap | UNTESTED | |
| A11 | Prestige Mode (reset to 1 at cap; WCR spec stays locked) | `modules/mod-coa-prestige` (WCR section) | harness/prestige scenario; Chromie gossip | UNTESTED | |

## B. Power systems

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| B01 | Mystic Enchantments for the 9 classes: Legendary (1 active), Epic, Artifact (gold, **Bronzebeard-exclusive**), utility (fandom guide, features page) | `src/server/coa/AscensionMysticEnchant*.cpp` | apply one of each rarity; altar UI; proc scenarios in harness | UNTESTED | |
| B02 | Mystic scrolls, reforging, extraction into the collection | `AscensionMysticEnchant*.cpp`, `AscensionWarcraftRebornScrollShops.cpp` | reforge + extract flow; collection persists after relog | UNTESTED | |
| B03 | Mystic/Ancient Enchanting Altars + map markers | world SQL template 80148; `client/AncientEnchantingAltars` addon | `.go` to an altar; markers visible | UNTESTED | |
| B04 | Heirlooms | `AscensionHeirloomWeaponStore.cpp` | buy/equip, scaling | UNTESTED | |
| B05 | Item/quest scaling | `AscensionItemScaling*.cpp`, `AscensionQuestScaling.cpp` | scaled item stats at 2 levels | UNTESTED | |
| B06 | Level scaling / "adjustable difficulty" (Expanded Azeroth update) | `modules/mod-destiny-weaver` | Weaver menu toggle | UNTESTED | |

## C. Open world & creatures

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| C01 | Expanded Azeroth: new POIs, rares, custom quests (e.g. Goldshire) | world DB package `data/coa-world`, `docs/coa/npc-restoration.md` | `world_data.py audit` clean; visit 5 POIs | UNTESTED | |
| C02 | 1,800+ Worldforged items, ground pickups | `modules/mod-worldforged-pickups` (has Bronzebeard evidence), `mod-worldforged-upgrades` | pickup + upgrade flows | UNTESTED | |
| C03 | Creature RPG overhaul: stats match role, updated creature classes, block chance/value, vulnerabilities/resistances | `docs/coa/monster-linear-resistance.md`, `captured-item-stats.md` (UNVERIFIED owner) | compare 10 creatures' stats with the source rules | UNTESTED | |
| C04 | Creatures drop the gear they wear | `captured-item-stats.md` (UNVERIFIED owner) | kill a caster humanoid; loot table | UNTESTED | |
| C05 | Enhanced + custom world bosses; Heroic world bosses (e.g. Setis), Kaldros Depthbreaker | world DB | spawn present; kill loop in harness | UNTESTED | |

## D. Challenge modes

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| D01 | 50+ Hardcore Trials, accepted at level 1 from the Challenger; stackable | `modules/mod-coa-challenges` | trial list; accept/stack two | UNTESTED | |
| D02 | Hardcore Mode: 1 life; no AH/guild bank/realm bank/arena/BG/LFG/mail; hardcore-only trade/group | mod-coa-challenges (rules) | each restriction denied | UNTESTED | |
| D03 | Adventure Mode (raise world strength) | mod-coa-challenges (UNVERIFIED) | toggle | UNTESTED | |
| D04 | Trial Architect | UNVERIFIED owner: client flag only, no server code found (A00-core-classification) | find; else MISSING | UNTESTED | |
| D05 | Raid Trials | mod-coa-challenges / mod-coa-raid-difficulty | trial activation in raid | UNTESTED | |

## E. Dungeons, raids, PvP

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| E01 | Mythic+ dungeons | `modules/mod-coa-mythic-plus` | keystone start | UNTESTED | |
| E02 | Ascended raids / raid difficulty; reimagined Onyxia; Molten Core; Zul'Gurub | `mod-coa-raid-difficulty`, `docs/coa/molten-core.md`, `zul-gurub.md` | instance enter + boss script loads | UNTESTED | |
| E03 | Vanilla dungeon difficulties | `docs/coa/vanilla-dungeon-difficulties.md` | difficulty selection | UNTESTED | |
| E04 | Hybrid Risk: PvE, PvP and opt-in High-Risk on one realm | `AscensionHighRisk*.cpp`, `HighRisk.*` keys | toggle; death → chest (HighRisk.Losses) | UNTESTED | |
| E05 | Cross-faction grouping, guilds, auction house, battlegrounds | `mod-cfbg` + core config (`AllowTwoSide.*`) | cross-faction invite/guild/AH/BG | UNTESTED | |
| E06 | Battlegrounds incl. Alterac Valley; arenas; War Games | core, `mod-war-games` | queue; War Games NPC 9990001 | UNTESTED | |
| E07 | Blood Bowl event | UNVERIFIED owner | find; else MISSING | MISSING | A00-core-classification: only collectible model rows, no event code |

## F. Professions & economy

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| F01 | Crafting overhaul: upgrade kits (Refined/Superior/Masterwork), random affixes, buffed endgame crafting | `CoA.Crafting.MaxUpgradeSteps`, CoA crafting code | craft + upgrade one item | UNTESTED | |
| F02 | Woodcutting (732) + Woodworking (757), portable sawmill | `mod-woodworking`, `mod-portable-sawmill` | learn, gather, craft | UNTESTED | |
| F03 | Book of Artisans, Craftsman's Codex (+1 primary profession) | `mod-book-of-artisans`, `mod-craftsmans-codex` | use items | UNTESTED | |
| F04 | Recovery service (deleted/vendored items) | `mod-item-recovery` | delete → recover | UNTESTED | |
| F05 | Realm-wide bank, realm-wide achievements and reputations | UNVERIFIED owner (CoA account-wide collections) | alt sees bank/rep | UNTESTED | |

## G. Cosmetics & quality of life

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| G01 | Transmogrification + Vanity collection (needs an active realm type) | CoA collections, `CoA.RealmType` | collection lists items | UNTESTED | |
| G02 | Toggle: hide other players' custom transmogs/spell effects | UNVERIFIED owner: no server code found; likely client-side (A00-core-classification) | option present | UNTESTED | |
| G03 | Path to Ascension tutorial book | `mod-path-to-ascension` | opens | UNTESTED | |
| G04 | Portable mail/gadgets, Scrolls of Retreat, teleport action bar, Treasure Keeper, Hero's Call Board, Battle Horn, change potions, Titan scrolls | respective `mod-*` | use each once | UNTESTED | |
| G05 | Rotation assist (`/s .rotation`) | `CoA.RotationAssist.Enable` | works for 1 class | UNTESTED | |
| G06 | Manastorm | `mod-manastorm-endless`, `Ascension.Manastorm.Enable=0` | decide N/A-BB vs enabled (docs/DECISIONS.md) | N/A-BB | D-020; refs/bronzebeard-live/G06.md |

## M. Maps (all of them)

| ID | Map(s) | Proof | Status | Evidence |
|---|---|---|---|---|
| M01 | Eastern Kingdoms (0) + Kalimdor (1): every zone 1–60 incl. expanded-world areas | DataDir has maps/vmaps/mmaps for 0 and 1; `.tele` to each zone capital and 3 new POIs; no "map file missing" log lines | UNTESTED | |
| M02 | All vanilla dungeons + raids (MC, Onyxia, BWL, ZG, AQ20/40, Naxx 40 if present) | instance enter for each; mmaps present | UNTESTED | |
| M03 | Battleground maps (WSG 489, AB 529, AV 30) | queue/enter | UNTESTED | |
| M04 | Outland (530) / Northrend (571) — progression-gated | data present; gate behaves per A10 decision | UNTESTED | |
| M05 | Custom/Ascension-only maps from the client chain | list map IDs in Map.dbc absent from stock 3.3.5a (`coa-dbc-viewer search --table Map`); extract and enter each | UNTESTED | |
| M06 | Pathing: mmaps for every map in Map.dbc that has terrain | count `mmaps/*.mmap` vs `maps/*` IDs | UNTESTED | |

## Z. Client

| ID | Feature | Proof | Status | Evidence |
|---|---|---|---|---|
| Z01 | Pristine profile logs in, creates a character, enters the world | `03-verify-client.ps1` PASSED + screenshot | UNTESTED | |
| Z02 | Ultra-HD profile (pack v2.0, DXVK, optional ReShade, ultra CVars) runs, no DBC overrides | `03-verify-client.ps1 -Mpqcli` PASSED + screenshot | UNTESTED | |
| Z03 | Client UI = original Bronzebeard UI (login/realm select/char create, talents & Character Advancement, spellbook, Mystic Enchanting, collections, all Ascension panels), not CoA's client changes: identify every file CoA modified in its client releases (CLIENT-RELEASE.json history, e.g. patch-B.MPQ "Descension" login, two-word names) and restore/replace with Bronzebeard UI as our own feed release (D-011/D-012) | diff of client archives vs. documented Ascension originals; GlueXML/FrameXML review; screenshots vs. live references | UNTESTED | |
