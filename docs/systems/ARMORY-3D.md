# Armory 3D character viewer (owner 2026-11-17: "improve our armory ... with 3d models better than retail")

## Constraint
Client files (M2, BLP, DBC) are never committed, uploaded or published (CLAUDE.md §1, D-032). So:
- **Launcher**: renders from the player's own client at runtime (like the `bbart` art cache), nothing leaves the PC.
- **Website, private build** (`dist-private`, never published): same viewer, models from the owner's client via a
  gitignored folder.
- **Website, public build**: no client-derived models or renders. Our own 2D paperdoll plus an
  "Open in the Atherion Launcher (3D)" deep link (`atherion://armory/<realm>/<name>`).

## Architecture (research 2026-11-17)
- Rust: a `bbmodel` URI scheme next to `bbart` (launcher/src-tauri/src/art.rs). It reads files on demand from the
  player's MPQ chain with `wow-mpq` (warcraft-rs, MIT/Apache-2.0), read-only, the client load order of
  `bb_client::clientart`.
- Rust "dressing recipe": race, gender, appearance and slot→displayId in; out: the body M2, visible geosets
  (ItemDisplayInfo geoset groups, HelmetGeosetVisData, CharHairGeosets, CharacterFacialHairStyles), one composited
  body texture (CharSections + ItemDisplayInfo texture regions), attachments (helm with race suffix, shoulders,
  weapons, cape) and enchant visuals. Cached under `%LOCALAPPDATA%\Bronzebeard\Launcher\model-cache`.
- Front end: our own three.js renderer package (skinning, animations, blend modes, texture animation), built on
  MIT parsing code (`@wowserhq/format`, wow.export's `M2LegacyLoader` as reference). No GPL (wowmodelviewer),
  no unlicensed (WebWowViewerCpp), no Wowhead/zamimg data.
- "Better than retail": animation picker and sheathe toggle, lighting presets with loading-screen backdrops,
  dressing room (try any item from the World Database), side-by-side compare, local screenshot, HD-pack toggle.
- bb-api: the character endpoint returns `displayId`, `enchantId` per item and the appearance fields
  (branch feat/armory-model-data).

## Spike: pure-Rust MPQ reading (2026-11-17, PASSED)
`wow-mpq 0.7.0` PatchChain over the Standard profile's 71 archives (base, lettered patches, enUS locale):
open 28.2 s (once, in the background), then reads:
| File | Bytes | Time | Format |
|---|---|---|---|
| Character\Human\Male\HumanMale.m2 | 1,593,104 | 16 ms | MD20 v264 |
| Character\Dwarf\Male\DwarfMale.m2 | 1,613,264 | 16 ms | MD20 v264 |
| Character\Human\Male\HumanMale00.skin | 74,272 | 2 ms | SKIN |
| DBFilesClient\ItemDisplayInfo.dbc | 6,732,827 | 35 ms | WDBC |
| DBFilesClient\CharSections.dbc | 845,271 | 6 ms | WDBC |
| Interface\BUTTONS\UI-MicroButton-Ascension-Up.blp (Ascension patch-A) | 12,096 | <1 ms | BLP2 |
| Item\ObjectComponents\Head\Helm_Plate_D_02_HuM.m2 | 13,152 | <1 ms | MD20 v264 |
The research's main risk (Ascension archives unreadable by a pure-Rust MPQ reader; mpqcli too slow) is gone.

## Phases
1. bb-api model data (in progress) and `atherion://` deep links.
2. `bbmodel` scheme + DBC readers + texture compositor (Rust, unit-tested against known displayIds).
3. three.js M2 renderer: naked body with appearance, then armor geosets and textures, then attachments.
4. Launcher Armory page 3D view; dressing room; private website build.
5. Enchant glows (particles/ribbons), compare, screenshots.

Risks: dressing edge cases (robes, helm hair/ears, tauren/troll feet), HD-pack models not v264, Ascension custom
ItemDisplayInfo/CharSections rows (read from the client chain, never a server copy), WebView2 texture streaming.
