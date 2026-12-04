# Retail races, Forever's Skyborne and retail's character screens (D-046)

Owner goal 2026-12-04. Source to port: AtherionWoW (`E:\Bronzebeard\external\AtherionWoW-src\repo`, full history; same
decompilation base as coa64, so `git diff 20f9120 HEAD:client -- <path>` shows each engine edit). Client work in
`E:\Bronzebeard\work\coa64` (branch `retail-races`), server work in `core/azerothcore-wotlk-coa` (`bb/retail-races`),
data tools in `tools/retail-pipeline` (AtherionWoW's pipeline, repointed to the local installs).

## Scope
- Every playable retail race (ChrRaces with a PlayableRaceBit) and both sexes, their forms (Worgen/Gilnean, Dracthyr
  visage), retail customization, in retail's bodies in glue and world.
- WoW Forever's Skyborne: 95 High Order (Alliance, faction 3629, bit 32), 96 Windshaper (Horde, 3628, bit 33).
- Retail character selection (with its backgrounds, warband camp last) and the retail creator; 3.3.5 GlueXML fallback.
- Gear on every retail body: item displays per race/sex, geosets, attachments; no float, clip, missing texture, wrong
  animation. Measured by an every race x sex x slot sweep, Skyborne included.
- Beat AtherionWoW's open items (its docs/KNOWN_ISSUES.md): 17 races never seen in creation, DK/DH class select
  backgrounds missing, Dracthyr jewelry None grey, Haranir level achievements, the 5:4 camp layout.

## Phases (each builds and is tested before the next)
| # | Phase | Size | State |
|---|---|---|---|
| 0 | Pipeline on local installs (retail 70961 / Forever 71037), WoWDBDefs re-pinned, assets fetched and packed | tools | races 1-6 + tables packed (D:\atherion-work\packs); rest per phase |
| 1 | Client data layer: `Data\Atherion` archives, FileData resolution, archive slots, DB2 tables | ~1.2k | done coa64 f867c15: 152/152 tables, 7.0M records, 253 ms; 3.3.5 login unchanged |
| 2 | Retail M2 in the engine (MD21, skins/anims/skel/bone, BC5, HLSL on D3D9) | ~4.5k | done coa64 728f243: human/pandaren/dracthyr bodies drawn in a glue model frame; CoATests 919/0 |
| 3 | Bodies in the world + server races (RaceMgr masks, SQL, customization protocol on new opcodes) | ~12k + server | server done (core bb/retail-races 10e8370..): VERIFY ALL PASSED build + gameplay bb-retail-races-login-part-1..3 (22 races created, logged in, start map, retail capital standing), report 20261204-175057; client bodies in progress |
| 4 | Gear on retail bodies + the sweep | ~2k | |
| 5 | Retail UI runtime gated to glue | ~16k | |
| 6 | Retail glue: selection, creator, Bronzebeard rules (classes, autologin, realm card) | ~14k | |
| 7 | Barber shop, paid services | ~1.5k | |
| 8 | Warband camp (retail WDT/ADT/WMO, lights, liquids) | ~20k | |
| 9 | Skyborne from Forever data through every phase above | | data: retail-z-skyborne.MPQ, 32 merged tables round-tripped (Python + client decoder), 1,202 files (repo 7934892); server: logs in (part 3) |

## Decisions inside D-046 (2026-12-04)
- **Realm race ids.** Ascension's ChrRaces.dbc uses 34-46 and 51-63 for NPC races, so retail's Dark Iron Dwarf 34,
  Vulpera 35, Mag'har 36, Mechagnome 37 and Dracthyr (A) 52 are realm races 47, 48, 49, 50, 59; every other retail id
  is kept. `RaceMgr::RealmRaces` (server) is the one table; the client maps the same way.
- **Race bits stay 32-bit.** Classic races race-1; retail races retail's PlayableRaceBit; Skyborne 95/96 take bits
  22/23 (races 23/24 are never a player's). No DBC mask format changes.
- **Opcodes 0x0880-0x0888** (AtherionWoW's 0x0700-0x0703, 0x0773/0x0774, 0x077F-0x0781 are CoA's): customization
  pending/answer/query/barber, character list info query/answer, warband save/query/answer.
- **Visage is spell 9351239** (351239 is Ascension's Frost Nova); Two Forms keeps 68996.
- **Classes:** the nine Warcraft Reborn classes, by retail's (Forever's for Skyborne) CharBaseInfo; classic races
  keep the realm's own pairs (A04). New races start at their side's classic start, level 1.
- **Reputations:** retail bits 11-21 and 24-31 (AtherionWoW had 11-20); Skyborne as their side's allied elves.
- **Fixed on the way:** AchievementMgr shifted race ids past bit 31 (AtherionWoW's open Haranir achievement issue).

## Gear coverage (measured 2026-12-04, our archive order: patch-*.MPQ, Ascension's Item.dbc)
112,346 worn item displays. By retail item (retail_items.py build classic:all): 40,502 -> 31,803 retail displays, 88,601
files. By identical art (classic_content_links.py): +16,686. Left on Ascension's own art: 55,158 (194 with no art):
drawn as 3.3.5 draws them on the retail body, helm/shoulder models through per-race fallbacks; measured by the
Phase 4 sweep.

## Acceptance (owner, 2026-12-04: "verify every aspect")
Each item is proven by screenshots/logs in the shipped client, for every race and sex (Skyborne included):
- creator: every race/class/sex, every customization option, zoom in and out (and per race camera), rotate, names,
  randomize, back/forward, create; selection: list, select, rotate, enter world, delete, logout and back;
- world: the body, forms (Worgen, Dracthyr), animations (idle, run, jump, swim, mount, sit, emotes, casting);
- gear: every slot on every body, weapons/shields/held items on their attachment points, shoulders, helms (hair and
  ears), cloaks, tabards, belts: no floating, clipping, missing texture or wrong animation.

## Evidence
Each phase records build hash, test output and in-game shots here. Nothing is ticked without them.

## Racials (2026-12-04)
Core `bb/retail-races`: `zzzzz_rev_20261204_04_bb_retail_racials.sql` (spell, skill line, ability, proc, link, pet aura,
bonus and script rows), `mod-bb-retail-races/src/RacialScripts.cpp` + `RacialScaling.h`, characters table
`bb_racial_camp`, AllSpellScript hook `OnSpellToolsAnswered` (Spell::CheckItems). Generator
`tools/retail-pipeline/tools/realm_racials.py` (reads retail 12.1.5.70961's spell tables and Forever's for Skyborne,
the server's DBCs and every `spell_dbc` row of the core, from `D:\atherion-work\racials\gen` and `server-dbc`);
client output `D:\atherion-work\racials\client\` (not published).

**How a race gets them.** Each new race has a racial skill line (retail's SkillLine id; Pandaren 899 is Ascension's,
so 12899). `playercreateinfo_skills` + `skillraceclassinfo_dbc` teach the line at creation; its
`skilllineability_dbc` rows (race mask = `RaceMgr::RaceMask`, acquire 2) teach the spells through
`learnSkillRewardedSpells`, also at every load. A character made before the line existed gets it at login
(`RetailRacialsPlayerScript`, `LearnDefaultSkill`). This is CoA's mechanism (`AscensionRacialAbilities` maps a race to
its racial skill line and reads the same SkillLineAbility rows); that header is only consulted for CoA's custom classes
(12-32), which the new races cannot be, so it is unchanged.

**Ids.** Retail (or Forever) spell X -> realm 9,000,000 + X (Visage's rule: 9351239); none of the 119 collide with the
server's Spell.dbc or any `spell_dbc` row (checked by the generator). Helpers with no retail spell: 14,000,001-14,000,008
(Brush It Off's Versatility, Jack of All Trades' 8 further skills in 3 spells, Sympathetic Vigor's pet aura, Dungeon
Delver's speed, the open Spatial Rift). SpellIcon 954,751-954,840 (server ends at 954,750; numbered in retail
FileDataID order, so not stable across regenerations until shipped), SkillLineAbility 760,424-760,508, SkillRaceClassInfo 527-543, SpellCategory 8225 (Goblin rockets' shared 90 s).

**Conversion rules** (never a new number):
- percentages, cooldowns, durations, ranges, radii, cast times: retail's as they are (3.3.5 index rows of equal value);
- "$SP or $AP, whichever is higher" (retail's SpellDescriptionVariables): max(spell power, melee attack power) x retail's
  coefficient;
- level-scaled flat amounts (SpellScaling): retail's amount at the caster's level / retail's expected player value at
  that level (ExpectedStat: primary stat, health) = the share of the caster's own value given (Fireblood, Combat
  Analysis, Light's Reckoning);
- ratings: retail's rating / retail's rating per percent at that level (CombatRatings) = percent (Ancestral Call);
- "primary stat" = the highest of Strength, Agility, Intellect; Versatility X% = X% damage and healing done and X/2%
  less damage taken; a mastery point (Awakened) = 1% damage and healing done (no mastery on the realm: owner decision);
- empowered spells (Azerite Surge) act at their last stage; Rocket Barrage keeps its per-level 2 and Cata/retail
  coefficients (0.429 SP, 0.5 AP).

| Race | Retail racial (id) | Realm | How |
|---|---|---|---|
| Goblin | Rocket Jump 69070 | 9069070 | script: jump forward (3.3.5 leap speeds 20/7.5 from its misc/points); shares 90 s with Barrage |
| | Rocket Barrage 69041 | 9069041 | fire damage 2/level + 0.429 SP + 0.5 AP (spell_bonus_data) |
| | Best Deals Anywhere 69044 | 9069044 | Exalted discount from every vendor (price hook) |
| | Pack Hobgoblin 69046 | 9069046 | opens the bank (own-GUID bank window); 30 min |
| | Time is Money 69042 | 9069042 | 1% haste (aura 193) |
| | Better Living Through Chemistry 69045 | 9069045 | Alchemy +5 |
| Worgen | Two Forms 68996 | 68996 | existing form spell, now on the skill line; drawn with retail's achievement_worganhead (its 5356 was Ascension's ability_monk_forcesphere_arcane) |
| | Running Wild 87840 | 9087840 | 3.3.5 mount state (aura 78, no mount model) on the Worgen body at the ground mount speed its riding allows (60% at 75, 100% at 150: 3.3.5's Brown Horse 458 / Swift Brown Steed 23229), Worgen form first; retail visual 189985 (client 389985) for the all-fours run |
| | Calm the Wolf 406087 | 9406087 | toggle; a Worgen takes its Worgen form entering combat (retail's Altered Form) and, with Calm the Wolf on, its human form when combat ends |
| | Darkflight 68992 | 9068992 | +40% speed 10 s |
| | Viciousness / Aberration / Flayer | 9068975 / 9068976 / 9068978 | 1% crit; -1% Shadow+Nature taken; Skinning +5 (Deftness has no 3.3.5 meaning) |
| Pandaren (25, 26) | Quaking Palm 107079 | 9107079 | 4 s incapacitate, broken by damage, stops attack |
| | Epicurean / Gourmand / Inner Peace / Bouncy | 9107072 / 9107073 / 9107074 / 9107076 | Well Fed doubled (amount hook); Cooking +5; rested XP accrues twice; falls deal half |
| Nightborne | Arcane Pulse 260364 | 9260364 | 8 yd arcane max(0.75 SP, 1.5 AP) + 80% slow 8 s |
| | Cantrips 255661 | 9255661 | a mailbox (3.3.5 GO 142075) for 90 s |
| | Magical Affinity / Arcane Resistance / Ancient History | 9255665 / 9255664 / 9255663 | +1% magic damage; -1% Arcane taken; Inscription +5 |
| Highmountain | Bull Rush 255654 | 9255654 | charge 1 s at 300% speed, 1.5 s knockdown (9255723) to enemies in the path |
| | Rugged Tenacity 255659 | 9255659 | each hit reduced by Stamina x 0.009 (retail's formula) |
| | Mountaineer 255658 | 9255658 | Versatility 1% |
| | Waste Not, Want Not 255656 | 9255656 | a looted Trade Goods: Meat item (3.3.5's meat and raw fish) comes twice: retail's ProcChance 100 on loot with ProcCategoryRecovery 6 s; the extra amount (1) is the realm's (retail's is server-side) |
| | Pride of Ironhorn 255655 | 9255655 | Mining +5 |
| Void Elf | Spatial Rift 256948 | 9256948 (+14000008) | rift 30 yd ahead (short of terrain), recast within 8 s teleports; 3 min after |
| | Entropic Embrace 255669 | 9255669 -> 9256374 | 1 PPM, +5% damage and healing 12 s |
| | Preternatural Calm / Ethereal Connection / Chill of Night | 9255670 / 9255667 / 9255668 | no pushback; inert: the realm's transmog (Ascension's collection, AscensionCompat) charges nothing, so there is no cost to halve; -1% Shadow |
| Lightforged | Light's Judgment 255647 | 9255647 -> 9256893 | after 3 s, 10 yd holy 4.2 x power (the 8-target damage split not applied) |
| | Light's Reckoning 255652 | 9255652 -> 9256896 | on death: holy damage 5 yd / heal 8 yd, the retail share of max health |
| | Holy Providence 255651 | 9255651 | -1% Holy taken, +1% healing |
| | Forge of Light 255650 / 259930 | 9255650 / 9259930 | Blacksmithing +5; an anvil and forge (GO 1744, 1685) for 2 min |
| | Demonbane 255653 | 9255653 | +20% kill XP from demons |
| Zandalari | Regeneratin' 291944 | 9291944 | 8.25% max health per s for 6 s, broken by direct damage |
| | Embrace of the Loa 292752 | 9292752 | a menu of the six Loa (no shrines on the realm); the boon stays (Akunda, Bwonsamdi, Gonk, Kimbul, Krag'wa, Pa'ku: 9292359-9292364 and their procs, retail's PPMs and coefficients) |
| | City of Gold 291619 | 9291619 | +2% creature gold |
| | Pterrordax Swoop 281954 | 9281954 | slow fall 2 min (ends on landing) |
| Kul Tiran | Haymaker 287712 | 9287712 | 1 s cast, 0.75 x power, 3 s stun, knockback (3.3.5 speeds 30/6) |
| | Jack of All Trades 291442 | 9291442 + 14000002-4 | +2 in 11 professions |
| | Rime / Child of the Sea | 9291417 / 9291622 | -1% Frost and Nature; breath +50%, swim +10% |
| | Brush It Off 291628 | 9291628 + 14000001 | Versatility 1%; 2% of damage taken healed over 4 s (9291843) |
| Dark Iron | Fireblood 265221 | 9265221 -> 9265226 | removes poison, disease, curse, magic and bleeds; primary stat x (3 + removed) |
| | Dungeon Delver 265223 | 9265223 | +4% speed while indoors (1 s check) |
| | Mass Production / Forged in Flames | 9265222 / 9265224 | Blacksmithing +5 (craft speed: no hook); -1% Physical |
| | Mole Machine 265225 | 9265225 | outdoors, 5 s: to Blackrock Mountain (game_tele 101) - retail's discovered destinations are owner decision |
| Vulpera | Bag of Tricks 312411 | 9312411 -> 9315084 / 9317829 | enemy: 2.52 x power fire + 80% snare; ally: 3.78 x power heal + 20% speed |
| | Make Camp / Return to Camp 312370 / 312372 | 9312370 / 9312372 | saves the place (characters `bb_racial_camp`), campfire GO 1798 5 min; teleports back |
| | Nose For Trouble / Fire Resistance | 9312215 / 9312198 | each enemy's first hit reduced by 5% max health; -1% Fire |
| Mag'har | Ancestral Call 274738 | 9274738 -> 9274739 / 9274740 | crit or haste % (the higher of the two; no mastery/versatility on the realm), 15 s |
| | Open Skies / Sympathetic Vigor / Savage Blood | 9273216 / 9273217 / 9273220 | +10% mount speed; pet +10% health (spell_pet_auras -> 14000005); -10% poison/disease/curse duration |
| Mechagnome | HOLO 312924 | 9312924 | -5000 threat 15 s (duplicates are visual only, not drawn) |
| | Combat Analysis 312923 | 9312923 -> 9313424 | +primary stat stack every 5 s in combat (10 max), decays outside |
| | Mastercraft 312896 | 9312896 | the existing focus hook (OnSpellFocusAnswered) answers SpellFocusObject 1, 3, 4 (anvil, forge, cooking fire; retail's ids are 3.3.5's); the new OnSpellToolsAnswered answers every Totem/TotemCategory tool |
| | Skeleton Pinkie 312890 | 9312890 | opens locks up to 5 x level (3.3.5's lockpicking scale, as a rogue) |
| | Emergency Failsafe 312916 | 9312916 | under 20%: heal 15% max health, 150 s lockout |
| Dracthyr (59, 70) | Visage 351239 | 9351239 | existing form spell, now on the skill line; drawn with retail's ability_racial_visage (its 5357 had no SpellIcon row) |
| | Wing Buffet / Glide / Awakened | 9357214 / 9358733 / 9365575 | cone knockback + 70% slow; slow fall until landing; mastery point rule above |
| Earthen (84, 85) | Azerite Surge 436344 | 9436344 (+9451940) | instant at stage III: 30 yd cone 2 x power fire, allies 1 x power heal, + 0.75 x power on the highest-health enemy |
| | Titan-Wrought Frame / Wide-Eyed Wonder | 9436340 / 9448924 | +10% item armor; +200% exploration XP |
| | Quiet Contemplation 461063 | 9461063 | seated 5% health/s for 20 s; mana each second: retail's 4.3 x SpellScaling Consumable per 5 s over ExpectedStat PlayerMana = the share of max mana (retail's drinks 430/431/1133 use the same scaling class -2) |
| Haranir (86, 91) | Thorn Bloom 1237885 | 10237885 -> 10238474 / 10238467 | ground 10 yd: 0.5 + 0.125/s x power nature, allies 0.65 + 0.15/s heal |
| | Lash Out / One With Nature / Subterranean Predator | 10238623 / 10238648 / 10238677 | +1% crit damage and healing; Herbalism +5; +10% XP and +1% damage vs beasts and elementals (no aberrations in 3.3.5) |
| | Rootwalking 1238686 | 10238686 | 10 s: to Teldrassil (game_tele 987) - Harandar is not on the realm (owner decision) |
| Skyborne (95, 96) | Walk on Air 1259416 | 10259416 | slow fall 10 s with a forward push |
| | Read Leyline 1259705 (95) / Skysight 1259686 (96) | 10259705 / 10259686 | +50% health and mana regen 15 s / +15% speed and mount speed 30 s (no leylines/convergences to attune to) |
| | Wind Blessed / Elemental Insight | 10259710 / 10259707 | 2% haste; +5% damage vs elementals |

Left out (each needs a client change, a retail system, or the owner): Rummage Your Bag and Alpaca Saddlebags
(Vulpera; the 3.3.5 backpack is 16 fixed slots), Soar and Expedited Takeoff (Evoker skyriding), Discerning Eye,
Ingest Minerals and Hyper Productive (Perception, Khaz Algar gems, Finesse). Running Wild's all-fours run is the
client's: coa64 `Retail/Bodies/WorldBodies.cpp` swaps a body only by the form auras (`kFormSpells` 68996, 9351239)
and draws no mount state, so until it plays retail visual 189985 (its AnimKit) on the body under aura 9087840 the
Worgen runs upright at mount speed.

**Client.** The client does not get these spells from the server: CoA's streams send GameObjectDisplayInfo, Map and
MapDifficulty at character list, and SMSG_PATCH_SPELL (0x92A) only for ids registered with `ClientSpellPatches`,
after world entry and without SpellIcon. coa64 merges `DBFilesClient\Atherion\<Table>[.N].dbc` appendices from
`Data\Atherion\*.MPQ` (appendix rows override base rows of the same id; column count must match). Built, not shipped:
`D:\atherion-work\racials\client\retail-racials.MPQ` = Spell (121 rows, 234 columns: the 119 racials and the two
form spells with their new icons), SpellIcon (90), SkillLine (17), SkillLineAbility (85), SpellCategory (1)
appendices + 90 retail icon BLPs. Shipping = add it to `Data\Atherion\` in a
client release (it also carries Visage 9351239, which no archive had). The retail creator's race tooltip reads
ChrRaceRacialAbility (retail name, description, FileDataID icon) for every non-classic race; Pandaren 25/26 have no
rows there, so it shows none: either extend coa64's `RealmRacialSkill` (CharacterCreateApi.cpp) with the new lines so
it reads these appendix rows, or give Pandaren rows.

**Undead (2 of 4 listed).** The server and the client's spell packets give a level-60 Undead warrior all four Reborn
racials (1105227 Underwater Breathing, 1107744 Will of the Forsaken, 1120577 Cannibalize, 1120579 Shadow Resistance:
`knows_spell` and `client_knows_spell` 1, probe 2026-12-04), and the creator's `PushRealmRacials` lists four. The two
missing ones are the passives (attributes 0x50): the gap is in the client's in-game listing, not in the data.
