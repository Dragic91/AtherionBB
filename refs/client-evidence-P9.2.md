# Client evidence for INFERRED values (P9.2)

Checked 2026-11-12, read-only. Each value marked INFERRED (or UNVERIFIED in the four notable rows C02, D01, F01, G01/B04)
in `docs/systems/<ID>.md` was looked up in the shipped client's data and in the Bronzebeard caches. Every value gets one
of three outcomes:

- **CONFIRMED**: the client or a cache gives the value we use.
- **CONTRADICTED**: it gives a different value. That value is the fix, listed in the `## Client evidence (P9.2)` section of
  the system doc.
- **NO-EVIDENCE**: nothing in the client or the caches settles it. The value stays INFERRED.

Raw outputs: `docs/evidence/P9.2-raid-trials.txt`, `docs/evidence/P9.2-items-mounts-vanity.txt` and
`docs/evidence/P9.2-searches.txt`. Only short strings and numbers are quoted. No client file is in git.

## Sources

| Id | Source (exact path) | Provenance |
|---|---|---|
| DBC | `/home/bronzebeard/bb-runtime/run/data/dbc/<Name>.dbc` (server DataDir; read from scratch copies) | `client_dbc.py --original` set; `client-dbc.manifest.json` created 2026-11-11T17:54:50Z. The hashes of Spell.dbc (patch-T.MPQ, `d3dd6072…`), VanityCollection.dbc (patch-M, `aae91e8c…`), ItemSpells.dbc (patch-S, `3aa71495…`) and ChallengeSpells.dbc (patch-S, `4e01af63…`) match the manifest. |
| LUA | `Data\patch-B.MPQ` → `Interface\…` (read from the earlier read-only extraction `E:\Bronzebeard\work\z03\coa\patch-B\Interface\`) | The only archive with addon Lua. It is CoA's patch of Ascension's interface code (`refs/client-facts.md`). |
| JSON | `E:\Bronzebeard\game\client\Data\Content\*.json` | Pristine snapshot, read only. |
| WCR | `E:\Bronzebeard\refs-data\hertigservices__ascension-data\cachedata\by-mode\warcraft-reborn\<cache>.tsv.gz` | Bronzebeard WDB caches, 2025-10-30 → 2026-09-04 (`refs/external-data-sources.md` #1). |

Tools are scratch scripts outside the repo and run with `python3 -I`: `dbcdump.py` (generic WDBC), `spell.py` and
`raidtrial.py` (Spell.dbc 3.3.5 layout) and `cg.py` (cache grep). mpqcli was not needed. Every Lua file came from the
existing extraction, and no MPQ was opened.

## Summary

| Outcome | Count | Items |
|---|---|---|
| CONFIRMED | 3 | D05-1, D05-6, V-1 |
| CONTRADICTED | 6 | A04-1, D05-2, D05-8, F01-1, F01-2, V-2 |
| NO-EVIDENCE | 26 | A09-1, B01-1, B06-1, C02-1, C05-1..4, D01-1..4, D03-1, D05-3, D05-4, D05-5, D05-7, E02-1..4, E04-1, E07-1, E07-2, F03-1, V-3 |

The biggest finding: **the client holds the real Raid Trial modifiers** in `Spell.dbc` (D05-2). The earlier audit said
these spells were absent (D05-8), but they are present in the DataDir Spell.dbc.

---

## A04 — Race/class combos (Undead Paladin mount)

| # | Value in docs | Outcome | Client/cache value | Source |
|---|---|---|---|---|
| A04-1 | Delivery of Undead Warhorse 364435 / Charger 364436: Horde paladin trainers (trainer 4) teach them at level 20/40 for 3,500 copper (`rev_20261111_bb_a04_01_undead_paladin_mounts.sql`) | **CONTRADICTED** | Items 559202 "Undead Warhorse" / 559203 "Undead Charger": *"Can be obtained this mount by completing the custom epic quest chain for Undead Paladin!"*. They are vanity mounts: on use they learn mount spells 364437/364438. Required level 20/40, AllowableRace 16, BuyPrice 0. No quest of the chain is in the WCR questcache. | DBC `VanityCollection.dbc` rows 11125531, 11125532 (field 1 item, field 42 text); DBC `ItemSpells.dbc` rows 37323, 37324 (spell 55884, spell2 364437/364438 trigger 6); WCR `itemcache` 559202, 559203 (captured 2026-07-20) |

## A09 — XP rates (LFG boss XP)

| # | Value | Outcome | Note | Source |
|---|---|---|---|---|
| A09-1 | Equal split of the completion XP across the dungeon's bosses | NO-EVIDENCE | LFGData.json has completion-quest rewards only | JSON `LFGData.json`; searches S1/S3 (`P9.2-searches.txt`) |

## B01 — Mystic Enchants (slot unlock levels)

| # | Value | Outcome | Note | Source |
|---|---|---|---|---|
| B01-1 | Rare 1-3 = 10, Rare 4-6 = 25, Epic 1 = 15, Epic 2-3 = 25, Legendary = 30, Artifact = 35 | NO-EVIDENCE | The client reads `CONFIG_<QUALITY>_RANDOM_ENCHANT_UNLOCK_LEVEL_<n>` from the server, defaulting to 1. No Reborn level is in client data. | LUA `Interface\FrameXML\Util\EnchantCollectionUtil.lua:105`; DBC `Tutorial.dbc` "Fully Loaded" (counts only) |

## B06 — Monster scaling (test triage)

| # | Value | Outcome | Note | Source |
|---|---|---|---|---|
| B06-1 | Faerie Fire resisted because of linear magic resistance | NO-EVIDENCE | A diagnosis of a server roll, not a data value | — |

## C02 — Worldforged

| # | Value | Outcome | Note | Source |
|---|---|---|---|---|
| C02-1 | Upgrade rune costs computed (`Worldforged.CostFactor = 1.0`) | NO-EVIDENCE | No cost table in Lua or DBC text. The ItemExtendedCost rows that charge 375250 are not mapped to items. | `P9.2-searches.txt` C02 |

## C05 — World bosses

| # | Value | Outcome | Note | Source |
|---|---|---|---|---|
| C05-1 | The world shrine stands at the graveyard's world-map point | NO-EVIDENCE | No world-boss POI in the client | LUA `Ascension_POI\StaticPOIs\*.lua` |
| C05-2 | Dragon spawns in 885-888 at the portal spot; Azuregos 40 yd from his graveyard | NO-EVIDENCE | Caches hold no positions | — |
| C05-3 | Lord Kazzak's spawn in 882 mirrors the Tainted Scar | NO-EVIDENCE | — | — |
| C05-4 | Exit-portal names and shrine positions | NO-EVIDENCE | The WCR gameobjectcache has only shrine names (280142, 280144, 280148, 280150, 380138; already used). It has no exit-portal object. | WCR `gameobjectcache` |

## D01 — Hardcore Trials / Challengers

| # | Value | Outcome | Note | Source |
|---|---|---|---|---|
| D01-1 | Each Challenger's zone, inferred from name/race (Grogmar → Valley of Trials, Nahote → Camp Narache, Bynar → Coldridge, Ildrailya → Shadowglen) | NO-EVIDENCE | The mount names support the races (Grogmar's Snarler, Nahote's Kodo, Bynar's Charger, Ildrailya's Warsaber, Vilria's Dreadsteed, Flizza's Shredder). No client row ties an NPC to a zone. Every POI marker uses the Stony Tark tooltip. | DBC `Creature.dbc` rows 56432-56441, 126937-126948; LUA `GameObjectPOIs.lua:2266-2405` |
| D01-2 | Sunstrider Isle and Ammen Vale get Stony Tark ("no named Challenger known") | NO-EVIDENCE | The client names two more Challengers, 10157361 **Fahrii** and 10157362 **Sarnisa** (displays 213973/213975, absent from the DBCs). They are not in the WCR creature cache, so no source shows them on Bronzebeard. They are candidates only. | DBC `Creature.dbc` rows 126947, 126948 |
| D01-3 | Import the ~33 missing client trials | NO-EVIDENCE | Challenge.dbc has no column that marks Bronzebeard rows | DBC `Challenge.dbc` |
| D01-4 | Darith Trophyvane 180888 stock unknown (list empty) | NO-EVIDENCE | Lead only: Trial Master's Trophy 97751 is *"traded to a Challenge Master for exclusive cosmetics"*. The Trial Master's plate set 8210138-8210145 and 8210172 is in the WCR cache, and ItemExtendedCost 20057-20084 charges 1-100 trophies. No item → price map exists. | WCR `itemcache` 97751, 8210138-8210172; DBC `ItemExtendedCost.dbc` |

## D03 — Adventure Mode

| # | Value | Outcome | Note | Source |
|---|---|---|---|---|
| D03-1 | Harrison Jones 179541 beside Stony Tark in Stormwind/Orgrimmar | NO-EVIDENCE | No POI or position in client or caches | `P9.2-searches.txt` D03 |

## D05 — Raid Trials

| # | Value in docs | Outcome | Client/cache value | Source |
|---|---|---|---|---|
| D05-1 | Challenge.dbc field 50 = **3** means 3 levels at release | **CONFIRMED** | Field 50 = 3 on all 23 Raid Trial rows (440-462) and 0 on the 274 other rows. Levels 1-3 have hand-tuned per-raid auras. Levels 4-10 share one template (boss +30/+30/+11 % in every raid), and levels above 10 have no spells. | DBC `Challenge.dbc` 440-443 fields 49 (map), 50; `Spell.dbc` 470xxx-480xxx |
| D05-2 | Per level: creature health +10 %, creature damage +10 %, healing between players −5 % (`RaidTrials.*`, D-025) | **CONTRADICTED** | Three auras per level: **Minion** 470xxx on every creature (phys dmg % / magic dmg % / base health %), an extra **Boss** 475xxx on bosses, and **Player** 480xxx on players (healing done %). Levels 1-3: Onyxia 8/8/13, 19/18/16, 32/29/25, boss +3/+3/0, +4/+4/0, +7/+7/0, healing −30/−35/−40. ZG 28/19/15, 36/32/20, 58/53/25, boss 7/7/0, 7/7/0, 14/14/0, healing −30/−35/−40. MC 20/20/10, 28/28/20, 48/48/25, boss 4/4/0, 4/4/0, 14/14/0, healing −30/−35/−40. BWL 107/78/99, 124/83/114, 141/88/130, boss 30/30/11 at every level, healing −40/−43/−46. The player text says *"Creature and Boss Physical Damage increased by $470323s1%"*, so bosses get the Minion aura **and** the Boss aura (BWL names both). | DBC `Spell.dbc` 470123-470432, 475123-475432, 480123-480432 (aura 79 misc 1/126, aura 282, aura 136 misc 127; DieSides 1, so value = BasePoints + 1); `ChallengeSpells.dbc` cols 7/8/9 = player/boss/creature; full table in `P9.2-raid-trials.txt` |
| D05-3 | First-clear Runes 25,000 / 37,500 / 50,000, repeats half | NO-EVIDENCE | The reward *types* are confirmed: *"Marks of Ascension, Triumphant Raider Tokens, and unique cosmetics"* (375250 = Mark of Ascension). ChallengeRewards 440-443 hold only achievements (61021…, "Realm First!" 64021…), with no amounts. | DBC `Challenge.dbc` 440-443 description; `ChallengeRewards.dbc` (200 rows each, item 0); `Achievement.dbc` 61021, 64021 |
| D05-4 | Triumphant Raider Tokens 98464 = level number | NO-EVIDENCE | — | as D05-3 |
| D05-5 | Mazoga Museda display 1319 | NO-EVIDENCE | The client's own display is 179542/179543. CreatureDisplayInfo.dbc has no row for it, so the stand-in stays. | DBC `Creature.dbc` rows 55311, 55312; WCR `creaturecache` 179542, 179543 |
| D05-6 | Mazoga spawns beside Varian (Stormwind Keep) and Thrall (Grommash Hold) | **CONFIRMED** (room level) | Token text: *"you can find Museda within the Alliance Throne Room or the Horde Throne Room"* | WCR `itemcache` 98464 |
| D05-7 | Triumphant Raider's set 1560868-1560876 at ItemExtendedCost 4227 = 6 tokens | NO-EVIDENCE | Rows 4222-4229 and 5300-5324 cost 1-200 tokens. No item → cost map exists. | DBC `ItemExtendedCost.dbc` |
| D05-8 | Audit statement: the level auras are absent from Spell.dbc / `spell_dbc` | **CONTRADICTED** | All 120 auras for levels 1-10 of 440-443 are in the DataDir Spell.dbc (sha256 matches the manifest). Only level 11-100 IDs such as 470422 are absent. | DBC `Spell.dbc` (`P9.2-raid-trials.txt`) |

## E02 — Onyxia

| # | Value | Outcome | Note | Source |
|---|---|---|---|---|
| E02-1 | Onyxia level 63 | NO-EVIDENCE | No creature level in client or cache. LFGDungeons rows 257/434/449/464 are the level-80 WotLK rows. | DBC `LFGDungeons.dbc` |
| E02-2 | Onyxian Warder level 62 | NO-EVIDENCE | — | — |
| E02-3 | Onyxian Whelp level 56-58 | NO-EVIDENCE | — | — |
| E02-4 | Loot counts and the 100 % backpack | NO-EVIDENCE | Loot is server-only | — |

## E04 — High Risk

| # | Value | Outcome | Note | Source |
|---|---|---|---|---|
| E04-1 | `HighRisk.DisconnectGraceSeconds = 30` | NO-EVIDENCE | — | `P9.2-searches.txt` E04 |

## E07 — Blood Bowl

| # | Value | Outcome | Note | Source |
|---|---|---|---|---|
| E07-1 | Weekly on Sunday 18:00, 60 min (game_event 199) | NO-EVIDENCE | No schedule in the client. The client knows two Blood Bowl game events, `BloodBowl = 127` and `BloodBowl2 = 921`, but no Lua uses them. That is a hint that live had two runs; our id 199 is server-side. | LUA `Interface\SharedXML\Enum.lua:835-836` |
| E07-2 | Chest 978035 → 1× Treasures of Azeroth 978059 | NO-EVIDENCE | 978035 "Spoils of Blood" exists (class 15, Quality 6, item level 61). Its contents are server-only. | WCR `itemcache` 978035 |

## F01 — Crafting (upgrade kits)

| # | Value in docs | Outcome | Client value | Source |
|---|---|---|---|---|
| F01-1 | 41509 "Bolt of Frostweave Upgrade Kit" is a kit with no use spell (`spellid_1 = 0`) | **CONTRADICTED** | 41509 is not a kit in the client: Item.dbc class 0 / subclass 8, use spell **55536** (the stock Frostweave Net ID; absent from Spell.dbc and `spell_dbc`), created ×5 by spell 117614. The client's Frostweave kit is **135293** (created by 94802, uses 94803 "Use this upgrade kit to upgrade your crafted item to the next level."), which is already bound. | DBC `Item.dbc` 41509; `ItemSpells.dbc` rows 6910, 19729; `Spell.dbc` 94802, 94803, 117614 |
| F01-2 | 135078 "Thorium Setting Upgrade Kit" has no use spell | **CONTRADICTED** | Use spell **94268** (trigger 0, same row shape as 135293). 94268 is absent from Spell.dbc and `spell_dbc`. Its siblings, such as 94220 "Bronze Setting Upgrade Kit" (effect 53, misc 20912), are present. | DBC `ItemSpells.dbc` row 19695; `Item.dbc` 135078 (class 0/6, display 4826) |

## F03 — Profession trainers

| # | Value | Outcome | Note | Source |
|---|---|---|---|---|
| F03-1 | Refusal text "The Beginner's Book of Artisans only trains characters up to level 15. …" | NO-EVIDENCE | No such string in DBC, Lua or npccache | `P9.2-searches.txt` F03 |

## G01 / B04 — Vanity Store / Ethereal Bazaar price list

The client `VanityCollection.dbc` carries prices: field 4 DonationPoints (0 on every row), field 5 SeasonalPoints (194 rows)
and field 6 BazaarTokens (49 rows). The core already defaults to field 6 (`AscensionCompat.cpp:6224`).
`coa_client_vanity_collection` has 1 row (57000, all 0).

| # | Value in docs | Outcome | Client value | Source |
|---|---|---|---|---|
| V-1 | Tiraxis list prices (npc_vendor ExtendedCost) for items the DBC prices | **CONFIRMED** | 22 rows match field 6: 13 on 900008, 9 on 900012 | DBC `VanityCollection.dbc` field 6; `ItemExtendedCost.dbc` (token 975001); bb_world `npc_vendor` 900008-900012 |
| V-2 | Same, rows that differ (3 vendor rows and 9 `ethereal_bazaar_pool` rows) | **CONTRADICTED** | Vendor 900008: 818046 Potion of Experience **35** (we charge 100), 818059 Aura of Experience **250** (350). Vendor 900012: 1179269 Keeper's Scroll: Crafting Speed **100** (60). Pool: 98457 Book of Ascension 350 (300), 134987 and 750750 Book of Artisans 350 (300), 113671/113672 Beastmaster's Whistle 3000 (300), 898070 Battle Horn 700 (350), 1777008 (not in the WCR cache), 1777028 Thermal Anvil and 1777064 Portable Sawmill 500 (350) | as V-1; bb_world `ethereal_bazaar_pool` |
| V-3 | Lists 900010 (Stones of Retreat) and 900011 (Heirlooms), and the rest of 900008/900009 | NO-EVIDENCE | 106 + 32 + 17 rows have field 6 = 0, and 61 + 14 + 22 + 9 + 4 items have no VanityCollection row. The lists themselves (which items live sold) are not in the client. | as V-1 |

## Fix list (for the next fix batch; details in each system doc)

| Row | Table / file | Key | Column | Value |
|---|---|---|---|---|
| A04 | `trainer_spell` (rev_20261111_bb_a04_01) | TrainerId 4, SpellId 364435 / 364436 | (row) | remove the trainer route; deliver item 559202 (level 20) and 559203 (level 40) as rewards of an Undead Paladin quest chain (the content needs an owner decision: no quest data exists) |
| D05 | `mod-bb-raid-trials` (`RaidTrials.cpp` / conf) | levels 1-3 per raid | modifiers | cast the client spells instead of fixed %: creatures 470[1-4]2[3-5], bosses 470… + 475…, players 480…, using the values in the D05 table above |
| D05 | `docs/systems/D05.md` gap 2 | — | text | the auras exist in Spell.dbc; no `spell_dbc` rows are needed for levels 1-10 |
| F01 | `item_template` | 41509 | — | not a kit: keep it out of the kit catalogue; `spellid_1` = 55536 only if that spell row is ever restored (Northrend, D-022) |
| F01 | `item_template` | 135078 | `spellid_1` / `spelltrigger_1` | 94268 / 0, plus a `spell_dbc` row 94268 (effect 53, misc 20912, as sibling 94220) and `spell_script_names` (94268, `spell_ascension_upgrade_kit`) |
| G01 | `npc_vendor` | 900008 / 818046 | `ExtendedCost` | 41021 (35 tokens) |
| G01 | `npc_vendor` | 900008 / 818059 | `ExtendedCost` | 2990 (250) |
| G01 | `npc_vendor` | 900012 / 1179269 | `ExtendedCost` | 2983 (100) |
| G01 | `ethereal_bazaar_pool` | 98457, 134987, 750750 | `extended_cost` / `price` | 3015 / 350 |
| G01 | `ethereal_bazaar_pool` | 113671, 113672 | `extended_cost` / `price` | 10359 / 3000 |
| G01 | `ethereal_bazaar_pool` | 898070 | `extended_cost` / `price` | 10336 / 700 |
| G01 | `ethereal_bazaar_pool` | 1777008, 1777028, 1777064 | `extended_cost` / `price` | 3016 / 500 (the `band` may change with the price) |
