# P20 — Shop product renders and 3D try-on models (private pipeline)

Owner feedback on the P20 web shop: "products show only tiny 48 px icons". This pipeline gives every shop offer real product
art rendered from the game client's own model files (like Blizzard's / Ascension's store renders) plus a `model.glb` for an
interactive viewer. Code: `tools/shop-renders/` (ours, in git). Output: `E:\Bronzebeard\assets-private\shop-renders\`
(client-origin, D-010/D-011/D-032/D-036: **never in git, never in a public build or public feed**).

Evidence and coverage: `docs/evidence/P20-renders-report.txt`.

## 1. Tool choice (survey)

UNVERIFIED: the rows for the tools not chosen come from prior knowledge of those projects; they were not downloaded or
re-tested for this task.

| Option | Reads 3.3.5 MPQ/M2/BLP | Headless / scriptable | Character + item compositing | Verdict |
|---|---|---|---|---|
| wow.export (legacy MPQ mode) | yes (browse + export) | no (NW.js GUI) | no DBC-driven creature skins / item geosets | not used |
| WoW Model Viewer (WMV) | yes | no (desktop GUI) | yes | not used (GUI, Windows-only build, no batch) |
| three.js M2 loaders (e.g. Wowser `@wowserhq/format`/`scene`) | partial | browser | no character compositing | not used (would still need our DBC logic) |
| **own node converter: MPQ → M2/skin/anim + BLP → glTF (GLB), rendered with three.js in headless Chromium (Playwright, GPU via ANGLE/D3D11)** | yes (`lib/mpq.mjs` port of `tools/assets/mpq_read.py`, mpqcli fallback) | yes | yes (`lib/character.mjs`) | **chosen** |

No third-party tool was downloaded into `E:\Bronzebeard\tools\` for this: npm packages only (`tools/shop-renders/package.json`,
exact versions: three 0.170.0, sharp 0.34.5, seek-bzip 2.0.0, playwright-core 1.64.1 using the already-installed
Playwright Chromium 1248). mpqcli (`E:\Bronzebeard\tools\mpqcli\v0.12.0\`) is the fallback for unsupported compressions.

## 2. What each offer renders (resolver, `resolve.mjs`)

Input: the generated catalog migration `rev_20261120_02_bb_p20_catalog.sql` (943 offers, 18 bundles; `shop_offer` is not
created in the live `bb_world` yet), `item_template` / `creature_template_model` / `gameobject_template` from `bb_world`
(WSL, read-only `sudo mysql`), the client DBCs read straight from the client MPQs in load order
(`E:\Bronzebeard\game\profiles\standard\Data`, Ascension patches included), and two read-only reference dumps for
Ascension-custom creatures that our `bb_world` lacks (`lib/refdata.mjs`, under `E:\Bronzebeard\refs-data`):
the merged client WDB creature cache (`hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn/creaturecache.tsv.gz`,
modelid1-4) and the db.exil.es export (`hertigservices__exiles-db-export/tables/tables/creature.csv.gz`, display_ids;
some model-only creatures are named by their model path there). Creature lookups go bb_world → WDB cache → exiles;
displays whose model is an invisible stalker / trigger / camera are skipped. Order of rules, first hit wins:

| # | Rule | Render |
|---|---|---|
| a | item spell (learn-trigger first) → Spell.dbc chain (trigger/learn) → aura 78 MOUNTED → creature display | `mount` |
| b | effect 28/56 SUMMON / SUMMON_PET or aura 56 TRANSFORM → creature display | `creature` |
| c | the client's own vanity-store preview creature: `VanityCollection.dbc` column 16 (creature entry) | `creature` (mount for Mounts), or `model` when the reference names a model path (arrow incarnations) |
| d | summon-object effects (50/76/86/104-107) → `gameobject_template.displayId` → GameObjectDisplayInfo (M2 only) | `gameobject` |
| e | the item itself is a weapon/shield/held item with an ItemDisplayInfo model | `weapon` (standalone, diagonal) |
| f | the item itself is armor (head…tabard, back; capes by their cape texture) | `armor` (worn by the mannequins) |
| g | appearance set: `VanityCollection.dbc` columns 18-26 list the set's items → all wearables on the mannequin | `armor` |
| h | spell creates a wearable item | `weapon` / `armor` |
| i | the item display has its own model | `item-model` |
| j | aura 36 SHAPESHIFT → `SpellShapeshiftForm.dbc` creatureDisplayID[4] (3.3.5 columns 23-26) | `creature` |
| k | the **same-named effect spell** (the vanity items carry generic dummy spells; the real spell has the offer's name, also without prefixes such as `Incarnation:`): its transform/summon/shapeshift creature, else its spell-visual models: SpellVisual (kits 1-6, missile model) → SpellVisualKitModelAttach (model + attachment id) and kit slots 3-14 (head/chest/base/hands/breath/weapons/special → attachment) → SpellVisualEffectName M2. Generic cast/impact flourishes are skipped | `creature` / `spell-visual` (body looks worn by the mannequin at their attachment point: horns, wings, back-packs, capes, auras; hand props such as potions on their own) |
| — | services, tokens, bundles, icon-only items, and any model that fails to convert/render | `composite` |

Composite styles (premium, `lib/composite.mjs`): every composite stands on a category banner painting (the client's own
wide loading-screen art from the private pack, darkened and graded, e.g. Karazhan / Nexus for spells, the Darkmoon-style
Azzar fair for bundles and toys, Lordaeron for services) with a floor glow; on it: `bundle-lines` (a group shot of the
bundle's own line renders, whole models first), `premium-store-art` (the captured store cutout - featured chest for
warchests/caches/tokens, hearthstone for retreat runes, the bag for back-packs - with the offer's icon as a medallion) or
`premium-icon` (the offer's client icon upscaled in two lanczos steps with unsharp masking, in a large gold frame with a
glow in the icon's dominant colour; the Store-tab category icon when the item has none). Services use the icon of their
service potion (race 200001, faction 910200, customize/rename 910201, guild rename 98485).

## 3. Model conversion (`lib/m2.mjs`, `lib/gltf.mjs`, `lib/model.mjs`, `lib/character.mjs`)

- M2 v264 + `00.skin` + external `.anim` for the exported sequences; BLP2 (palette / DXT1/3/5 / raw) decoded in JS.
- Coordinates (x, y, z) → glTF (x, z, −y). Bones → joint nodes (translation = pivot − parent pivot + T(t), rotation, scale;
  inverse bind = T(−pivot)); compressed quaternions decoded; global sequences honoured; a track with a single sub-array is
  one value set for every sequence; resampled at 30 fps.
- Animations exported (when present): Stand, Walk, Run, MountSpecial, Fly, EmoteTalk (AnimationData ids 0/4/5/94/135/60).
- Materials: one primitive per skin batch; WoW blend mode, render flags and draw order in `material.extras`
  (`wowBlend`, `wowFlags`, `renderOrder`), unlit flag → `KHR_materials_unlit`, two-sided flag → `doubleSided`; static
  colour/texture-weight alpha baked; invisible (alpha 0) batches dropped.
- **Particles**: M2 particle emitters (WotLK record 476 bytes; offsets verified on client models: tracks speed 0x34 …
  zSource 0xF0, lifespan/rate variation floats at 0xAC/0xC4, life keys colour 0x104 / alpha 0x114 / scale 0x124 / cells
  0x13C, drag 0x174, spin 0x180, wind 0x1A0, enabledIn 0x1C8) are exported as a node under the emitter's bone with
  `extras.wowParticle` (rest-pose parameters + life keys) and a glTF texture; `wow-model-core.js createParticles` runs a
  small deterministic CPU particle pass (camera-facing quads, sprite-sheet cells, gravity, drag, spin, additive/alpha
  blending) in both the renderer (pre-warmed still) and the interactive viewer (live). Tail particles and ribbons are not drawn.
- Creature skins: CreatureDisplayInfo TextureVariation 1-3 (replaceable 11/12/13), baked NPC texture for
  CreatureDisplayInfoExtra; CreatureGeosetData selects geoset variants.
- Mannequins: the client's own `Character\Human\Male\HumanMale.m2` and `…\Female\HumanFemale.m2` (Ascension HD models).
  Body texture composited like the client: CharSections skin + face + underwear, then ItemDisplayInfo texture components
  per region (`Item\TextureComponents\<Region>Texture\<name>_M|_F|_U.blp`) in slot order; geosets from
  ItemDisplayInfo.GeosetGroup (capes 1502+); helm (`_HuM` / `_HuF`) at attachment 11, shoulders at 6/5, weapons at 1/2,
  shields at 0; cape texture from `Item\ObjectComponents\Cape`. Helms hide hair / ears only where the client does
  (`HelmetGeosetVisData` of the helm's display, per gender, race bit set). Every armor offer is rendered on both.
- Not converted (documented gaps): ribbons, UV-scrolling texture animations, item-visual enchant effects on weapons.

## 4. Rendering (`lib/renderer.mjs`, `page/render.html`, QA `lib/qa.mjs`)

Headless Chromium (GPU WebGL through ANGLE D3D11) + three.js 0.170: ACES tone mapping, studio lights (warm key with soft
shadow, cool rim, fill, hemisphere), a contact-shadow catcher, Stand pose at t = 0, particles pre-warmed 3 s, 3/4 view
(azimuth 38°, elevation 12°; weapons side-on and rolled onto the diagonal; single armor pieces framed on the body band
they cover - head, shoulders, hands, wrists, waist, feet, legs, chest; cloaks and back looks from behind), tight framing
from skinned vertex positions (stray far-away pieces ignored), 2× supersampling. hero/card are rendered **over** the
studio backdrop (so additive glows blend exactly as in game); the cutout is a separate transparent pass.

Black-patch fix (round 2): three.js' `AdditiveBlending` also adds to the alpha channel, so additive cards with dark
texels (glow planes on e.g. Reins of the Valorous Charger) became black wedges wherever the target was transparent (the
old cutouts, the old hero = backdrop + cutout, and the website viewer's transparent canvas). `wow-model-core.js
wowAdditive` now blends colour additively and leaves destination alpha untouched (modulate blends likewise), the
viewer draws the same studio backdrop as the renders, and every render is checked: `qa.mjs backgroundMismatch` composites
the cutout over the backdrop and compares it with the hero inside the silhouette (> 1 % of pixels off by > 48 = flag),
`darkPatchScore` records the near-black share of the silhouette; both are stored per offer in `build-status.json`.

Blow-out check (round 2b): additive particles / cards that pile up in a still (missile models rendered at rest, flame
crowns) clip to flat white or saturated colour. `qa.mjs blowoutScore` counts 48 px cells of hero.webp that are >= 95 %
clipped (two channels >= 250); 4 or more = flag. A flagged render is retried with particles at 35 %, then without
particles, then with additive cards at 40 %; the chosen setting is written into the GLB (`asset.extras.particleIntensity`
/ `additiveIntensity`) and `wow-model-core.js renderHints` applies it in the viewer too. `node blowout-scan.mjs` rescans
every hero.

The camera, lights, WoW material rules and particles are the same code the interactive viewer uses
(`website/src/lib/shop-viewer/wow-model-core.js`).

## 5. Output contract (`E:\Bronzebeard\assets-private\shop-renders\`)

```
index.json            schema 1: { sizes, offers: { <sku>: { name, category, offerKind, kind: model|composite, render,
                      files: { hero, card, cutout, model? }, variants?: { female: { hero, card, cutout, model } },
                      animations?, particles?, source? (display/creature/model ids, creatureSource), style?, reason? } } }
manifest.tsv          path, bytes, sha256 of every published file (+ index.json)
<sku>/hero.webp       1200x900, rendered over the studio backdrop (charcoal, ember floor glow); composites: banner painting
<sku>/card.webp       600x600, same backdrop (framed separately, not a crop)
<sku>/cutout.webp     1200x900 transparent (model + contact shadow; additive glows are not in it) for UIs with their own background
<sku>/model.glb       model offers only: skinned, animated, particles as extras, textures embedded (PNG)
<sku>/*-female.*      armor offers: the same four files on the female mannequin
_work/                resolve.json, build-status.json (incl. QA scores), summary.json (pipeline state; not published)
```

`<sku>` is the `shop_offer.sku` (`v-<item>`, `i-<item>`, `svc-<service>`, `b-<slug>`), already `[a-z0-9-]`.

Run (Windows, node; WSL only for the read-only DB queries):

```
cd tools\shop-renders
npm ci
node resolve.mjs                  # offers -> _work/resolve.json
node build.mjs                    # incremental; --force, --only sku,sku, --render mount,armor, --limit N, --composites-only
node qa-scan.mjs [--all] [--json f] # dark-patch scan of every cutout (lib/qa.mjs)
node report.mjs --sheets <dir>    # index.json + manifest.tsv (+ contact sheets, coverage.tsv in <dir>)
node serve-viewer.mjs             # review: http://127.0.0.1:4377/page/viewer.html (localhost only)
```

Re-run after a catalog regeneration (`tools/shop/build_catalog.py`) or a client patch; only offers whose plan changed are
rebuilt.

## 6. Consumers

- **Website (private builds only):** `website/scripts/copy-client-art.ts` (shop UI agent) copies every `shop-renders/<sku>/`
  card/hero as `shop-render-<sku>-card|hero.webp` and `model.glb` as `shop-render-<sku>.glb` into the gitignored
  `public/client-art/` for `astro dev` and `PRIVATE_ART=1` builds; `src/lib/art.ts` exposes them as `ShopArt.renders`
  (sku → c/h/m). Public/staging builds delete `client-art` (postbuild check), so no render or model can reach them.
  `index.json` is the machine-readable list (kind, render type, animations, female variants) for the shop UI. Since round 2
  the cutouts are safe to use (no black patches) but carry no additive glows; hero/card are the complete look.
- **Interactive viewer:** `website/src/islands/shop/ModelViewer.svelte` (props `src` = model.glb URL, `poster` = hero,
  `label`), loaded on demand by `ShopOffer.svelte`'s "View in 3D" slot (`import.meta.glob`), so three.js
  (`three@0.170.0`, website dependency) is never in a page's initial JS. Framework-free core:
  `website/src/lib/shop-viewer/viewer.js` (`ShopModelViewer`: OrbitControls rotate/zoom, auto-turn until the first drag,
  idle Stand animation, cross-fade to any exported clip, live M2 particles, the same studio backdrop as the renders,
  reduced-motion = static pose) + `wow-model-core.js`. Female armor variants: pass `variants.female.model` as `src`.
- **Launcher:** the signed `launcher-art` sub-feed (D-036) carries only `.png`/`.webm` flat files: `stage-launcher-art.ps1`
  / `pack-art.mjs` (launcher agent) take every `<sku>` folder as `shoprender-<sku>-card|hero` (re-encoded PNG). `model.glb`
  is not delivered to the launcher (not an allowed sub-feed type; a 3D viewer there would need a D-036 amendment).

## 7. Round 3 (v3): art direction per product type, automated QA, contact sheets

Owner review of /shop bundles (2026-11-14): every bundle reused the same bare-chested mannequin in a tabard on the same
fair painting, contents floated and overlapped, the Celestial Observer's warchest showed a see-through body, the last row
was black, card heights differed. Round 3 keeps the **mount renders** (group `mounts`, re-done only if one fails QA) and
re-makes every other offer by product group (`lib/groups.mjs`):

| Group | Art direction (code) |
|---|---|
| armor | worn on the client's own human male + female models; every slot the offer leaves empty wears the **neutral base outfit** (`lib/character.mjs BASE_OUTFIT`: Blackened Defias Armor / Leggings / Boots / Gloves displays 6371 / 22147 / 17001 / 22146, charcoal cloth, full sleeves; a shirt offer keeps the chest free, a robe the legs) - no bare mannequin, no default shirt or tabard. Sets: full body 3/4 (azimuth 30, elevation 8). Single pieces never crop the head: helm / shoulders = bust, torso / hands / wrists / waist / tabard = knees-up shot, legs / feet = full body, capes from behind (`build.mjs BAND`). An item whose own textures / models are all missing (e.g. Adaptive Tabard's run-time `tabard_` template) fails the render and gets emblem art instead of a picture of the outfit alone. |
| weapons | the item alone, rolled onto the 45° diagonal, centred, studio lit (unchanged camera rules). |
| pets / spells / toys | the creature / object alone on the studio floor; worn looks (horns, wings, back-packs) on the dressed mannequin. **Ghost bodies**: cause = the model's body batch is WoW blend mode 2 (alpha blend) with a mostly transparent texture (e.g. CelestialHuman `algalontheobserver_01`, mean alpha 53/255, made for the client's sphere-env-mapped star shader); in a still it reads as an empty silhouette. `qa.mjs ghostScore` (share of the subject that is only partly opaque) > 0.35 → re-render with the `solidBlend` hint (`wow-model-core.js`: blend-2 batches drawn opaque, unlit ones lit with a self-glow), written into the GLB so the 3D viewer matches. |
| services | services, guild services, icon-only items, failed models: **emblem** (`lib/composite.mjs`): the client icon as a large bevelled gold-framed medallion with a glow in the icon's own colour, soft rays and a floor shadow, on the same studio backdrop. Service potions no longer show their generic bottle model. |
| tokens | **tokens**: the client store's token chest (captured store art) with an SVG gold coin pile that grows with the pack size (25 → 2800). |
| bundles | **showcase grid** of the bundle's real contents (catalog bundle lines): every tile is rendered from the content's own `model.glb` at the tile's size and aspect with that content's camera rules (so nothing floats or overlaps); single armor pieces with distinct slots are worn together as one set tile (`_work/bundle-parts/<sku>-set/`); variants of one family (`Farseer's Raging Tempest (Fire / Ice / ...)`) are one tile; contents without a model are emblem tiles; feature tile first (mount > set > pet > look > weapon > toy), mount-led bundles get a wide top row. Layouts: 1 / 2 columns / feature + 2 / 2x2 / feature + 2x2 / 3x2; the grid spans 84 % of the frame. The item count is a page badge (`ProductCard.svelte`), never baked into the image. |

No loading-screen paintings in any product image any more: every image is on the one studio backdrop (`renderer.mjs
backdropSVG`, the same as the kept mount renders and the 3D viewer).

**Automated QA** (`node qa-v3.mjs --json <f> --txt <f>`, must end `QA PASSED`): file sizes and dimensions, luminance
histogram (not black / flat), subject bounding box 35-85 % of the frame and centred (hero from the cutout alpha, card
from the difference to the studio backdrop; `band` framings may cut the body at the bottom only), edge clipping,
see-through bodies and enclosed alpha holes in the cutout, blown-out highlights, duplicate pictures of different products
in non-armor groups (dHash) and the bare base mannequin outside armor, female variant present for every armor render.
Evidence: `docs/evidence/P20-renders-v3-qa.txt` + `.json`.

**Contact sheets**: `node sheets.mjs --sheets <dir> --qa <qa.json>` → `v3-<group>-NN.jpg`, 48 offers per sheet (armor:
male | female halves), labelled with sku, style and QA verdict. Written to `website/screenshots/shop-v3/` (gitignored:
client-origin art).

### 7.1 v3 render rules added while iterating on the QA (all in `build.mjs` unless named)

- **Framing**: margins 0.18 (hero and card; weapons 0.2) so subjects span <= ~0.82 of the frame; characters frame from
  all their vertices (`allPoints`: the outlier filter cut the female model's feet); particles inside the model box grown
  by 35 % are framed too (`page/render.html`), the floor stays under the model. **Auto-fit** (`fitted`): after each render
  `lib/qa.mjs frameFit` (the qa-v3 rule at full size) checks edge contact, coverage <= 0.84 and centring; the view is
  widened (+0.06 margin) and panned (`camera.setViewOffset`, perspective unchanged) up to six times; from the fourth step
  big additive cards are dimmed. Mounts were re-rendered only through this framing (all 146 failed the 85 % coverage
  rule at round-2 framing); their materials, pose and lights are unchanged.
- **Ghost ladder**: ghostScore > 0.5 → `solidBlend`; spectral pets whose whole body is additive (Spectral Gryphon /
  Wyvern / ghost crab) → `solidAdditive` (body batches > 600 indices drawn solid, small glow cards stay additive). Not
  for mounts (their translucent wings / manes are the look).
- **Hide hints** (`HINTS`, `wow-model-core.js hide`): frozen UV-scrolled effect planes (Horde Electro Eel lightning
  band, Seraph's Charger feather-light sheets) are hidden; written into the GLB for the viewer.
- **Product must be visible**: worn looks whose model changes < 0.6 % of the card against the dressed mannequin alone
  (Shadow Orbs, Sanguine Embrace) and armor items that contribute no texture / model get emblem art.
- **Emblem routes** (the resolved model misrepresents the product): five Rune of Retreat hearthstones (one shared rock
  golem), six toys summoning the invisible helper creature 289612, Spiteful Apparition (one frame-filling card),
  Arcane Spheres, Wondrous Wisdomball, the weapon illusions (faint sparks on one showcase sword) and the five arrow
  incarnations (a faint streak). Emblems of offers that share one client icon are told apart by the variant word in
  their name (Divine = gold, Druidic = green, Glacial = ice ...; `lib/composite.mjs THEMES`) or a stable colour.
- **Manual model resolutions** (`OVERRIDES`): Ren'dorei Hawkstrider → CreatureDisplayInfo 125987; eleven Blood Soaked
  Vellum hunter skins, two costumes and five demon scrolls → the client creature model of the same name.
  UNVERIFIED against live screenshots: the exact Ascension skin of those vanity creatures may differ.
- **QA geometry mask**: every model render also writes `_work/qa-masks/<sku>[-female].png` (solid batches flat white);
  qa-v3 counts alpha holes as solid geometry that is transparent in the textured cutout.

### 7.2 v3.1 (coordinator review of the v3 sheets)

- **Single-slot armor framed on the slot** (`build.mjs BAND / ANGLE`): head / face / hats = head-and-shoulders bust,
  shoulders = upper body, chest / shirt / robe / tabard = torso, hands and wrists = the near forearm and hand in
  near-profile (azimuth 70), waist = mid-body, legs = hip to feet, feet = lower legs, cloaks = 3/4 back view knees-up.
  Multi-piece sets stay full body. A band that stops short of the head / feet cuts the frame there on purpose
  (`build-status.cut`; qa-v3 allows exactly those edges and measures such crops on their width, 20-92 %).
- **Neutral base outfit**: the filler slots are painted first (under the offered pieces, so bracers show over the
  outfit's glove cuffs) and desaturated / darkened to plain charcoal (`character.mjs put(..., base)`).
- **Services**: each its own client-icon art (`composite.mjs SERVICE_ART`): Rename = scroll + quill, Customization =
  the barber comb, Race Change = four race portraits, Faction Change = Alliance / Horde crests split on a gold seam.
- **Celestial pets / form** (Celestial Treasure Keeper, Celestial Dragon, Incarnation: Celestial Observer): solid lit
  starfield body plus an `outline` hint (`wow-model-core.js addOutline`: an inverted hull along the skinned normals)
  and a softer halo, so the look reads as intended.
- **Bundle names** (`lib/catalog-fixes.mjs`, mirrors core `rev_20261125_01_bb_p20_bundle_names.sql` on branch
  `bb/p20-names`): the generator's bundle regex took "...from the Webstore as part of the X Bundle" through its
  `from the` alternative, so five names kept "Webstore as part of the"; "from the / The Archmage's Reliquary Bundle"
  split one bundle (Tabard of the Arcane, Kirin Tor Familiar, Arcane Spheres, Mystic Runesaber) in two. Fixed names:
  Bundle of Ren'dorei, Gleaming / Moonlit Hoard of Unrelenting Justice Bundle, Golden Gryphon Rider's Bundle,
  Pearlescent Monarch's Treasure Trove Bundle; one Archmage's Reliquary Bundle with all four contents (44 DP), the
  duplicate offer hidden. SKUs unchanged (orders, wishlists and art key on them). `tools/shop/build_catalog.py` now
  extracts the same names and keeps those SKUs.

### 7.3 v3.2: single-slot armor measured on the item itself

- **Item-only mask pass**: `lib/character.mjs maskParts` builds the same character with the offered item white, the
  base outfit grey and everything else black; `page/render.html itemMaskUrl` renders it flat with the product's own
  cameras (`item_hero`, `item_card`). Masks: `_work/qa-masks/<sku>[-female]-item-{hero,card}.png`.
- **Crop on the item**: the item is located on a full-body view, then the shot is a view-offset crop of its mask
  bounding box (6 % padding, never tighter than 20 % of the full-body frame height so some anatomy stays), rendered at
  full resolution; the blow-out ladder runs again on the cropped shot.
- **Contrast-adaptive filler**: charcoal by default; when the item / outfit luminance delta is < 30 the warm light grey
  filler is tried and the better of the two kept (`characterParts({ filler })`).
- **Rule** (build and qa-v3 'item' framing): the item's bounding box covers >= 25 % of the card and >= 20 % of the
  hero, its own pixels >= 12 % of the card, it touches no edge, sits near the centre, and differs from the outfit around
  it by >= 30 (judged when the outfit is in view; a helm bust or knee boots fill the picture alone). A pure 25 %
  pixel area is out of reach for tall / open pieces (tabards, cloaks, leggings, shoulder pairs: 15-23 % of a square
  frame even cropped tight) without cutting the item, hence box + pixel floor. Items that still miss it get icon art:
  four pairs of glasses, Eternal Crimson Rose, Tusks of Mannoroth, Savage Blood Troll wraps, Loa-Speaker Tattoos,
  Bladesworn Tactician's Bracers and Girdle (at the 20 % anatomy floor a bracer is ~11 %, the girdle ~24 % box).
  Effect-only pieces with no solid surface (the six Gaze of ... Control eye glows) keep their bust framing.
