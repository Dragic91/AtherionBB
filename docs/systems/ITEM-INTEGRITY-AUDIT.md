# Item integrity audit (2026-11-18)

Owner goal: "everything in game fully perfect, no placeholders, nothing that does not work, nothing without a
purpose". This audit covers the items a Bronzebeard (Atherion) player can obtain. Placeholder names and empty
vendors were handled earlier (`PLACEHOLDER-AUDIT.md`, `VENDOR-AUDIT.md`) and are not repeated here.

Core branch `bb/item-integrity` (worktree `E:\Bronzebeard\wt\core-items`, base `bronzebeard/main` 06759727a), commit
44315e3e7:
- `data/sql/updates/pending_db_world/rev_20261204_01_bb_item_integrity.sql`
- `data/sql/updates/pending_db_world/rev_20261204_02_bb_head_of_onyxia_quest_relations.sql`
- `src/server/coa/AscensionTierTokenVendor.cpp` (2 lines)
- scenarios `bb-item-integrity-fixes`, `bb-item-tier-vendor-quest-turnins`

`codestyle-sql.py` and `codestyle-cpp.py` pass, every statement passes `EXPLAIN` against `bb_world`, and
`catalog.py --check` and `run.py validate` pass. **Not built, not applied, not run.** A release gate was running,
so `verify_all.py` was not run and nothing was restarted. The C++ change needs a build.

## Method

Read-only: the live `bb_world` (exported with SELECTs), the server DataDir DBCs (`~/bb-runtime/run/data/dbc`: Spell,
ItemDisplayInfo, ItemSet, SkillLineAbility, NPCTrainer, Map, Item, ChrClasses, VanityCollection, ItemAppearances),
and the core source.

**Reachable** maps are the Map.dbc expansion 0 maps, without these:
- the test maps 13/25/29/35/37/42/44/169/449/450/451/929;
- every map whose `dungeon_access_template` minimum level is above 60. Naxxramas 533 is level 80 here, Karazhan is
  level 68, and the TBC/WotLK instances are closed too.

Spawns that exist only in events 17/31/130/194/195 do not count. Creatures that reachable SmartAI summons also count.

**Obtainable** items come from:
- loot of reachable creatures and GOs, pickpocketing and skinning, with references followed;
- fishing, mail and spell loot;
- reachable vendor lists and the script lists named in VENDOR-AUDIT;
- event vendors, starting items and the shop;
- rewards of available quests and items the quests provide;
- contents of obtainable containers, prospecting and milling;
- crafted results of learnable spells: reachable trainers, recipe items, SkillLineAbility auto-learn and discoveries;
- the C++ reward tables (Molten Core pools, world-boss heroic loot, call-board and prestigious caches, Ethereal
  Bazaar pool and set caches, worldforged upgrades, challenge, achievement, login and recruit rewards).

Result: **45,822 items**. Without the C++ tables it is 26,210.

## Counts per check

| Check | Hits | Outcome |
|---|---:|---|
| On-use / equip spell missing from Spell.dbc + `spell_dbc` | 0 | – |
| Item `ScriptName` not registered in C++ | 3 | works: the change potions register `item_coa_change_potion` through a constant (mod-coa-change-potions) |
| Use spell only DUMMY/SCRIPT_EFFECT with no `spell_script_names`/`spell_scripts` | 2,462 | 1,585 left after removing items with an item script or a spell id in C++; 83 after removing VanityCollection / ItemAppearances tokens (collection system); of those, 35 have a SmartAI spell-hit or condition handler. The rest are below |
| Use spell is SEND_EVENT with no `event_scripts` | 4 | uncertain (see left alone) |
| Display id missing from the client's ItemDisplayInfo.dbc | 3 | **fixed** (all obtainable). In the whole `item_template`, 30,360 rows have one; none of the others is obtainable |
| Recipe teaches a missing spell / creates a missing item | 0 / 0 | – |
| Recipe rank above what Bronzebeard trainers reach (300; Jewelcrafting/Inscription refused below TBC by `Trainer.cpp`) | 210 | left alone (133 Jewelcrafting designs, 77 TBC/WotLK recipes) |
| Item set missing in ItemSet.dbc / bonus spell missing | 0 / 0 | – |
| Set bonus thresholds no obtainable piece set reaches | 19 sets | left alone: TBC battlegear/PvP/BoJ sets and one T7 set, whose stages are not open. Every Classic tier set is complete through vendor tokens plus call-board/prestigious caches (C++) |
| ItemSet.dbc lists a piece that has no `item_template` | 3 sets | client tooltip only (403, 1269, 60106) |
| Class mask excludes all 9 classes | 32 | **6 fixed**; 26 left (see below) |
| Race mask excludes all playable races | 0 | – |
| Required level > 60 | 1,689 | left alone. 506 come only from the C++ caches (stage-gated), 270 crafts are not learnable at 300, and 180 are on vendors (VENDOR-AUDIT already left these). 733 are drops, almost all from the level-63 Karazhan-crypt mobs and the Grim Batol dragonkin, through CoA world-loot references |
| Quest-starting item whose quest is missing or closed | 8 | **2 fixed** (Head of Onyxia); 6 left |
| Item teaches a stock class spell that has a Reborn twin | 53 | uncertain (see below) |
| Live item-cache diff (spells, class mask, required level) on 39,922 obtainable items | ~50 spell slots | observation only (see below) |

## Fixes

| Item | Problem | Fix | Source |
|---|---|---|---|
| 18422 / 18423 Head of Onyxia | starts quest 16502, which does not exist: using the head does nothing | startquest 7490 / 7495 | stock AzerothCore `item_template` |
| Quests 7490, 7491, 7495, 7496 | no creature ends them, and the follow-ups have no starter, so the chain cannot be finished even with a correct head | 7490 ender Thrall 4949; 7491 starter Thrall, ender Overlord Runthak 14392; 7495 enders Bolvar 1748 + Varian 29611; 7496 starters Bolvar + Varian, ender Major Mattingly 14394 | Runthak/Mattingly: their own SmartAI "On Quest … Finished" rows for 7491/7496. Thrall/Bolvar/Varian: **INFERRED** from the Nefarian-head chain in the same DB (7783/7784, 7781/7782) and the Classic ender Bolvar |
| Overlord Runthak 14392, Major Mattingly 14394 (`npc_coa_tier_token_vendor`) | the script's gossip shows only the 13 token lists, never the quest menu. Their quests (7491/7496, The Lord of Blackrock 7784, The Journey Has Just Begun 7493/7497) cannot be turned in or taken | `PrepareQuestMenu` before the token options (C++) | the stock gossip pattern; npcflag 131 includes questgiver |
| 1009302 Stormfang Pelt, 1009303 Scarred Owlcat Pelt, 1009304 Tide-Warped Hide (Apex trophies, 100% from Stormfang/Vaelthara/Nytharos) | displays 68758-68760 exist only in the server table `itemdisplayinfo_dbc`, so the client shows a "?" icon | displays 1166 / 4505 / 138901 (`item_template` + `item_dbc`) | 138901 has exactly the icon the server row names. The client has no pelt_07/08 icon, so 1166 (wolf pelt) and 4505 (scarred cat hide) are **INFERRED** |
| 222739 Tome of Polymorph: Frogduck (Millhouse) | AllowableClass 512 (Hero only): no Bronzebeard class may use it | -1 | live Bronzebeard item cache (-1) |
| 44793 Tome of Polymorph: Rabbit (Noblegarden vendors) | 512 | -1 (still needs Polymorph 118 or its twin) | **INFERRED** (the stock mask includes mage; same as Frogduck) |
| 1178656 Stormhammer, 1178924 Carnage Incarnate (Guardian of Time lists 9781013/9781021), 1178864 Flagellation (Defias Pillager), 1178874 Retaliatory Justice (Defias Highwayman) — Mystic Scrolls | 512 | -1 | **INFERRED**: every other scroll in those lists is -1, and Stormhammer/Carnage Incarnate are Bronzebeard Mystic Enchants (stumpergamer tracker). The live cache sends 512 for three of them, which this core reads as "no Bronzebeard class" |

## Left alone, and why

| What | Why |
|---|---|
| Direbrew's Dire Brew 38280/38281, Faded Lovely Greeting Card 49641/50320, Damaged Necklace 43297 (quests MinLevel 75-77) | stock WotLK holiday quests. Their quest level is a progression question, not a data error; the items still sell |
| Magtheridon's Head 32386 | from a TBC-stage cache only |
| Explosives / Remote Detonators 5692-5695 (Covert Ops - Alpha 1079) | events 691-694 have no `event_scripts`, as in stock AzerothCore. The quest still completes from the plans in GO 3091. No source for the scripts |
| Use-dummy items with no handler found (uncertain, need an in-game check): fireworks 5740/9315/9318/19026, wrapping paper 5042/5048/17307, Savory Deviate Delight 6657 (custom spell 553042), Idol of the Magma Beast 15959/215959/315959, Rune of Metamorphosis 19340, Renataki's Charm 19954, Shadowmoon Insignia 32501, Mudskunk Lure 19974, Silver Shafted Arrow 22200, Book of Healing 705590, Outlaw's Pardon 777218, Unlock Talent Loadout 1179288, Case/Scroll of Fortune 1278048/1278049 and 97913… (CoA token redeemers), Summoner's Stone 9707100, Amphora 559898 (pending water-source fix) | many fire a client visual only, or are handled by code keyed on something other than the spell id. "No script row" alone is not a defect (defects.md) |
| 53 class books / tomes teaching stock spell ids (AQ20/AQ40 rank books such as Tome of Frostbolt XI → 25304; Dire Maul books; Millhouse's utility tomes 1500126-1500141) | the Reborn trainer already teaches the Reborn ranks: 1125304 and the others are in NPCTrainer.dbc and in the Reborn skill lines (class mask 128). The book adds a stock copy beside them. Changing the book to the Reborn id, or retiring it, is an owner decision. Millhouse's tomes give cross-class spells (Levitate, Eye of Kilrogg…) to every class; they are CoA design and not in the live Bronzebeard cache |
| 133 Jewelcrafting designs (22 Classic vendors, e.g. Mythrin'dir, Daniel Bartlett) and 77 TBC/WotLK recipes | Jewelcrafting/Inscription are refused below TBC (`Trainer.cpp`), and the cap is 300. VENDOR-AUDIT already kept above-cap stock as harmless. Owner question: remove them from Classic vendors? |
| Level 61-80 drops from the Karazhan-crypt mobs 7370/12377-12380 (level 63, CoA "World Loot Level 68-70") and Grim Batol 1046-1050 (TBC greens), and WotLK food/potions on Onyxian Warder 12129 | creature levels and loot design come from stock/CoA; a progression question for the owner |
| Class mask: 20 DK glyphs, Winged Steed of the Ebon Blade 40775 | DK-only by design. The glyphs are Inscription crafts, which cannot be learned here. Thalanor stands in Acherus |
| Ethereal set caches with missing members: Kezan Prisoner's Attire 99003 (49429), Dark Ranger General's Kit 210740 (210743), Thirsty Gladiator's Chain Armorset 1005774 (1005764), Primal Garments 213347 (all 8) | the members are in no item_template, the client Item.dbc or the live cache. The module skips them, so the caches give an incomplete set. Not fixable from data (Primal Garments is already VANITY-INCARNATION D8) |
| Live-cache differences: off-hand "Spell Mastery" equip spells 460015-460039 missing on 18 off-hands (Grand Marshal's/High Warlord's tomes 23452/23453/23469, Stromgarde Spell Tome 415001, TBC frills); PvE Power values on ~11 TBC greens; Tough Scorpid patterns | tuning parity, not a broken item. Stromgarde's live equip spell 304050 is not in our Spell.dbc |

## In-game checks (after the branch is built and deployed)

1. Horde, GM: `.additem 18422`, right-click the head. Correct: the quest window "Victory for the Horde" opens (before:
   nothing). Accept it, talk to **Thrall** (Orgrimmar) and turn it in. "For All To See" is offered; take it to
   **Overlord Runthak** (Valley of Strength). His window lists the quest above the token options. Turn it in: his
   SmartAI action list 1439200 runs (the stock head-on-a-pike / Rallying Cry event; UNVERIFIED that it is complete).
2. Alliance: `.additem 18423`. "Victory for the Alliance" goes to **Highlord Bolvar** or **King Varian**, then
   "Celebrating Good Times" goes to **Major Mattingly** (Stormwind gate). Mattingly lists the quest and still offers
   the token lists.
3. Talk to Runthak/Mattingly with no quest. Correct: the 13 "Tokens …" options are unchanged.
4. `.additem 1009302`, `1009303`, `1009304`. Correct: wolf pelt, cat hide and violet scales icons in the bag (before:
   a red "?").
5. Mage: `.additem 44793` (Tome of Polymorph: Rabbit), use it; it teaches Polymorph (Rabbit). Any class:
   `.additem 1178656` (Mystic Scroll: Stormhammer) is usable (not red).

Scratch evidence (not in git): export TSVs and scripts in the session scratchpad
(`exp\`, `py\build.py`, `py\checks.py`, `py\sets.py`, `py\livediff.py`).

## Overnight decision (2026-11-18)
- 312 Jewelcrafting designs removed from 63 vendors (rev_20261204_03): Jewelcrafting cannot be trained on Atherion.
- Left for the owner: level 61-80 CoA loot on level-63 mobs (progression design), 53 class books teaching the stock rank next to the Reborn rank.

## Batch 5 (2026-11-18, bb/content-audit-5, OWNER-DECISIONS CA-1)
- 47 class books re-pointed to the Reborn rank (rev_20261213_01: `spellid_2 + 1100000`, trigger 6, Learning 55884/483; RequiredSpell stays stock, `HasSpellOrTwin` accepts the twin). Scenario `bb-items-class-books-teach-reborn-ranks`.
- Millhouse's 6 cross-class tomes (1500126, 1500128, 1500134-1500136, 1500141) keep the stock spell: their Reborn ids are other spells (Levitate 1101706 is level 34 with a reagent, the tome's 1706 is level 18).
- Paladin Charger quest 7647 no longer also casts RewardSpell 23215 (teaches stock 23214); the reward item teaches 1123214 (rev_20261213_04, scenario `bb-quests-charger-7647-reborn-only`).
- Side note kept: Charger item 1175635 has AllowableClass -1 (stock CoA data; only quest 7647 gives it).
