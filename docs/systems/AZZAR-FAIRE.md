# Azzar Faire / Dawnrise Island (Ascension event island)

Ascension's Azzar Faire: a goblin fair on Dawnrise Island (map 909 `Azzarfaire`, zone 10078) with portals from the
Stormwind and Orgrimmar Faire tents, Faire NPCs, vendors (Faire tickets / Lucky Box), quests, achievements (category
2001, 241 achievements in 8 subcategories) and the mini-games Bullet Romper, Duck Hunt, Rainbow Race, Shadow Eye,
Vertical Ascent, Wonka Wonka (map 960 `MiniGames`) and A.B.Y.S.S. (map 968 `AzzarEvent`). The client (0.4.25) already
carries every map, area, display, gameobject display, vehicle, extended cost and achievement the content uses; the
server had none of the content (inventory: `docs/evidence/P10-C01-missing-*.tsv`; 0.4.11 hides the empty
achievement category and vanity filter, CLIENT-UI-AUDIT A3c/C3, OWNER-DECISIONS CA-12).

## Source

CoA PR #13033 `feat(CoA/Dawnrise): add Dawnrise Island and Faire` (branch `feat/dawnrise-azzar-faire`, 88802a4e3f,
opened 2026-11-20, open, never started by its author): The Venture Co (Rowan, Duskmere) package, built from live
videos and scans of Ascension. Contents: mod-ale (Lua engine, azerothcore/mod-ale `84b85cc`), one net world
migration (282 creature templates, 78 gameobject templates, 60 quests, 619 creature + 124 gameobject spawns, 432
vendor rows, 422 SmartAI rows, DBC overrides for spell 255766 / vehicle 2785 / seat 8779, map difficulties 9909/9959),
eight Lua scripts (`data/lua_scripts/azzar-faire/`). Out of git in the package: vmaps/mmaps for maps 909/960 and
client patches `patch-ZZZT.MPQ` (barrel vehicle, lifts, sounds) and `patch-ZZZW.MPQ` (portraits of preset models).
CoA PR #13471 (open) zeroes the Vanity Store prices of the 581 AzzarFaire VanityCollection rows.

## Findings (2026-11-24)

- The PR base (88150d219e) is not in `bronzebeard/main` (184 upstream commits behind it): the three PR commits are
  cherry-picked onto `bb/dawnrise-azzar-faire` with their author.
- Maps: our extraction (P5.3) already has maps/vmaps/mmaps for 907, 909, 960 and 968 (`P5.3-map-coverage.tsv`
  complete), so the package's `02-maps` is not needed.
- Client references: all 152 creature displays, 55 gameobject displays, 5 vehicles (2785 included), 20 extended
  costs, maps, areas and 39 achievements exist in the client tables; spells 9997790/9997791 are server-side
  (`spell_dbc`). The ZZZT/ZZZW MPQs are therefore not needed for the content to load; what they add in game is
  checked in the in-game pass.
- Overlap with `bb_world`: 52 creature and 14 gameobject templates exist (CoA capture rows, non-functional: npcflag 0,
  no gossip/AI). Their captured displays (650xxx) are not in our client's CreatureDisplayInfo, so the package's race
  models + `creature_display_preset` outfits are what renders. The upsert keeps the package's values.
- Achievement coverage (`dr_ach.py`): 320 criteria; every quest criterion (26) has its quest; 69 kill criteria name a
  credit creature that exists nowhere and 58 criteria are referenced by no script or SQL (mini-game score milestones:
  Duck Hunt Adept/Expert/Veteran, Rainbow Race Champion tiers, Shadow Eye tiers, A.B.Y.S.S. all, Faire Lucky Box /
  hidden stories).
- Lua: A.B.Y.S.S. is v0.1 (one of six entities, its two quests 1650226/1650265 and credit 379164 not in the data).

## Plan

1. Build `bb/dawnrise-azzar-faire` with mod-ale (Lua 5.2 tarball cached and hash-checked, no download at build time),
   install the Lua scripts with the build, `ALE.ScriptPath` absolute, gameplay runner config the same.
2. Startup: migration applies, ERROR count against the baseline, Lua scripts load without errors.
3. Gameplay scenarios (≤ 8 creatures each): portal Stormwind/Orgrimmar → Dawnrise, Faire NPC gossip, a vendor
   purchase with tickets, the quest chain start, each mini-game's start NPC.
4. Release gate, deploy, in-game pass on a throwaway character for every NPC, vendor, quest and mini-game.
5. Gaps: achievement credits for the mini-game milestones, A.B.Y.S.S. remainder, items without a source; client
   0.4.x un-hides the Azzar Faire achievement category and vanity filter once its achievements are earnable.
