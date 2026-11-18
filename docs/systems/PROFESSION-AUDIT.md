# Profession path audit (2026-11-18)

Owner: "everything in game fully perfect, nothing that does not work". Question: can every profession the Atherion
(Bronzebeard) realm offers be levelled from 1 to its cap (300, level cap 60, Classic maps) with what the realm provides?

Core branch `bb/profession-paths` (worktree `E:\Bronzebeard\wt\core-professions`, base `bronzebeard/main` 2ecdfb810):
- `98df28678` `rev_20261209_01_bb_profession_horde_woodcutting_trainer.sql` + `bb-profession-horde-woodcutting-trainer.json`
- `82ffead7b` `rev_20261209_02_bb_profession_refine_elementium_plans.sql` + `bb-profession-refine-elementium-plans.json`

SQL lint passed, EXPLAIN checked (bounded PK/range, the `npc_vendor` item DELETE is a 48k-row scan as in
rev_20261129_03), `catalog.py --check` passes (4,820 scenarios). Not run: `verify_all.py` (release gate 22 owns the
machine). Not merged, not pushed. New creature guid 9640600 (after NPC-services' 9640500): add a row to
`refs/parity/GUID-RANGES.md` when merging.

## Method

Read-only: live `bb_world` (applied through rev_20261201_12; main's pending rev_20261202..07 taken into account, e.g.
the six profession trainers of rev_20261202_02), server DBCs (Spell, SkillLineAbility, SkillLine, Lock, Map,
FactionTemplate) and the item-integrity export / obtainability model (`obt.pkl`: reachable drops, vendors, quests,
containers, disenchant). Scripts: scratchpad `prof/` (`trainers.py`, `cover*.py`, `faction_cov.py`, `gather.py`,
`gcov.py`, `reag.py`).

- **Trainers**: Type-2 lists with a reachable spawn (phase 1, a Classic-expansion map, not event-only), books excluded.
- **Recipe sources**: those trainer lists, obtainable recipe items, SkillLineAbility auto-learn, discovery, quest reward
  spells, the Woodworking module auto-learn (`mod-woodworking` `LearnRecipesUpTo`).
- **Coverage**: for each skill value 1..299, the best colour among learnable recipes whose reagents are obtainable
  (crafted intermediates included): orange < trivial-low, yellow < (low+high)/2, green < high (`Player::UpdateCraftSkill`).
  Gathering: orange < req+25, yellow < req+50, green < req+100 (`UpdateGatherSkill`); skinning req from creature level.
  Run for trainer-only, then per faction (vendor faction via FactionTemplate hostility), then without spec recipes.
- **Ranks**: every rank spell (SKILL_STEP 1..4) on a reachable trainer; specialisation quests: starter/ender spawned, quest
  available, required items obtainable.
- **Tools/foci**: TotemCategory (Spell field 222) and RequiresSpellFocus of every learnable recipe against obtainable tools
  and spawned focus objects.

Realm offers: 11 Classic professions + Cooking, First Aid, Fishing, Woodcutting (732), Woodworking (757). Jewelcrafting
and Inscription are refused below TBC (`Trainer.cpp` `GetProfessionExpansion`); Bushcraft (505) is Ranger-only
(SkillLineAbility class mask 1048576, no Ranger on Bronzebeard); Fletching (806) has no trainer row.

## Per profession

| Profession | Ranks (trainer list, spawns A/H) | 1 → 300 | Notes |
|---|---|---|---|
| Alchemy | 67: 2275/2280/3465/11612 (12/8) | ok, both factions, trainer recipes alone | TBC masteries not on Classic (design) |
| Blacksmithing | 60: 2020/2021/3539/9786 (9/7) | ok | Armorsmith 5283/5301, Weaponsmith 5284/5302 available (Grumnus, Ironus, Okothos, Borgosh); Master Sword/Axe/Hammer are 350+ (TBC data) |
| Enchanting | 96: 7414/7415/7416/13921 (8/6) | ok | rods craftable; disenchant tables cover every green+ item |
| Engineering | 92: 4039/4040/4041/12657 (10/7) | ok | Arclight Spanner (TotemCategory 14) is crafted (7430), sold nowhere (stock 3.3.5). Gnomish 3641/3643, Goblin 3639 + breadcrumbs available |
| Leatherworking | 61: 2155/2154/3812/10663 (9/10) | ok | Dragonscale/Elemental/Tribal quests and trainers for both factions; Cured Rugged Hide needs an engineer's Salt Shaker (stock) |
| Tailoring | 74: 3911/3912/3913/12181 (8/8) | ok | Shadoweave trainers 108; Spellfire/Mooncloth/Shadoweave specs are TBC |
| Cooking | 77: 2551/3412/54257/18261 (12/10) | ok via vendor recipes: trainer-only stops at 237 | 225-300 from Gikkix, Kelsey Yance (neutral), Sheendra (H) / Vivianna (A) |
| First Aid | 83: 3279/3280/54254/10847 (7/6) | ok; 75-79 green only (Heavy Linen, stock WotLK) | |
| Mining | 80: 2581/2582/3568/10249 (9/6) | ok; 50-64 green (copper, stock) | tiers 0/65/75/125/155/175/205/230/255 on maps 0/1; Smelt Dark Iron via Gloom'rel gossip 1945 + Spectral Chalice quest 4083 (`boss_tomb_of_seven.cpp`), Smelt Elementium via Krixix (110) |
| Herbalism | 69: 2372/2373/3571/11994 (14/12) | ok | tiers 0..300 on maps 0/1 (Black Lotus 300, 60 spawns) |
| Skinning | 100: 8615/8619/8620/10769 (7/8) | ok | skinnable beasts at every level 1-63, every skin loot non-empty |
| Fishing | 98: 7733/7734/54083/18249 (15/10) | ok | every Classic zone has fishing loot; poles sold to both factions |
| Woodcutting | 900033 (Torvald Palin neutral + 3 Alliance) | ok (trees to 275, F02) | **Horde had no own trainer: fixed** (Willow Wonderwood) |
| Woodworking | Apprentice only from the Beginner's Book (≤ 15); Journeyman+ only from the Book of Artisans companion (200001) | recipes auto-learned to 300; gaps 22-24, 55-59, 297-299 green only | no world Woodworking trainer: owner question |

## Fixes

| # | Defect | Fix | Source |
|---|---|---|---|
| 1 | Every spawned Woodcutting trainer stands in Alliance land (Torvald Palin, Terry Palin, Foreman Tionn, Brunna Ironhew); a Horde woodcutter past level 15 had to cross Elwynn for Journeyman/Expert/Artisan | Willow Wonderwood 201650 spawned (guid 9640600, map 1, 745.212 -4278.310 17.920), npcflag 80, trainer 900033 | Bronzebeard creature cache (subname Woodcutting Trainer, faction 29); ascension-data-catalogue sighting (Durotar), 4 yd from the Logsplitter GO 6941918. Orientation **INFERRED** (faces the Logsplitter) |
| 2 | Elementium Shard 12370 has no source; it is the reagent of Metalsmith's 424401 / Tanner's 94129 / Clothier's 94128 Elementium Upgrade Kits that world trainers teach at 300. Its makers, Refine Elementium 80726/102235, are taught only by Plans 11481 / Schematic 16018, which had no source | Plans: Refine Elementium 11481 sold by Abydion 970004 (Blackmarket Artisan Supplies, Burning Steppes) at its BuyPrice 125 g | WCR item cache holds 11481 and 12370 (live); schematic not cached, not added. Vendor **INFERRED**, precedent rev_20261129_03 (owner 2026-11-16). Shards are not bound, so smiths supply the other trades. Abydion is one of the 3-of-43 pooled Blackmarket spawns, so the plans rotate like the buckle plans |

## Works through another path

- Dark Iron Bar (25 recipes): Smelt Dark Iron 14891 is in no trainer list, but Gloom'rel 9037 teaches it (gossip 1945,
  conditions mining 230 + quest 4083 rewarded; the Spectral Chalice 164869 in BRD offers/ends 4083).
- Ornate Mithril Helm/Boots/Breastplate (Armorsmith quest items): learned from Galvan/Trenton quests 2771-2773 RewardSpell
  11203-11205.
- Cured Rugged Hide: Refined Deeprock Salt comes from the engineer-made Salt Shaker 15846 (use spell 19566).
- Arclight Spanner: crafted by Engineering (no vendor, stock 3.3.5); Refine Elementium also needs it (tradeable).
- Horde Woodcutting before the fix: Torvald Palin (faction 35) and the books.

## Left alone (and why)

1. **Woodworking ranks beyond Apprentice** exist only on the Book of Artisans companion (Vanity Store or 350 Bazaar
   Tokens). No live source names a world Woodworking trainer (no cached creature has that subname). Owner question.
2. **CoA High-Risk / "Classic+" reagents with no source** (no position or drop rate to restore; inventing them would
   invent values): Fused cooking recipes (raw Chimaera/Naga/Animated/Silithid meat 1303748-1303751, "Deprecated" cured
   meats), Distilled flasks (Blightroot Extract 1303711, Spectral Rose, Storm Brine), buckles/scopes/polishes (Homicite Bar
   1303725, Plague Iron, Wintersteel, Ebon Dragonsteel), gambesons (Cured Feralhide 1303716 …), cloak linings (Profane Cloth
   1303702 …), weapon enchants (Profane Shard, Hell Dust …), Miru Berries 354282, Emerald Amanita 354288 (GO 254477
   unspawned), Pure Frostfire Water 354299, Azerothian Schmorgus Board (Lava Eel 100578; CoA export has Devilsaur Meat on
   devilsaurs, not Lava Eel). All are 265-300 extras, not on the 1-300 path; the items exist in the WCR cache.
3. **Technician's Elementium Upgrade Kit 424402** is not on the Classic Engineering list 92 (rev_20260926_41 adds kits only
   where a list teaches to 300; list 92 tops at 290); companion only. F01 rule, owner question.
4. **TBC/WotLK kit rows in Classic lists** (Fel Iron, Knothide, Netherweave at 300; Khorium/Fel Iron/Saronite at
   Engineering 1): learnable, uncraftable. Same owner question as ITEM-INTEGRITY's 77 TBC/WotLK recipes.
5. **Green-only stretches that are stock Blizzard data**: First Aid 75-79, Mining 50-64, Woodworking 22-24/55-59/297-299.
6. **Master Swordsmith/Axesmith/Hammersmith**: 3.3.5 makes them 350+ specs; no ≤ 300 recipe needs them.
7. **Inscription trainers** (6 spawns) show a list that refuses everything below WotLK (design, NPC-SERVICES).
8. **Betonk Sharpsteam 9994** (Enchanting Trainer, catalogue sighting in Ratchet) unspawned: not needed for any path;
   NPC-services follow-up if wanted.

## In-game checks for the owner

1. Horde character, Durotar, Tor'kren Farm (745, -4278): Willow Wonderwood stands by the log splitter, right-click opens the
   Woodcutting trainer (Apprentice → Artisan rows), she is on the ground and faces sensibly.
2. Burning Steppes (-7650, -3051), when Abydion is in the Blackmarket rotation (`.npc add` / `.go creature 9700004` for a
   GM check): his shop lists Plans: Refine Elementium at 125 g. A 300 Blacksmith learns it, makes 12 Elementium Shards
   from an Elementium Bar (needs an Arclight Spanner), then crafts Metalsmith's Elementium Upgrade Kit.
3. Optional spot checks of the paths: a Cooking 240 character buys Grilled Squid from Gikkix; a 230 miner learns Smelt
   Dark Iron from Gloom'rel after the Spectral Chalice.
