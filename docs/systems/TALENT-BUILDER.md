# Talent Builder (launcher "Talents" page)

Plan a Warcraft Reborn build in the launcher. Like the 3D armory (ARMORY-3D.md, D-032) the trees, tooltips and icons
are read **at runtime from the player's own client**; nothing client-derived is bundled, committed or uploaded.

## What the client holds (verified 2026-11-17 against `E:\Bronzebeard\game\profiles\standard`)
Evidence: `BB_CLIENT=... cargo test -p bb-model --test real_client reads_the_reborn_talent_trees -- --ignored --nocapture`.

| Table | Shape | Fields used |
|---|---|---|
| TalentTab.dbc | 37 rows x 24 fields | 0 id, 1 name (enUS), 18 SpellIcon, 20 class mask, 21 pet mask, 22 order, 23 background |
| Talent.dbc | 2384 rows x 23 fields | 0 id, 1 tab, 2 row, 3 col, 4-12 rank spells, 13-15 prereq talent, 16-18 prereq rank (0-based) |
| Spell.dbc | 209,510 rows x 234 fields (~200 MB) | stock 3.3.5a layout: 133 icon, 136 name, 153 rank, 170 description, 187 tooltip, 80-82 base points, 74-76 die sides, 40 duration, 98-100 amplitude, 92-94 radius, 46 range, 35/36 proc chance/charges, 49 stacks |
| SpellIcon.dbc | 16,396 rows x 2 fields | 0 id, 1 texture path |
| CharacterAdvancement.dbc (Ascension) | 10,255 rows, header 179 fields but **692-byte records** (byte-packed) | bytes: 0 id, 4 type (str), 8 required[3], 20 spells[9], 60 TE cost, 104 level, **120 column (1-based), 124 row** (not read by the server), 128 class type, 132 CA tab, 156 tab TE investment, 188 name, 415 connected[15] (unaligned), 479 flags, 483 realms[5] |
| CharacterAdvancementClassTypes.dbc | 46 rows | 0 id, 2 class, 5 "stock" flag: types 36-45 = Reborn Hunter ... Reborn Death Knight, 46 Reborn General |
| CharacterAdvancementEssence.dbc | 5600 rows x 9 | 1 level, 2 class, 3-6 game modes (0 = plain realm), 7 AE, 8 TE: **TE 1 at level 10 ... 51 at level 60** |

Findings:
- **No Reborn TalentTab rows.** Reborn uses the stock tabs (Arms 161, Fury 164, Protection 163, ...). Rows 450-453 are
  Conquest of Azeroth classes (Demon Hunter, Conjurer), 409-411 hunter pets.
- **Talent.dbc holds a Reborn copy of each talent**: id = stock + 110000, rank spells = stock + 1,100,000 (829 rows,
  all with Reborn spells), in the same stock tab, mostly at other positions. Their prerequisite columns still name
  the stock talent ids. 504 rows sit in tab 0 (unused).
- **The server does not use Talent.dbc for Reborn characters**: `OnPlayerCanLearnTalent` returns false for them
  (`AscensionWarcraftReborn.cpp`); talents are Character Advancement entries (`AscensionFreepickRules.cpp`): type
  Talent / TalentAbility of the Reborn class types, 1 TE per rank, required level 10 + 5 per row, tab investment
  5 per row (counted on entries with a lower gate), connected prerequisites (flag 0x200000 = at max rank).
- CA tab numbers are per spec name, shared between classes (Warrior and Paladin Protection = 7, Mage and Death
  Knight Frost = 12); the launcher maps a CA tab to the TalentTab its entries' Talent.dbc copies sit in.
- 10 Reborn class types carry talents, including Death Knight (68 talents); the builder offers the realm's 9 classes.
- Some TalentAbility entries have no Talent.dbc copy (Warrior Devastate, Single-Minded Fury); CA's own row/column
  places them (Devastate fills Protection row 8 col 1). 97 entries have a CA position that differs from their
  Talent.dbc copy; the CA position is the one consistent with the level/investment gates.

Reborn trees (9 classes x 3 tabs, 25-33 talents per tab): Warrior Arms 31 / Fury 28 / Protection 27; Paladin 26/26/26;
Hunter 26/27/32; Rogue 27/28/28; Priest 28/32/27; Shaman 25/33/26; Mage Arcane 33 / Fire 28 / Frost 28;
Warlock 28/30/26; Druid 28/30/27. 1964 rank texts, 18 keep an unresolved `$` token (left readable).

## Code
- `bb-model`: `talents` (trees; falls back to Talent.dbc with stock rules on a client without CharacterAdvancement),
  `spelltext` (`$s1 $m1 $o1 $t1 $d $a1 $r $h $n $u $x1 $12345s1 $/1000;s1 ${..} $l $g $?..[a][b] $@spelldesc`),
  `talentcalc` (rules + build code). `Dbc` reads byte offsets and byte-packed records.
- Shell (`src-tauri/src/model.rs`): `talent_data { classId }` reuses the 3D model service's open client; the 9 trees
  are built once (0.8 s debug build) and kept in memory, Spell.dbc is dropped. Icons: `http://bbmodel.localhost/spellicon/<id>.png`.
- engine-ts `facade/talents.ts`: the same rules + code for the UI (tests share cases with the Rust tests).
- ui-v3 `pages/Talents.svelte`, nav tab "Talents"; mock trees are invented (`engine/mock-talents.ts`).

## Build code
`<classId>[-<tab1>[-<tab2>[-<tab3>]]][.<level>]`: one digit (rank) per talent in each tab's row/column order, trailing
zeros and empty tabs dropped, level omitted at 60. Example: `1-352233212333515521` (51 points in Arms).
Deep link: `atherion://talents/<code>`. A code is tied to the client's tree order (a client update that reorders
talents changes what a code means; `fit` refuses codes with talents/ranks the tree does not have).

## Not verified yet
- In the real launcher window (needs the owner's client): load time of `talent_data`, icon rendering, tooltip text
  against the in-game tooltips.
- That the in-game Reborn talent UI shows the same positions as CA's column/row (inferred from the gates).
