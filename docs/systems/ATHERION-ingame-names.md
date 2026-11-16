# Atherion in-game names: "Ascension" brand texts (2026-11-16)

Owner (D-040, 2026-11-15): every player-visible mention of the old brand "Ascension" reads "Atherion". Core branch
`bb/atherion-ingame-names`, commit 654de717f. Builds on rev_20261128_91/92 and rev_20261129_01 (shop items, slugs).

## Rule: brand or lore

A text is renamed only when both hold:
1. AzerothCore itself does not ship it: `data/sql/base/db_world/*.sql` (ACDB 16.0.0, the upstream base in the CoA tree;
   `upstream/master` is not fetched in this clone) has no such row. Stock rows that say Ascension are lore and stay:
   Seal of Ascension items 12219-12344 and objects 175321/175322, Garb of Royal Ascension 21838, Vrykul Scroll of Ascension
   33314-33346, Legguards/Legplates of Ascension 47121-47465, Halls of Ascension texts (npc_text 3308/3309/3579, quests
   4742/4743/4974/6502), quest titles 6601 "Ascension..." and 11249/11260 "Stop the Ascension!", creature_text 23671/24118,
   broadcast_text and every `*_locale` row (all stock French/Spanish words).
2. "Ascension" names the server: CoA's own rebrand rev_20260921_10 listed 59 of the item names as "Ascension means the
   server"; the rest are the same families (Book/Path/Runes/Marks of Ascension, "the Ascension shop", "on Ascension").

Kept on purpose (custom rows, but not the brand or tied to a client spell name): Holy/Accelerated Ascension skill cards
and scrolls, Mythical Boon: Ascension, Hand of Ascension (mount spell 9931317), Orb/Potion/Aura/Soul/Heart of Ascension,
Val'kyr Ascension Signet, Mantle of Ceremonial/Twilight Ascension, Staff of Hir'eek's Ascension, Blade of Nascent
Ascension, Mythic/Heroic/Bloodforged copies of the stock names, the collision object 2300328, the disabled XP hotspot
"Ascension" (11211, enabled=false), developer comments, ScriptNames and config keys. "Aetherion" (stock Wrath lore) is untouched.

## What changed (live `bb_world` counts, 2026-11-16)

| Group | Rows | SQL |
|---|---|---|
| item names (Ascension Appearance x8, 14 companion books, 4 tabards, 3 caches, Battleplate set x8, Flames, Vestments, Mark of Ascension 111381, Rune of Ascension 375250, Challenge Reward: Mark, 16 pouches, Music Box, Survival Guide) | 60 | rev_20261130_01 |
| item_set_names (Battleplate set links) | 8 | rev_20261130_01 |
| tooltips "... or the Ascension shop." | 782 | rev_20261130_01 |
| tooltips "tier Tokens on Ascension" | 238 | rev_20261130_01 |
| tooltips naming Marks/Runes of Ascension | 58 | rev_20261130_01 |
| tooltips "The Book of Ascension allows ..." | 11 | rev_20261130_01 |
| 98484 "Rewarded for playing on Atherion.", 98570 Path to Atherion | 2 | rev_20261130_01 |
| 101493 Northrend Travel Guide: ascension.gg Discord sentence removed | 1 | rev_20261130_01 |
| creature names: 17 Book of Ascension trainers + 2 Path to Ascension credit markers | 19 | rev_20261130_02 |
| subnames: Lil' Al'ar "Atherion Reborn Exclusive", Guardian of Time "Runes of Atherion" | 2 | rev_20261130_02 |
| npc_text 22, 19107, 19108 (Book help), 40854, 90007 (Atherion Shop), 420431 (Guardian) | 6 (11 fields) | rev_20261130_02 |
| gossip 9990400/0 "Rune of Atherion Pouch" | 1 | rev_20261130_02 |
| quest titles Path to Ascension (178) / Path to Ascension Wildcard (13) | 191 | rev_20261130_02 |
| QuestCompletionLog / LogDescription / QuestDescription brand lines | 51 / 1 / 13 | rev_20261130_02 |
| Honorable Combat (High Risk) quests: project-ascension.fandom.com links removed | 10 | rev_20261130_02 |
| coa_client_spell_description 499948 "Atherion Lamborghini" | 1 | rev_20261130_02 |
| GM help .localtransmogall / .localvanityall / .testzone runes | 3 | rev_20261130_02 |

1463 rows in all, every UPDATE limited to an explicit id list (`REPLACE`, idempotent). A dry simulation over a dump of the
live rows left no brand occurrence outside the kept list. C++ messages naming the currency now say "Runes of Atherion"
(CoALevelBoostNpc, CoATestZoneBonus, WorldforgedStore); server log lines are unchanged.

## Not reachable from the server

The Ascension client's own UI (Path to Ascension book title from Tutorial DBC, `Ascension_*` addons, Spell.dbc tooltips
that may say Runes of Ascension) is client data: a client patch would be needed. UNVERIFIED which client strings say it.

## Tests

- New `bb-atherion-ingame-names`: item queries (375250, 509894, 499992, 98484, CONTROL 12344 Seal of Ascension),
  creature queries (75115, 9780012), npc_text 40854, quests 100466/580146 (CONTROL 6601), and `world_text_rows` guards
  (Path/Book/Rune of Ascension only in comment columns; no Runes/Marks/Mark of Ascension, Ascension shop/Shop,
  "on Ascension", ascension.gg, project-ascension anywhere).
- Updated as deliberate deviations from the live caches: `bb-b02-ascension-item-names`, `bb-P19-I2-item-query-matches-cache-1`,
  `-5`, `bb-P19-I2b-item-query-matches-cache-11`, `bb-P19-N23-creature-query-matches-cache-4`, `-5`,
  `bb-P19-N5r-creature-query-matches-cache-1`, `bb-P19-N6-gossip-and-page-text-match-cache`, `bb-P19-Q01-quest-cache-parity`,
  `bb-P19-Q456-quest-cache-parity` (label suffix "brand text reads Atherion").
- `rune-of-descension-pouch-description-4754` (CoA) still expects "Descension"; it is outside the Bronzebeard scope
  (P10-scenario-scope.md, class-gate rule).

## Status

Not verified: the release gate owned the build and verify slot. Pending for the controller: `verify_all.py --stages
source,build` and gameplay for the scenarios above, then the in-game check. SQL lint (`codestyle-sql.py --files`) passed.
