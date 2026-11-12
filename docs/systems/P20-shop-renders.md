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
(WSL, read-only `sudo mysql`), and the client DBCs read straight from the client MPQs in load order
(`E:\Bronzebeard\game\profiles\standard\Data`, Ascension patches included). Order of rules, first hit wins:

| # | Rule | Render |
|---|---|---|
| a | item spell (learn-trigger first) → Spell.dbc chain (trigger/learn) → aura 78 MOUNTED → creature → `creature_template_model` → CreatureDisplayInfo | `mount` |
| b | effect 28/56 SUMMON / SUMMON_PET or aura 56 TRANSFORM → creature display | `creature` |
| c | the client's own vanity-store preview creature: `VanityCollection.dbc` column 16 (creature entry) | `creature` (mount for Mounts) |
| d | summon-object effects (50/76/86/104-107) → `gameobject_template.displayId` → GameObjectDisplayInfo (M2 only, WMO skipped) | `gameobject` |
| e | the item itself is a weapon/shield/held item with an ItemDisplayInfo model | `weapon` (standalone, diagonal) |
| f | the item itself is armor (head…tabard, back) | `armor` (worn by the mannequin) |
| g | appearance set: `VanityCollection.dbc` columns 18-26 list the set's items → all wearables on the mannequin | `armor` |
| h | spell creates a wearable item | `weapon` / `armor` |
| i | the item display has its own model | `item-model` |
| — | services, tokens, bundles, icon-only items, and any model that fails to convert/render | `composite` |

Composite styles: `bundle-lines` (a group shot of the bundle's own line renders), `store-art+icon` (captured store cutout
art: featured chest for warchests/caches/tokens, hearthstone for hearthstones, plus the offer's client icon),
`icon-medallion` (the offer's client icon, upscaled, in a gold frame with a glow in the icon's dominant colour). Services
use the icon of their service potion (race 200001, faction 910200, customize/rename 910201, guild rename 98485).

## 3. Model conversion (`lib/m2.mjs`, `lib/gltf.mjs`, `lib/model.mjs`, `lib/character.mjs`)

- M2 v264 + `00.skin` + external `.anim` for the exported sequences; BLP2 (palette / DXT1/3/5 / raw) decoded in JS.
- Coordinates (x, y, z) → glTF (x, z, −y). Bones → joint nodes (translation = pivot − parent pivot + T(t), rotation, scale;
  inverse bind = T(−pivot)); compressed quaternions decoded; global sequences honoured; resampled at 30 fps.
- Animations exported (when present): Stand, Walk, Run, MountSpecial, Fly, EmoteTalk (AnimationData ids 0/4/5/94/135/60).
- Materials: one primitive per skin batch; WoW blend mode, render flags and draw order in `material.extras`
  (`wowBlend`, `wowFlags`, `renderOrder`), unlit flag → `KHR_materials_unlit`, two-sided flag → `doubleSided`; static
  colour/texture-weight alpha baked; invisible (alpha 0) batches dropped.
- Creature skins: CreatureDisplayInfo TextureVariation 1-3 (replaceable 11/12/13), baked NPC texture for
  CreatureDisplayInfoExtra; CreatureGeosetData selects geoset variants.
- Mannequin: the client's own `Character\Human\Male\HumanMale.m2` (Ascension HD model). Body texture composited like the
  client: CharSections skin + face + underwear, then ItemDisplayInfo texture components per region
  (`Item\TextureComponents\<Region>Texture\<name>_M|_U.blp`) in slot order; geosets from ItemDisplayInfo.GeosetGroup;
  helm (`_HuM`) at attachment 11, shoulders at 6/5, weapons at 1/2, shields at 0; cape texture from
  `Item\ObjectComponents\Cape`. A helm hides the hair geoset.
- Not converted (by design, documented gaps): particle emitters and ribbons (glows/sparks), texture animations (UV
  scrolling), item visual enchant effects, spell-visual kits.

## 4. Rendering (`lib/renderer.mjs`, `page/render.html`)

Headless Chromium (GPU WebGL through ANGLE D3D11) + three.js 0.170: ACES tone mapping, studio lights (warm key with soft
shadow, cool rim, fill, hemisphere), a contact-shadow catcher, Stand pose at t = 0, 3/4 view (azimuth 38°, elevation 12°;
weapons side-on and rolled onto the diagonal; single helms/shoulders framed on the upper body), tight framing from skinned
vertex positions, 2× supersampling. The camera, lights and WoW material rules are the same code the interactive viewer
uses (`website/src/lib/shop-viewer/wow-model-core.js`).

## 5. Output contract (`E:\Bronzebeard\assets-private\shop-renders\`)

```
index.json            schema 1: { sizes, offers: { <sku>: { name, category, offerKind, kind: model|composite, render,
                      files: { hero, card, cutout, model? }, animations?, source? (display/creature/model ids), style?, reason? } } }
manifest.tsv          path, bytes, sha256 of every published file (+ index.json)
<sku>/hero.webp       1200x900, studio backdrop (charcoal, ember floor glow)
<sku>/card.webp       600x600, same backdrop (framed separately, not a crop)
<sku>/cutout.webp     1200x900 transparent (model + contact shadow) for UIs that bring their own background
<sku>/model.glb       model offers only: skinned, animated, textures embedded (PNG)
_work/                resolve.json, build-status.json, summary.json (pipeline state; not published)
```

`<sku>` is the `shop_offer.sku` (`v-<item>`, `i-<item>`, `svc-<service>`, `b-<slug>`), already `[a-z0-9-]`.

Run (Windows, node; WSL only for the read-only DB queries):

```
cd tools\shop-renders
npm ci
node resolve.mjs                  # offers -> _work/resolve.json
node build.mjs                    # incremental; --force, --only sku,sku, --render mount,armor, --limit N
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
  `index.json` is the machine-readable list (kind, render type, animations) for the shop UI.
- **Interactive viewer:** `website/src/islands/shop/ModelViewer.svelte` (props `src` = model.glb URL, `poster` = hero,
  `label`), loaded on demand by `ShopOffer.svelte`'s "View in 3D" slot (`import.meta.glob`), so three.js
  (`three@0.170.0`, website dependency) is never in a page's initial JS. Framework-free core:
  `website/src/lib/shop-viewer/viewer.js` (`ShopModelViewer`: OrbitControls rotate/zoom, auto-turn until the first drag,
  idle Stand animation, cross-fade to any exported clip, reduced-motion = static pose) + `wow-model-core.js`.
- **Launcher:** the signed `launcher-art` sub-feed (D-036) carries only `.png`/`.webm` flat files: `stage-launcher-art.ps1`
  / `pack-art.mjs` (launcher agent) take every `<sku>` folder as `shoprender-<sku>-card|hero` (re-encoded PNG). `model.glb`
  is not delivered to the launcher (not an allowed sub-feed type; a 3D viewer there would need a D-036 amendment).
