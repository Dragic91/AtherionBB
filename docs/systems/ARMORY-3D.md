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

## Launcher integration (2026-11-17, branch feat/armory-3d-ui)
- Shell `src-tauri/src/model.rs`: `ModelState` opens `ClientFiles` + `Tables` once on a background thread from the
  profile `art::source_profile` picks (`model_status { start: true }`; states noclient/idle/loading/ready/error).
  Asynchronous URI scheme `bbmodel`: `http://bbmodel.localhost/look.glb?race=&female=&skin=&face=&hair=&haircolor=&facial=&items=head:17805,chest:27266`
  (slot keys head, shoulders, shirt, chest, waist, legs, feet, wrists, hands, back, mainhand, offhand, tabard).
  503 while the client is not open, 400 for a bad look. GLBs: memory LRU (20) + `%LOCALAPPDATA%\Bronzebeard\Launcher\model-cache\`
  (FNV-1a of launcher version + client folder + canonical look; newest 200 kept). CORS only for the app origins.
- CSP (tauri.conf.json + ui-v3 svelte.config.js, test `csp_allows_art_images_and_media_from_bbart_only`):
  connect-src adds `http://bbmodel.localhost blob:`, img-src adds `blob:` (GLTFLoader unpacks embedded textures via blob URLs).
- ui-v3: `three@0.170.0` (same pin as the website), `lib/model.ts` (armory character -> look query),
  `components/CharacterViewer.svelte` (GLTFLoader, OrbitControls without pan and with zoom/polar limits, three-point light,
  reset view, screenshot to clipboard or a saved PNG; renderer disposed on destroy). Armory page: viewer left of the
  equipment list, stacked under 820 px; mock/browser builds show a neutral placeholder (`modelStatus` = unavailable).
- Verified in the installed launcher with the owner's client (launcher 0.6.0+): GLB load, framing, textures, animations.

## Enchant glows (2026-11-17, branch feat/enchant-glow)
- Query: an `items=` entry may carry a third part, the enchant: `mainhand:23543:1900` (SpellItemEnchantment id). Only
  `mainhand`/`offhand` keep it; the 2-part form still works and keys the cache the same way. `lib/model.ts`
  `lookQuery` adds `ArmoryResult.equipment[].enchantId` for weapons; the dressing room offers an "Enchant glow" pick
  for weapons (Crusader, Fiery Weapon, Icy Chill, Lifestealing, Agility). Model cache recipe bumped (`-animated-glow1`).
- Chain (bb-model `glow.rs`, `tables.rs`): SpellItemEnchantment field **31** = ItemVisual (verified on the real
  table: 38 fields, 14-29 name, 30 = name locale flags `0x00FF01FE`; Crusader 1900 -> 103, Fiery 803 -> 25);
  without an enchant (or for an enchant without a visual) the item's own ItemDisplayInfo field 23 is used.
  ItemVisuals (id + 5 ItemVisualEffects ids) -> ItemVisualEffects (id + model path, `.mdx` read as `.m2`).
  A visual row the client lacks (Mongoose 2673 -> 155 in this client) gives no glow, as in game.
- Colour: the effect model's particle emitters (v264, 476-byte records at header 0x128; colour keys at +268,
  opacity keys at +284, texture index at +22, offsets measured on the real enchant models), colour keys weighted
  by opacity, tinted by the particle texture's average colour, brightest channel normalised to 1; intensity
  0.6 + 0.6 x peak opacity. Real client: 202 of 217 item visuals are coloured this way (Crusader blue-white
  [0.81, 0.87, 1.0], Fiery red-orange [1.0, 0.34, 0.0], Agility green). The rest (black glows, spell-effect reuse
  like `Holy_Precast_Low_Hand`) use a keyword table on the model name - **INFERRED** colours (`glow::KEYWORDS`) -
  and a soft blue-white default. `kind` = flame when the model name says flame/fire/lava, else glow (INFERRED).
- GLB: the weapon node gets `extras.bbGlow = {color, intensity, kind, source, visual, enchant, effects}`.
- Viewer (`ui-v3/src/lib/enchant-glow.ts`, used by `CharacterViewer.svelte`): per glowing weapon an additive
  fresnel shell over the weapon's own geometry (pushed out along normals, bands flowing along the long axis) and
  30-55 sprite sparks (flames rise in world space). One shared time uniform; the render loop runs while a glow
  shows; under `prefers-reduced-motion` the glow is drawn frozen and no loop runs. The client's real particle
  systems, ribbons and the 5 effect attachment points are not reproduced (INFERRED look, not a port).
- Checks: `cargo test -p bb-model` (DBC field reads, emitter parsing, colour maths, chain), `cargo test --lib model::`
  in src-tauri (query parsing), real client `BB_CLIENT=... cargo test -p bb-model --test real_client resolves_enchant_glows -- --ignored`.
  Visual checks: headless Chromium (SwiftShader) render of a real animated GLB; then the installed launcher 0.6.5
  (dressing room: Krol Blade + Fiery Weapon -> orange glow with rising sparks, Crusader -> white sheen + sparks).

## Viewer controls (2026-11-17, launcher 0.6.9)
- Lighting moods (Studio, Torchlight, Moonlight, Dramatic): hemisphere + key/fill/rim colours and intensities, reflection
  strength and exposure per mood (`MOODS` in `CharacterViewer.svelte`, values INFERRED); remembered in `bb:viewer-light`.
- Turntable: OrbitControls auto-rotate, stops when the player drags; the render loop runs only while it spins.
- Full screen: the viewer element itself (Fullscreen API), Esc or the button leaves it.
- Checked in the installed launcher on a real character: four moods, turntable rotation, full screen in and out;
  toolbar wraps to two rows in narrow viewers.

## Compared with the retail armory (2026-11-17)
Retail = the worldofwarcraft.com character page. Drag to rotate, wheel/button zoom and the equipped-gear model are
sourced (2010 Armory model viewer launch: engadget.com 2010-01-13 "Armory gets updated with a model viewer"); the other
retail cells (no animation picker, backdrops, lighting, turntable, full screen, screenshots) are **UNVERIFIED** for the
current site: a 2026-11-17 web search found no current description of its viewer controls.
| Feature | Retail armory | Atherion launcher |
|---|---|---|
| 3D character, drag to turn | yes | yes |
| Zoom | limited | yes (scroll, clamped) |
| Animations | idle only | 12 clips with picker, play/pause |
| Backdrops | fixed scene | plain + 11 loading screens |
| Lighting | fixed | 4 moods |
| Turntable spin | no | yes |
| Full screen | no | yes |
| Screenshot (copy / save PNG) | no | yes |
| Weapon enchant glows | yes (in game look) | yes (colour from the client's effect models; shape INFERRED) |
| Try any item on any race/sex (dressing room) | no (Wowhead does it) | yes, with enchant picker |
| Talent builder linked from the armory | separate site | yes (atherion://talents) |
| Works offline / from the player's own client | n/a | yes (D-032) |
| Mount / pet on the model | no | no |
| Side-by-side compare of two characters | no | yes (launcher 0.7.1: two 3D views, item levels, slot-by-slot gear with differences) |

## Compare (2026-11-17, launcher 0.7.1)
- Armory sheet "Compare" pins the character; picking another result shows both: two `CharacterViewer`s, item levels
  and a slot table (union of both characters' slots, item level difference second minus first, green/red).
- Checked: mock build screenshots (`armory-compare`, `armory-compare-gear`), axe 0 violations on the compare state;
  installed launcher: pin + hint on Zthreetest. Two real models side by side not seen yet: the realm has only one
  armory-visible character (Testiko and Kira are on GM accounts, hidden by the armory).
