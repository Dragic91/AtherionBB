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
| 0 | Pipeline on local installs (retail 70961 / Forever 71037), WoWDBDefs re-pinned, assets fetched and packed | tools | in progress |
| 1 | Client data layer: `Data\Atherion` archives, FileData resolution, archive slots, DB2 tables | ~1.2k | |
| 2 | Retail M2 in the engine (MD21, skins/anims/skel/bone, BC5, HLSL on D3D9) | ~4.5k | |
| 3 | Bodies in the world + server races (RaceMgr 64-bit masks, SQL, customization protocol on new opcodes) | ~12k + server | |
| 4 | Gear on retail bodies + the sweep | ~2k | |
| 5 | Retail UI runtime gated to glue | ~16k | |
| 6 | Retail glue: selection, creator, Bronzebeard rules (classes, autologin, realm card) | ~14k | |
| 7 | Barber shop, paid services | ~1.5k | |
| 8 | Warband camp (retail WDT/ADT/WMO, lights, liquids) | ~20k | |
| 9 | Skyborne from Forever data through every phase above | | |

## Evidence
Each phase records build hash, test output and in-game shots here. Nothing is ticked without them.
