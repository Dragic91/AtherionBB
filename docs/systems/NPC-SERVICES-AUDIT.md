# NPC services audit (2026-11-17)

Owner: "dive deep in all systems npcs everything fully perfect". Goal: every NPC service a Bronzebeard (Atherion) player can
reach works: class/profession/weapon trainers, flight masters, innkeepers, bankers, guild masters and tabard designers,
stable masters, battlemasters, auctioneers, spirit healers, mailboxes, and their gossip menus. Vendors and placeholder text
were audited before (VENDOR-AUDIT.md, PLACEHOLDER-AUDIT.md) and are not repeated.

Core branch `bb/npc-services` (worktree `E:\Bronzebeard\wt\core-npcs`, base `bronzebeard/main` 06759727a), SQL in
`data/sql/updates/pending_db_world/`:
- `rev_20261202_01_bb_npc_class_trainers.sql`
- `rev_20261202_02_bb_npc_profession_trainers.sql`
- `rev_20261202_03_bb_npc_gossip_services.sql`
- `rev_20261202_04_bb_npc_stormwind_spirit_healer.sql`

Scenarios: `apps/coa-gameplay-test/scenarios/bb-npc-class-trainers-druid.json`, `bb-npc-profession-trainers-unflagged.json`,
`bb-npc-gossip-services.json` (`catalog.py --check` passes; not run: gate 21 owns the machine).

## Method

Live `bb_world`, SELECT only. Server DBCs (TaxiNodes, TaxiPath, FactionTemplate) read from `~/bb-runtime/run/data/dbc`.
**Reachable** = a spawn in phase 1 on map 0, 1, 90, 230, 369, 429, 582-593 or 647, not tied only to game event 17, 31, 130,
194 or 195: 66,328 spawns of 8,466 templates. The effective npcflag is the spawn's own when set, else the template's (as
`ObjectMgr::ChooseCreatureFlags`). Gossip is evaluated the way `Player::PrepareGossipMenu` does it: the option's
`OptionNpcFlag` must match the NPC, an empty default menu falls back to menu 0, submenus are followed through `ActionMenuID`.
Live reference: the Bronzebeard WDB creature cache (`hertigservices/ascension-data`, mode `warcraft-reborn`, 13,137
creatures), the ascension-data-catalogue sightings and the CoA export (secondary).

## Per service

| Service | Checked | Defects | Fixed | Left |
|---|---|---|---|---|
| Class trainers | 222 reachable class-trainer templates of the 9 classes: trainer row, Type 0, class requirement, gossip trainer option, its class conditions; per-capital and per-starting-zone coverage of all 64 race/class combos | 1 stock druid trainer turned CoA Primalist trainer; 1 live druid trainer spawned without a flag; 34 live-cached class trainers of the new combos have templates but no spawn and no flag | 2 | 34 (no position source) |
| Reborn lists | Built at startup from the stock list (`BuildTrainers`); verified per class at 10/20/40/60 by the A06 scenarios | none new | – | starting-zone lists end at 6 (stock lists 2/6/8/10/12/15/17/32/34) |
| Profession trainers | 81 Type-2 lists; every reachable trainer of the 11 Classic professions reaches Artisan (rank spells 2020/2021/3539/9786 etc.); subname vs flag for every reachable NPC | 6 spawned, live-cached profession trainers without flag/list (3 Woodcutting, LW, Engineering, Tailoring) | 6 | 30+ live-cached profession trainers with no spawn; Jewelcrafting/Inscription are refused below TBC by `Trainer.cpp` (design) |
| Weapon masters | 8 reachable, lists 47-57 | none | – | – |
| Pet trainers | 17, all `npc_pet_trainer` (untrain pet) | none (3 without a trainer row are scripted) | – | – |
| Flight masters | 70 spawns: nearest TaxiNodes node for the NPC's team within 60 yd and at least one path to a reachable node of that team | none | – | Scadeald (Grisalda 164175): node 420 has no Horde mount in TaxiNodes.dbc, Horde gets the quest node 419 |
| Taxi nodes without a master | 30 nodes on 0/1 | none real: quest, spell and "CC Prologue" nodes, Moonglade druid paths, the cost-0 starting-zone hops 343-417 | – | – |
| Innkeepers | 58 templates, one inn per capital; gossip inn option | Alexston Chrome (Tavern of Time) had no inn option | 1 | – |
| Bankers | 30 templates, 3-6 per capital | none | – | – |
| Guild masters / tabard | 6 guild masters (petition + tabard), 6 tabard designers | Garyl, Thrumn, Merill Pleasance carry the tabard flag, menu 9832 had no crest option | 3 (one menu) | – |
| Stable masters | 49 templates | 5 Scadeald stable masters lacked `npc_stable_master`, so "I'm looking for a lost companion" options did nothing | 5 | Stable Master Weevil 164264 (npcflag 0, faction 40, not in the live cache) |
| Battlemasters | 70 templates: AV 15, WSG 10, AB 10, arenas 8, Random 2, EotS 8, SotA 7, IoC 10 | EotS/SotA/IoC battlemasters stand in the capitals, their battlegrounds are disabled (E06) and join is refused | – | owner question (no source says live removed them; the live cache holds 0-2 of each but also only 3-4 of 10 WSG/AB ones) |
| Auctioneers | 28 templates, 2-8 per capital | none | – | – |
| Spirit healers | every graveyard on 0/1 with a `graveyard_zone` row: a Spirit Healer within 40 yd | graveyard 107 (Stormwind) had none (stock AzerothCore too) | 1 | BG exit points (not graveyards players release to) |
| Mailboxes | GO type 19 in each capital: SW 22, IF 4, Darnassus 5, Org 11, TB 1, UC 7 | none | – | – |
| Gossip menus | all menus reachable from 2,027 reachable gossip NPCs: missing action menus, empty/missing npc_text, options hidden by a missing npcflag, conditions on missing quests/items, class masks with no Bronzebeard class, event 17/31/130/194/195 | 13 options to missing menus, 95 options leading nowhere, 15 options hidden by npcflag, 16 never-shown options | 3 menus (Jes'rimon, Aurora Skycaller x2) | see below |

## Fixes

| Id | NPC | Before → after | Source |
|---|---|---|---|
| 4217 | Mathrengyl Bearwalker <Druid Trainer>, Darnassus | trainer 900031 (CoA Primalist, class 31) + menu 930040 → trainer 33 + stock menu 1403 (druid training, seeds option kept) | stock AzerothCore `creature_default_trainer` (4217,33) and template menu 1403; live cache subname "Druid Trainer" |
| 300198 | Uzla <Druid Trainer>, Valley of Trials | npcflag 0, no trainer → npcflag 49, starting-zone druid list 34, menu 3923 | live cache (Druid Trainer); catalogue sighting at the same post (-553.6, -4196.6). Menu 3923 (Kal's druid text) is **INFERRED**: no gossip text of hers survives |
| 41739 | Rhuna <Leatherworking Trainer>, Crossroads | npcflag 2 → 83, list 61, menu 4208 | live cache title; list = the shared LW list; menu **INFERRED** (Brawn's Horde LW menu) |
| 753524 | Voltzix Sprocketpop <Engineering Trainer>, Crossroads | npcflag 2 → 83, list 92, menu 4142 | live cache; menu **INFERRED** (Mukdrak's) |
| 255201 | Damion Tyndall <Tailoring Trainer>, Lakeshire | npcflag 0 → 81, list 74, menu 4261 | live cache; menu **INFERRED** (Eldrin's) |
| 1650 | Terry Palin <Woodcutting Trainer>, Eastvale Logging Camp | vendor only → vendor + trainer + gossip (default menu), Woodcutting list 900033 | live cache; list = Torvald Palin's; default menu **INFERRED** |
| 24006 | Foreman Tionn <Woodcutting Trainer>, Dustwallow Marsh | no flag → trainer (opens directly, as Torvald Palin), list 900033 | live cache |
| 765556 | Brunna Ironhew <Woodcutting Trainer>, Dun Morogh | quest only → quest + trainer + gossip (default menu), list 900033 | live cache (warcraft-reborn only); default menu **INFERRED** |
| menu 9832 | Garyl / Thrumn / Merill Pleasance <Tabard Vendor> | + option 13 "I want to create a guild crest." (type 11, flag 524288) | their npcflag 524288; text = default menu 0 option 9 (broadcast 3415) |
| menu 7712 | Alexston Chrome, Tavern of Time innkeeper | + option 1 "Make this inn your home." (type 8, flag 65536) | his npcflag 65536; text = broadcast 2822 |
| 164122 164132 164141 164177 164299 | Rylan, Dornes, Cedwyn, Stable Master Cenarro, Rhandor (Scadeald) | no script → `npc_stable_master` | the 40+ stock stable masters on menu 9821 |
| menus 2190, 4744, 4745 | Jes'rimon (Orgrimmar), Aurora Skycaller (EPL) | options opened a missing menu (default "Greetings") → npc_text 2823 / 5796 / 5797 | unreferenced npc_text rows that answer exactly these questions (broadcast 5183, 8342, 8343) |
| guid 9640500 | Spirit Healer 6491, Stormwind graveyard 107 | none → one at the graveyard point (-9151.98, 410.944, 92.70), facing 0 | graveyard_zone 107 serves Stormwind City; position = the graveyard point. The healer itself and the facing are **INFERRED** |

## Left, and why

1. **New race/class combos without a trainer in their starting zone.** Human Hunter (Northshire), Dwarf Shaman (Coldridge), NE
   and Draenei Mage, Draenei Paladin/Shaman (Shadowglen), Undead/BE Paladin and Hunter (Deathknell), Tauren Paladin (Camp
   Narache), Troll Druid (Valley of Trials, now Uzla). Every class still has a trainer in a capital of each faction (Alliance
   shaman: Stormwind 20407, Ironforge 23127; Horde paladin: Orgrimmar 23128, Undercity 20406; Horde druid: Thunder Bluff;
   Horde hunter: Orgrimmar, Thunder Bluff). Live had dedicated trainers: the cache holds 34 class trainers this DB has as
   templates with npcflag 0 and no spawn, e.g. Farseer Grundilda 300196, Onacona Warheart 300197, Rhyanda 300200,
   Sunhoof/Sunwarden Brightmane 300212/300216, Rockbinder Hearthforge 300213, Thaldria Runehearth 300214, Kelvaris Stonecurrent
   300215, Elanthera Starshade 300221, Zanji 300222, Jasten/Alrik 449160/449161, Thoren Brugal 1117212, Aedric Ashford /
   Heralt Thalor / Justicar Malric Dawnshroud 4911-4913, Thane Grimshot / Vera Bonecaller / Gareth Bonehunter 4931-4933,
   Eddard the Mercenary and 75123-75130, Master Thalinar Dreamraven 991497. No source gives their posts (the WDB cache has
   no spawns; the catalogue has a sighting only for Uzla and Eddard, Ratchet). **Owner question:** place them at INFERRED
   posts beside the starting-zone trainers (needs an in-game ground check per post), or keep the capital route.
2. **30+ live-cached profession/service NPCs with no spawn** (Fikbexqat Madtask 9991 … Jek Cheaptask 9995, 41674-41741,
   45899, 46331-46952, 255186-255347, 360203/360208, 512380/512386, 741724, 764534, Innkeeper Fizzle 41677, bankers
   81230/137357, Guild Master Jobin Brightshiv 100590, riding trainers 97923/256297/449163/449167, 8 Woodcutting trainers).
   Same reason: no position source.
3. **EotS / SotA / IoC battlemasters** in the capitals: owner question (above).
4. **Stock gossip dead ends kept:** TCG code redeemers (Landro Longshot, Ransin Donner, Zas'Tysh, Tharl Stonebleeder,
   Gilbarta, Muja, the Elders) need retail codes; horse breeders' feed line; Ram Racing apprentices (Brewfest) carry the vendor
   flag without a list option; Tog Rustsprocket 269, Witch Doctor Mau'ari 2704/2705, Ambassador Sunsorrow 8312 (no text in any
   source); scripted Bunthen Plainswind / Silva Fil'naveth / Felwood beacon NPCs answer through C++.
5. **Guard "class trainer" directions for classes 12+** (class mask 4294965248) never show on Bronzebeard: correct.
6. Nat Pagle's vendor option is in his submenu 57023 (not a defect, first scan was wrong).

## In-game checks for the owner

| NPC | Where | Correct |
|---|---|---|
| Mathrengyl Bearwalker | Darnassus, Cenarion Enclave (10179, 2564) | a druid sees "I seek training as a druid."; the trainer lists Reborn druid spells (Bear Form at 10); after quest 3781 the seeds option sells Tharlendris Seeds |
| Uzla | Valley of Trials (-554, -4197) | trainer icon; a troll druid trains levels 1-6 |
| Rhuna, Voltzix Sprocketpop | the Crossroads | "Train me." opens Leatherworking / Engineering up to Artisan |
| Damion Tyndall | Lakeshire (-9468, -2185) | Tailoring trainer window |
| Terry Palin, Foreman Tionn, Brunna Ironhew | Eastvale (-9405, -1344), Dustwallow (-3750, -4347), Dun Morogh (-5765, -1275) | Woodcutting ranks (Apprentice at 5 … Artisan at 35) |
| Garyl / Thrumn / Merill Pleasance | Orgrimmar / Thunder Bluff / Undercity | "I want to create a guild crest." opens the tabard designer |
| Alexston Chrome | Tavern of Time, Caverns of Time | "Make this inn your home." binds the hearthstone |
| Rylan (or another Scadeald stable master) | Scadeald | with a lost Sprite Darter etc. (quest done, item gone) the "lost companion" option gives it back |
| Jes'rimon | Orgrimmar | "Where is Un'Goro Crater?" shows the troll's directions, not "Greetings" |
| Spirit Healer | outside the Stormwind gate graveyard (-9152, 411) | stands on the ground (not in the air or under it), resurrects a ghost; adjust the post if it clips |

## Decisions taken while the owner slept (2026-11-17)
- EotS/SotA/IoC battlemasters, emissaries and envoys on maps 0/1 removed (rev_20261202_05): those battlegrounds are refused on Atherion.
- New race/class combos keep the capital trainers; the 34 cached starting-zone trainers stay unspawned (no recorded positions; placing them would be guessed).
