# Azzar Faire / Dawnrise Island (Ascension event island)

Owner request 2026-11-24: restore Ascension's Azzar Faire 1:1 on our realm, every NPC, vendor, quest, event, portal and
mini-game, verified in game. On live it ran on the CoA / Free-pick / Season 10 realms; the CoA caches also tag the
capital promoters (165607/165610/165611) and the intro quest 1650201 with `warcraft-reborn`, so Bronzebeard players met
the Faire's promoters too.

Island: Dawnrise Island, map 909 `Azzarfaire` (zones 10078 Dawnrise Island, 10081 Glorious Azzar Faire, 17 subzones).
Mini-games: map 960 `MiniGames` (Bullet Romper, Shadow Eye, Duck Hunt, Rainbow Race, Vertical Ascent with ten courses,
Wonka Wonka!) and map 968 `AzzarEvent` (A.B.Y.S.S.). Broken Dreams: a ring of nine portals on the island to maps 903,
904, 907, 930, 933, 940, 941, 959, 967. Achievements: category 2001, 241 achievements in 8 subcategories.

## Sources

| Source | What it gives | Use |
|---|---|---|
| CoA PR #13033 (`feat/dawnrise-azzar-faire`, 88802a4e3f, open, untested by its author) | The Venture Co package: mod-ale, 282 creature / 78 gameobject templates, 60 quests, 619 + 124 spawns (positions from live video), 432 vendor rows, 422 SmartAI rows, 8 Lua mini-games | base layer, cherry-picked onto `bb/dawnrise-azzar-faire` |
| CoA client caches (`hertigservices/ascension-data` release `data-cache-9955877296a6883dad8d`, MIT, captured on the live realms up to 2026-09-04; local copy `E:\Bronzebeard\refs-data\hertigservices__ascension-data-20261121`, hash-checked) | what the live server sent: creature/gameobject/quest/item/npc-text/page-text records | 1:1 truth for every cached field |
| Client tables (server DataDir = client) | VanityCollection (item sources, 581 Faire rows), Achievement/Criteria, ItemExtendedCost (ticket prices), Spell (Faire spell kits), OverrideSpellData, AreaTable, maps | sources, prices, ids |
| Web research (`refs/azzar-faire-research.md`) | rules, NPC roles, schedules, videos | behaviour the data does not hold |

coa-db (db.exil.es) is behind a bot wall and is not used. The exiles-db export and Questie hold nothing for maps 909/960/968.

## Layers on `bb/dawnrise-azzar-faire` (core)

| Layer | File | State |
|---|---|---|
| Package (PR #13033, 3 commits, authorship kept) | `rev_20261120_01_dawnrise_azzar_faire.sql`, `modules/mod-ale`, `data/lua_scripts/azzar-faire` | merged on the branch |
| Achievement credits in the mini-games (Duck Hunt, Bullet Romper, Rainbow Race, Shadow Eye, Vertical Ascent, A.B.Y.S.S.) | Lua | done; match counters on every match, daily-variant credits live |
| Items: Lucky Box (455 rewards), Wonka Egg hatch, ticket boxes, missing vendor stock (Mizzle 32, Boomie Sparks 11, Wixie 4), Mizzle vendor | `rev_20261124_01`, `azzar-faire-items.lua` | done (drop rates and 47 prices INFERRED) |
| Quests: live data for the 60 package quests (13 rewritten texts, 20 broken characters, levels, zones, dailies, rewards, objectives), new live quests 1650200 / 1650226 / 1650265, live portal 239835 | `rev_20261124_02`, mod-ale KillGOCredit | done (1650200 Alliance / 1650201 Horde split INFERRED) |
| Templates: live cached fields of 242 creature and 31 gameobject templates | `rev_20261124_03` | done |
| Scenarios | `azzar-faire-lucky-box`, `-ticket-box`, `-portal-stormwind`, `-vendor-stock` | written, not run yet |
| Reward tokens: achievements mail 'Token: <reward>', the NPC named on the token sells the reward (21 tokens; Spiritwalker to Mega INFERRED) | `rev_20261124_01` | done |
| Return portals 2300730 / 2300731 on the island (position INFERRED); Broken Dreams portal ring removed (post-shutdown patch) | `rev_20261124_02` | done |
| Hidden objects: 7 tablets, 6 vessels, troll chest, Yth'qwa fossil (positions INFERRED, anchored to package spawns) | `rev_20261124_06` | done |
| Hardcore: Shadow Eye, Bullet Romper (Wrathful Fel Reaver), Duck Hunt (+ frog kick); tuning INFERRED | Lua | done |
| Mini-game achievements without criteria: 27 Vertical Ascent course, 5 Bullet Romper, 2 Duck Hunt | Lua | done |
| Small events: troll dancers Keerih / Ladamba / Draash, emote achievement targets, Cursed Vrykul Ruins corruption, Gluttony, Cleanin' da Faire (trash and mugs unlocked as on live), Hidden Stories, Ruined Cathedral, Protect That Skin | `rev_20261124_08/09`, `azzar-faire-island.lua` | done |
| Vendor options: Wixie and the Noggenfogger Dealer (menus had no vendor option) | `rev_20261124_01` | done |
| Demented / Mourning guardians; A.B.Y.S.S. five more entities; Infested Ruins memory scene | `rev_20261124_07/10/11`, Lua | done |

Generators (Bronzebeard repo): `refs/parity/tools/azzar_gen.py`, `azzar_quests.py`, `azzar_templates.py`,
`azzar_mapscan.py` (map-909 terrain: area, ground and liquid per point).

## Open inventory (not in the package, found in the live data)

Status 2026-11-25: every entry below is built or explained (see the table above); the list
keeps what was found and where it came from.

- **Snail race: cancelled on live, nothing to build.** Betty's live gossip (npc text 1200151, CoA cache): "I had designed a
  magnificent attraction: a snail race where visitors could place bets. But, due to issues with time and budget cuts, it was
  canceled." She sells her snails instead (package vendor, 4 items). The Bet on Speed quests 1650233 / 1650271 are in the
  cache (4 sightings) but were never offered; they stay out, like the [PH] / UNUSE quests 1650235 / 1650272 / 1650277.
- **Encounters**: Awakened Demented Guardian 372117 (Brazier/Portal/Rock/Trigger helpers 99611-99615; Fury of the Past
  Darkness, Stone Crushing, Rift of the Void) and Awakened Mourning Guardian 372118 (Bell/Frost Zone/Portal/Trigger
  99616-99620; Fury of the Frozen Wind, Icy Storm, Cry of Cold); Infested Ruins (Elahara, Yth'qwa; Void Zone/Claw/Frenzy,
  holy pillars); Memory Guardians of Eyirhold (Eyir, Death, Elahara); Cursed Vrykul Ruins (Corruption of the Sleeper
  255850); spider cocoons with Drunken Revelers 372199.
- **A.B.Y.S.S.**: five more bosses (Flickering Naaru 99765, Animatronic Gizmo 99766, Sentient Tempest 99767, Bwonsamdi
  99768, Arcane Conjurer 99789) and their helpers; achievements A.B.Y.S.S.: Ultimate Champion, Master V and others are not
  in our client's Achievement.dbc.
- **Difficulties**: Duck Hunt / Shadow Eye / Bullet Romper Hardcore I-III achievements exist; the scripts have no modes.
- **Hidden objects**: 7 Ancient Tablets, 6 Secret Vessels ("Vasse" on live), Ancient Troll Chest, Yth'qwa fossil: no
  spawns, no position source.
- **Not Faire content: the 'Azzarita' spells 255574-255583.** They belong to Alva (97700 / 297700 / 397700), the
  Frozen Reach boss (db.ascension.gg npc 97700); her only spawns here are the devmap model gallery on map 929. Nothing
  of hers was on Dawnrise Island; nothing to build.
- **Broken Dreams: not live Faire content, removed.** The nine portals came with the post-shutdown "Broken Dreams"
  archive patch (2026-09-06, which unlocked unreleased content); their maps hold no spawns in any source, so the
  package's portal ring led into empty maps and is removed (rev_20261124_02). Vendors Gazlow / Tinkz / Ratchik and their
  85 vanity items belong to that patch too.
- **Live portals**: 239830-239859 (nine "Azzar Faire Portal" entries); only 239835 is placed (the tents).
- **Cosmetics: covered.** The 30 'unused' cosmetic spells are the riding variants of mounts and toys whose base spell an
  item teaches (spell 55884 + spellid_2, e.g. Great Magic Azzar Faire Ticket 558653 → 364257, variants 364258-364261),
  and every such item has a vendor or loot source. Open: Mechanical Wings of the Azzar Faire 364681, Portal: Azzar
  Faire 364768 (group portal, reagent 818045), Return to the Azzar Faire 365424 (no teaching item found).
- **Package-only content** (not on live): 35 creature and 19 gameobject templates (credits, helpers, Fire Eater
  9997600-9997602 where live had Fire Eater 372067 and Fire Juggler 372070).
- **From the research (`refs/azzar-faire-research.md`)**: the Faire opened about 2026-07-28 on the Season 10 realms and its
  portals were closed 2026-09-02; mini-games cost Azzar Faire Coins (558531) to enter and again after leaving; Duck Hunt,
  Bullet Romper and Shadow Eye have Normal and Hardcore (Duck Hunt Hardcore II/III: score above 4,000/4,500; Shadow Eye
  Hardcore I-III: 400/600/800 crystals; Bullet Romper Hardcore: 1/25/50 wins); Duck Hunt has a frog kick (Footfrog
  Player 90132; Kick spells 255888 / 256168 / 256175); the A.B.Y.S.S. bar is Arcane Push, Arcane Cannonball, Mantle of
  Rejection, Escapist's Jump and Kick (the script has the jump and the sprint); return portals 2300730 Portal to
  Stormwind and 2300731 Portal to Orgrimmar on the island. No source holds positions, ticket prices or Lucky Box rates.
- Positions: the package's spawn positions come from live video (`.gps` by its authors); indoor positions are checked
  through the gameplay runner's `spawn_ground_gap` (vmaps), terrain through `azzar_mapscan.py`.

## Verification

- Branch build with mod-ale (Lua 5.2 from the hash-checked cache, offline): OK. All 11 SQL files pass
  `codestyle-sql.py`; all 11 Lua scripts parse (luac 5.2) and load against a stub of the engine (67 handlers).
- Focused verify on the branch's own worktree build (`~/bb-runtime/wt/dawnrise`, `--settings dawnrise-verify.json`):
  source PASSED; gameplay 9/9 Azzar Faire scenarios PASSED (2026-11-24 10:21, report
  `.cache/verify-all/20261124-092054`) after five rounds that found and fixed:
  - this core counts KILL_CREATURE / CAST_SPELL(2) / BE_SPELL_TARGET(2) criteria only with an
    `achievement_criteria_data` row: 122 no-condition rows for the Faire criteria (no credit counted before);
  - the core clears quest objectives whose credit creature does not exist: invisible credit templates for the live
    credits 372000/372001/372022/372025/372027/379164;
  - the ticket currency's loot hook has no container guid: the top-up pairs the loot with the box's removal;
  - Corruption of the Sleeper cannot be self-cast: stacks as auras, Embraced by the Sleeper at 20;
  - INFERRED spawns 0.5-2.7 yd off the floor: server-measured heights (`refs/parity/AZZAR-ground-gaps.tsv`);
  - Mizzle's quest-giver flag, package credit templates' unit class.
- Release gates: the Faire went live with gate55; latest gate61b on `e37b92f67`, 1118/1118 PASSED, deployed 2026-11-25.

## Still open

- In-game passes: runs 1-5 in AZZAR-FAIRE-INGAME.md. Still open there: a human-steered Rainbow Race finish.
- Client 0.4.28 (stable seq 20, test seq 31, 2026-11-26): the Azzar Faire achievement category and Vanity Store filter
  are shown again (CA-12) and the kart-exit energy bar guard ships (f8a359c).
- Mini-game entry coins: 1 Azzar Faire Coin per game, sold by Nix Winncket at the Raffle Stand (price and vendor
  INFERRED; live charged coins, no source holds the price).
- The six package Ladders 2300182-2300187 are not spawned anywhere (live: type 1 buttons); their empty SmartAI flag is
  cleared (after gate54).
- Return to the Azzar Faire 365424 is not a player spell (INFERRED from its row): a teleport with no description,
  cast time index 1, sitting with Azzar Fair Dismount 365405 and Teleport Azzar Aura 365425, the mini-game exit
  helpers; our scripts' exits teleport back to the host themselves (sendHome), so the exit path is covered.
- Portal: Azzar Faire 364768 stays out: its reagent 818045 exists in no item table or capture (checked 2026-11-26: not
  among the 602,895 rows of Item.dbc, not in the item cache, not in item_template), so live could not have cast it; live closed the Faire portals on 2026-09-02. Mechanical Wings 364681 is the aura of 364739
  (trigger effect), taught by item 559512 (sold by 371962, in the Lucky Box 559842): covered.

## Spawn placement (2026-11-24)

Server-measured ground gap (terrain + vmaps, `spawn_ground_gap`) of all 646 map-909 spawns of the package and our
layers: `refs/parity/AZZAR-ground-gaps-all.tsv`. 568 within 1 yd, 50 within 1-3 yd (slopes, model offsets), 18 over
3 yd, all explained: Great Temple triggers (fliers), Krakkle and Deep Sea Turtles (swimmers), Dung Flies and a toad
(hover), Green Azzar Parrot Chicks 8-14 yd up in the trees (package position, kept), one Worn Tablet on a ledge.
No ground: the ten Broken Dreams portals (deleted by the quests layer) and one Fertile Soil that sits on terrain at
z 10.0 (terrain probe). Nothing to move.

## First live start (2026-11-24, gate55 + transmog DBCs)

Errors 22,667 -> 18,829 (item-set errors gone with the transmog DBCs). Faire errors fixed in
`rev_20261124_12_bb_azzar_faire_fixes.sql`: The Sin of Gluttony credit 372199 had no template (achievement could not
progress; regression `azzar-faire-sin-of-gluttony`), eight entity/helper templates with unrenderable displays, ten
package templates with unit_class 0. Left as logged: the Broken Dreams portal templates (spawns deleted) and package
GO 9997190-198 without a spell (type 22 data0 = 0, as in the package).

## Content written where no source exists (2026-11-24, INFERRED)

Searched: the CoA caches (quest cache has no offer text), the package, exiles-db export, Ascension_preservation,
Questie-X-AscensionDB, coatavern.com (quest table empty), db.ascension.gg zone pages, YouTube footage.

- **Completion texts**: 38 quests (23 + 15 dailies) and progress texts for 25 item quests, in each NPC's voice
  (`refs/parity/tools/azzar_texts.py` -> `rev_20261124_13`).
- **Mini-game entry**: one Azzar Faire Coin per player per game (the coin's live text: 'to access the mini-games';
  gossip 1200245: 'you will have to pay again'); Nix Winncket sells coins for 50 tickets (client cost 54002); every game
  pays 300-500 tickets. Bots and GMs free; `ENTRY_FEE = 0` in `azzar-faire-items.lua` switches it off
  (`rev_20261124_14`, regression `azzar-faire-entry-coin`).
- **Stand-in models**: 28 NPCs whose live displays (650xxx) are not in the client wear the package's race model with
  a full outfit preset (`creature_display_preset`, all 28 covered); real models need a client release.

