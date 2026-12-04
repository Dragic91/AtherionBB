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
