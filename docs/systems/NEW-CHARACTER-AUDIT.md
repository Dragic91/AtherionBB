# New character audit (2026-11-18)

Owner goal: "everything in game fully perfect, no placeholders, nothing that does not work". Question: are the first minutes
right for every race/class pair a player can create on Atherion (Warcraft Reborn, `CoA.ClassModel wcr`)? That covers the
start position, starting items, action bar, starting spells and skills, and the first quest.

Core branch `bb/new-character` (worktree `E:\Bronzebeard\wt\core-newchar`, base `bronzebeard/main` 06759727a):
- `aec17f1dd` fix(Core/WarcraftReborn): complete the starting kit of new Reborn characters
  (`src/server/coa/AscensionWarcraftReborn.cpp`, `data/sql/updates/pending_db_world/rev_20261207_01_bb_new_character_starts.sql`)
- `9caed0847` test: `apps/coa-gameplay-test/scenarios/bb-newchar-action-bars-part-1.json`, `-part-2.json`,
  `bb-newchar-starting-kit.json`

Checks run: `codestyle-sql.py` and `codestyle-cpp.py` pass. EXPLAIN uses the PRIMARY key for all three DELETEs.
`run.py validate` passes for the three scenarios, and `catalog.py --check` passes (4806 scenarios).

**Not run:** the build, `verify_all.py` and the gameplay stage. The release gate held the machine. **The C++ change has
not been compiled yet.**

## Method

- **Creatable pairs:** the 64 pairs from `playercreateinfo`. They match the client CharBaseInfo exactly (A04). DK and
  Hero are refused by the wcr gate.
- **Server DataDir DBCs:** read directly (CharStartOutfit, SkillLineAbility, SkillRaceClassInfo, Spell).
- **`bb_world` (SELECT only):** playercreateinfo, `_action`, `_item`, `_skills`, `_cast_spell`, `item_template`, start-zone
  quest givers within 250 yd of each start, quest race/class masks, conditions and disables.
- **`bb_characters`:** the three existing characters, as evidence.
- **Code paths traced:**
  - `Player::Create`: skills, then action buttons, then the outfit via `StoreNewItemInBestSlots`.
  - `IsActionButtonDataValid`: needs `HasSpell`.
  - `CanUseItem(Item*)`: needs the weapon's skill.
  - `AscensionWarcraftReborn` OnPlayerLogin: class skills, outfit skills, starting spells, then the action-bar remap.

## Matrix (64 pairs)

| Check | Result |
|---|---|
| Start position | ok for all 64. Every pair uses its race's stock AzerothCore start point: BE in Deathknell, Draenei in Shadowglen (CoA choice, A04 gap 4). The gnome rogue/mage/warlock rows are the stock rounded point (-6240, 331, 383), 0.24 yd above the dwarf point. |
| Level-1 Reborn spells | ok. The `StartingSpells` rule is per class, so the new pairs get the same set (A07 scenario). |
| Racials | ok. Every new pair has a Reborn racial row: Orc Mage Blood Fury 1133702 (ClassMask 384), BE Warrior Arcane Torrent 1125047 (ClassMask 1), all other racials ClassMask 1535. |
| Action bar | **defect, all 64 → fixed.** The 12 new pairs had no rows; the 52 stock pairs kept only Attack 6603. |
| Warrior stance | **defect, 10 warrior pairs → fixed.** They started in the stock Battle Stance 2457. |
| Outfit items exist, class may use them | ok (113 items, AllowableClass/Race -1, armour and weapon types allowed). |
| Weapons equipped at creation | **defect, 6 pairs → fixed:** Human Hunter, Undead Hunter, Human, Orc, Dwarf and BE Rogue. |
| Hearthstone | **defect, BE Warrior → fixed.** |
| Hunter ammo and quiver | ok. Every hunter has arrows with a bow or crossbow, or shot with a gun, plus the matching quiver or pouch (BuyCount 200). |
| First quest | ok. Givers are spawned 2-70 yd from the start; no disables or conditions. Masks: 783 (1101), 179 (1101), 456/458 (0), 363 (690, includes BE), 788/4641 (690), 747 (690). |

By pair: **51 ok as found** (stock pairs other than warriors and the 4 rogues still needed the bar fix). Every pair is
affected by the bar fix, so every pair counts as fixed for the bar. The new pairs have no other open defect.

## Fixes

| # | Defect (evidence) | Fix | Source |
|---|---|---|---|
| 1 | **Spell buttons dropped at creation.** `Player::Create` adds `playercreateinfo_action` buttons only if `HasSpell`. On this DBC set the stock class spells are Hero-only (SkillLineAbility ClassMask 512, e.g. Heroic Strike 78) and stock racials exclude the 9 classes. The Reborn spells are learned only in OnPlayerLogin. The old remap rewrote existing buttons only. Evidence: guid 1 Zthreetest (Undead Warrior, level 1) kept 72/84/96 Attack and lost 73 Heroic Strike and 74 Cannibalize. | On first login, every empty template button gets the Reborn twin the character knows, otherwise the stock id (Auto Shot 75, Throw 2764). Code: `PlaceStartingActionButtons`. | code path + DB + DBC |
| 2 | **No bars for the 12 new pairs** (0 `playercreateinfo_action` rows). | Rows = the class's stock bar of that faction plus the race's racial on the slot that race uses (see below). | stock rows; Reborn SkillLineAbility race/class rows |
| 3 | **Stock stance on new warriors.** `playercreateinfo_cast_spell` casts stock Battle Stance 2457 (guid 1 still carried aura 2457). Reborn 1102457 has other values: armour penetration 15% and threat −20%, against 10%. | First login swaps a stock cast aura for the known Reborn twin (`UseRebornStartingCasts`). | Spell.dbc 2457 vs 1102457 |
| 4 | **Weapons left in the backpack.** The outfit weapon's skill was missing from `playercreateinfo_skills`, so `CanEquipNewItem` failed with NO_REQUIRED_PROFICIENCY. `LearnOutfitSkills` grants the skill only at login and never equips. | Create-time skills: Swords 43 (Human, BE Rogue), Axes 44 (Orc Rogue), Maces 54 (Dwarf Rogue), Bows 45 + Two-Handed Swords 55 (Human Hunter), Crossbows 226 (Undead Hunter). | CharStartOutfit.dbc; the Reborn proficiency table already allows these (`STOCK_PROFICIENCIES`) |
| 5 | **No Hearthstone for BE Warrior** (both CharStartOutfit rows; every other pair has 6948). | `playercreateinfo_item` (10, 1, 6948, 1). | DBC comparison; the item choice is **INFERRED** |

New-pair bars. All are stock ids, mapped to the Reborn id at login. Slot choices are **INFERRED** from the race's other
classes:

| Pair | Buttons |
|---|---|
| Human Hunter | 0 Attack, 1 Raptor Strike, 2 Auto Shot, 9 Every Man for Himself |
| Orc Mage | 0 Fireball, 1 Frost Armor, 2 Blood Fury (SP) |
| Dwarf Shaman | 0 Attack, 1 Lightning Bolt, 2 Healing Wave, 3 Stoneform, 4 Find Treasure |
| Dwarf Mage | 0 Fireball, 1 Frost Armor, 2 Stoneform, 3 Find Treasure |
| Night Elf Mage | 0 Fireball, 1 Frost Armor, 2 Shadowmeld |
| Undead Paladin | 0 Attack, 1 Seal of Righteousness, 2 Holy Light, 3 Cannibalize |
| Undead Hunter | 0 Attack, 1 Raptor Strike, 2 Auto Shot, 3 Cannibalize |
| Tauren Paladin | 0 Attack, 1 Seal of Righteousness, 2 Holy Light, 3 War Stomp |
| Gnome Priest | 0 Smite, 1 Lesser Heal (gnome bars carry no racial in stock data) |
| Troll Warlock | 0 Shadow Bolt, 1 Demon Skin, 2 Berserking |
| Troll Druid | 0 Wrath, 1 Healing Touch, 2 Berserking, 72/96 Attack, 74 Berserking |
| BE Warrior | 72/84/96 Attack, 73 Heroic Strike, 74 Arcane Torrent 1125047 (the Reborn id: stock 25047 does not exist) |

## Left alone, and why

1. **Class-letter breadcrumbs** (level-1 "Simple Letter" type quests) exist only for stock pairs. Examples: Glyphic Tablet
   3086 is Troll-only, though Orc Mage could use Mai'ah in Valley of Trials; Tainted Parchment 3090 is Orc-only, though Troll
   Warlock could use Nartok; Coldridge's Glyphic Memorandum 3114 and Hallowed Rune 3110 do not include the Dwarf Mage and the
   Gnome Priest.
   - These are optional and the trainers are reachable directly. The WCR questcache has no race masks, so there is no live
     source.
   - **Owner option:** widen AllowableRaces on 3086, 3090, 3110 and 3114 (INFERRED).
2. **Starting-zone trainers for new pairs:** decided in NPC-SERVICES-AUDIT (capital route).
3. **Existing characters** (guids 1-3) keep their current bars and stance. The fix acts on first login only.
4. **Gnome start rows** keep orientation 0 and the rounded point. This is stock data, and the difference is cosmetic.

## In-game checks for the owner (after deploy + restart)

Create a new character for each of these and log in:
- **Human Hunter:** bar shows Attack, Raptor Strike, Auto Shot and Every Man for Himself (button 10); the Worn Shortbow and
  Worn Greatsword are equipped; arrows are in the quiver.
- **Blood Elf Warrior** (Deathknell): stance bar shows Attack, Heroic Strike and Arcane Torrent; the buff is Reborn Battle
  Stance (tooltip mentions threat); a Hearthstone is in the bags; Undertaker Mordo offers "Rude Awakening".
- **Human Rogue:** Worn Shortsword in the main hand, Worn Dirk in the off hand.
- **One stock pair** (e.g. Orc Warrior): the bar is no longer only Attack.
- **Troll Druid:** Wrath, Healing Touch and Berserking are on the bar.
- **Gameplay stage:** `python -B tools/verify_all.py --stages source,build,gameplay --scenario bb-newchar-action-bars-part-1
  --scenario bb-newchar-action-bars-part-2 --scenario bb-newchar-starting-kit` (plus `bb-A07-*` and `bb-A04-*`, which share
  the login hook).

## Batch 5 (2026-11-18, OWNER-DECISIONS CA-2)
Class letters widened, INFERRED (rev_20261213_02, scenario `bb-quests-class-letter-new-race-pairs`): 3086 Glyphic Tablet +Orc (races 128 -> 130, ender Mai'ah 5884), 3090 Tainted Parchment +Troll (2 -> 130, Nartok 3156), 3114 Glyphic Memorandum +Dwarf (64 -> 68, Marryk 944), 3110 Hallowed Rune +Gnome (4 -> 68, Branstock 837). Class masks unchanged; every pair is in playercreateinfo.
