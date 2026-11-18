# Mount, riding and companion audit (2026-11-18)

Owner: "no placeholders, no broken or purposeless stuff, everything fully perfect". Goal: every riding trainer, mount
vendor, class mount, stable/hunter-pet service and vendor companion pet an Atherion player can reach works on an
expansion-0, level-60, no-flying realm. Vendors, NPC services, vanity and new-character starts were audited before
(VENDOR-AUDIT.md, NPC-SERVICES-AUDIT.md, VANITY-INCARNATION-AUDIT.md, NEW-CHARACTER-AUDIT.md) and are not repeated.

Core branch `bb/mount-integrity` (worktree `E:\Bronzebeard\wt\core-mounts`, base `bronzebeard/main` 89fff69a0),
commit 867b757cd, SQL in `data/sql/updates/pending_db_world/`:
- `rev_20261211_01_bb_mounts_scadeald_yak_goat_creatures.sql`
- `rev_20261211_02_bb_mounts_druid_flight_form.sql`
- `rev_20261211_03_bb_mounts_troll_warlock_dreadsteed.sql`

Scenarios: `apps/coa-gameplay-test/scenarios/bb-mounts-scadeald-yak-goat-displays.json`,
`bb-mounts-druid-trainer-no-flight-form.json`, `bb-mounts-troll-warlock-dreadsteed.json`.
`verify_all.py --stages source --base bronzebeard/main`: **VERIFY ALL: PASSED** (9 suites, includes `catalog.py --check`,
4824 scenarios valid). Gameplay stage not run (the verify slot is held by another gate). SQL lint passes.

## Method

Live `bb_world`, SELECT only (the pending rev_202612* files read alongside; none touch these rows). Server DBCs from
`~/bb-runtime/run/data/dbc` (Spell, CreatureFamily, CreatureDisplayInfo, CreatureModelData, ItemDisplayInfo) read with
the `apps/coa-dbc` table reader. **Reachable** = a phase-1 spawn on map 0/1 (or a Classic instance). Live reference:
the Bronzebeard (warcraft-reborn) item, creature and quest caches in `hertigservices/ascension-data`. Code paths read:
`Trainer.cpp` (`GetSpellState`, `SendSpells`), `AscensionWarcraftReborn*.cpp` (`BuildTrainers`, `TrainerSpells`),
`AscensionTrainerProficiency.h`, `AscensionMountSpeed.cpp` (`CanFly`), `SpellAuraEffects.cpp` (`HandleAuraMounted`,
`MountDisplayFallback`), `CreatureData.h` (`IsTameable`).

## Checks

| Area | Checked | Defects | Fixed | Left |
|---|---|---|---|---|
| Riding trainers | 31 templates; reachable trainers 37-44 for all 8 Classic homelands (Randal Hunter, Ultham Ironhorn, Binjy Featherwhistle, Jartsam, Kildar, Velma Warnam, Kar Stormsinger, Xar'Ti) plus Garion Hunter, Hank Dullahan, Gorn Axefist (3 spawns), Sylindra Starweave. Riding menus have no race conditions, so Blood Elves (Velma, beside Deathknell) and Draenei (Jartsam, beside Shadowglen) train too | none | – | Journeyman level (owner question 1) |
| Riding ranks | Novice 33379 (5, free), Apprentice 33388 (20, 3.4 g, riding 50), Journeyman 33391 (40, 50 g, riding 75): all reachable at 60. Expert/Artisan/Cold Weather rows only on trainers 35/36, whose 9 NPCs stand on maps 530/571 | none on riding trainers | – | – |
| Flying through other trainers | every trainer row at level <= 60 whose spell (or learned spell) flies or teaches Expert/Artisan/Cold Weather/Extraordinary | **druid trainer 33 sold Flight Form 33950 at 60**: teaches Flight Form 33943 (level 70) and Expert Riding 34090. CoA custom-class trainers 900017-900029 have flying-flavoured spells but no Atherion class | 1 | Swift Flight Form 40120 (level 71, hidden below riding 300) |
| Riding tomes | items teaching 33388-91774 | tomes at 10/30 (Apprentice/Journeyman) and 70 (Expert/Artisan/Extraordinary) sit on vendor 900008, which has no creature template, so nothing sells them | – | observation 5 |
| Mount vendors | 47 reachable vendors with mount/pet stock; 400 rows; each item's spell in Spell.dbc, RequiredLevel/skill/rep, flying auras, against the live item cache | item fields match the live cache (CoA vanity rules: level 1, no skill; riding gates use at `HandleMount`); no flying mount on a reachable vendor; **36 Scadeald yak/goat mounts mounted on display 0** (creatures 267711-267746 missing) | 36 | – |
| Racial restrictions | gossip option conditions of the 8 racial vendors: race or Exalted. Lelanai 1032 (NE + Draenei), Zachariah Post 528 (Undead + BE), the others their own race. The 12 Ascension combos are class changes only, so no combo loses a vendor | none | – | – |
| Class mounts: warlock | Felsteed 1710 (trainer 31, level 20), Dreadsteed 23161 (trainer 31, 40, needs Felsteed + Journeyman); Dreadsteed chain 7562-7631, givers Mor'zul Bloodbringer / Gorzeeki Wildeyes (Burning Steppes), Lord Banehollow / Niby / Impsy (Felwood), Daio (Blasted Lands), all spawned | **the 12 Dreadsteed quests allow races 595: Troll warlocks (an Ascension combo) were shut out** | 12 quests | observation 2 (ritual) |
| Class mounts: paladin | Warhorse 13820 -> Reborn 1113819, Thalassian 34768 -> 1134769, Charger 23214/34767 at 40, Undead 364435/364436 (A04, `bb-A04-paladin-class-mounts`); Charger chain 7637-7647 (Human/Dwarf/Draenei), givers Lord Grayson Shadowbreaker / Grimand Elmore spawned | none new | – | owner question 3 |
| Mount creatures and displays | every creature a reachable mount or companion aura/summon names: exists, has a model, the model is in CreatureDisplayInfo.dbc | the 36 yaks/goats above; everything else (131 creatures) valid | (above) | – |
| Companion pets | 34 vendor companions (Donni Anthania, Xan'tish, Shylenai, Lil Timmy, Halpa, Narkk, Magus Tirth, Flik, holiday vendors, Millhouse, Tiraxis): item -> 55884 -> summon spell -> creature -> display | none | – | – |
| Tameable beasts | reachable templates with `CREATURE_TYPE_FLAG_TAMEABLE`: 690+ beasts in 27 families, all present in CreatureFamily.dbc (exotics 39/41-46 flagged exotic); 9 tameable-flagged templates with family 0 (plaguehounds, Servant of Ilgalar, Bloodhounds, Zipi) | none: family 0 is exactly what the live creature cache holds; `IsTameable` refuses them | – | observation 4 (CoA non-beast families) |
| Stable masters / pet trainers | covered by NPC-SERVICES-AUDIT (49 stable masters, 17 pet trainers) | – | – | – |
| Pet food | reachable vendors per food type: meat 58, fish 26, cheese 37, bread 111, fungus 23, fruit 79 (raw meat/fish are drops, as in stock) | none | – | – |

## Fixes

| File | Rows | Before -> after | Source |
|---|---|---|---|
| rev_20261211_01 | creature_template / creature_template_model 267711-267746, creature_model_info for 27 displays without a row | no template -> one per mount, display from its item icon: riding yaks 141932-141942 (ridingyakscadeald.m2), armored yaks 141921-141931 (pvpridingyakscadeald.m2), goats 141979-141985 (ridinggoatscadeald.m2), battle goats 141972-141978 (pvpridinggoatscadeald.m2) | ItemDisplayInfo.dbc icon of each item (e.g. 560221 Charcoal -> `inv_ridingyakscadeald_god`) matched to the one CreatureDisplayInfo row with that model and texture; rows copy rev_20261026_21 (stallions); radii copy the existing rows of the same displays. Items in the live item cache |
| rev_20261211_02 | trainer_spell (33, 33950) | Flight Form lesson at 60 -> removed | Spell.dbc (33943 SpellLevel 70, 33950 learns 34090); `AscensionMountSpeed::CanFly` (Outland/Northrend only). **INFERRED**: Bronzebeard, a no-flying Classic+ realm, did not sell it |
| rev_20261211_03 | quest_template 7562-7564, 7623-7631 | AllowableRaces 595 -> 723 (+ Troll) | A04 (Ascension CharBaseInfo: Troll Warlock); 595 is the full stock warlock race set. **INFERRED** intent "all warlock races" |

## Owner questions

1. **Journeyman Riding at 30 or 40?** The trainers teach 33391 at 40 (stock). The Bronzebeard quest cache has 580170
   "Path to Atherion: Epic Riding" (MinLevel 30, "learn Journeyman Riding from a Riding Trainer"), and the live item
   cache has Riding Tome: Journeyman Riding 3001005 at RequiredLevel 30. So a level-30 player gets a quest it cannot
   finish until 40. Lowering the trainer row to 30 is a progression/economy choice; not changed.
2. **Dreadsteed of Xoroth ritual** (Dire Maul, Warlock Mount Ritual Circle 179668, Bell/Wheel/Candle GOs without a
   script): stock AzerothCore content; completion was not verified in game. The trainer already teaches Dreadsteed at
   40, so the chain only adds its reward item 1175634. Keep, test in game, or disable?
3. **Horde paladin Charger quest**: the Classic Charger chain 7637-7647 is Alliance (Human/Dwarf/Draenei). Undead and
   Blood Elf paladins get their trainer chargers; Tauren paladins have no class mount at all (A04, no data).
4. **CoA non-beast tameable families**: about 400 reachable demons, undead, humanoids, elementals and dragonkin carry the
   tameable flag with CoA families 105-603 (CreatureFamily.dbc talent type -1). This is CoA design; did Bronzebeard
   hunters tame non-beasts?

## Observations (not changed)

5. Vendor 900008 lists the riding tomes (Apprentice/Journeyman, Expert/Artisan/Extraordinary at 70) but has no creature
   template, so nothing sells them; VENDOR-AUDIT's "tomes on Tiraxis" no longer applies.
6. Expert/Artisan/Cold Weather rows remain on trainers 35/36 (maps 530/571 only, unreachable at expansion 0).
7. Dread Commander Thalanor (Acherus) sells the DK Winged Steed; Death Knights are not creatable (D-015).
8. The live DB still shows Mathrengyl Bearwalker on trainer 900031: rev_20261202_01 (pending) fixes it.

## In-game checks for the owner

| What | Where | Correct |
|---|---|---|
| Buy and ride a Scadeald yak and goat | Hargin Furrhide (-6503, 192) and Gormo Bouldertoe (-6169, -822), Dun Morogh/Scadeald | the yak/goat model shows under the rider (not an invisible mount); coat matches the icon |
| Druid trainer at 60 with Journeyman Riding | any druid trainer | no Flight Form row |
| Troll warlock at 60 | Kurgul, Orgrimmar Cleft of Shadow | offers "Mor'zul Bloodbringer" |

## Overnight decisions (2026-11-18, owner asleep, cautious choice)

1. Journeyman Riding moved to level 30 (`rev_20261211_04`, scenario `bb-mounts-journeyman-riding-level-30`): the live
   tome 3001005 and quest 580170 both say 30, and Atherion epic mounts need only the skill.
2. Dreadsteed ritual: completable as data stands, no change. Xorothian Glyphs 18670 (sold by Gorzeeki Wildeyes 14437)
   casts 23152 at spell focus 179675 (spawn 99896, Dire Maul); its event 8428 respawns the portal 179681 and summons
   Xorothian Dreadsteed 14502, whose death casts 23159 (Dreadsteed Spirit 14504, ender of 7631). The bell, wheel and
   candle are scenery here, as in stock AzerothCore (no imp waves). In-game run still to do.
3. Horde paladin class mount: no source for a Horde Charger chain; left as is.
4. Tameable non-beasts: CoA families exist for them; kept (CoA design).
