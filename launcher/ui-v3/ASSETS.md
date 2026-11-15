# ui-v3 asset provenance

This file lists every bundled third-party file with its source, author and licence. Nothing is loaded from the network at runtime (strict CSP).

**Bundled (committed) files** contain no Blizzard or Ascension material: no logos, fonts or Battle.net assets. In a public build (no client art) the app logo slot shows our own vector fallback mark and a Montserrat wordmark; private builds show the realm's own title lettering from the player's client (below).

**Images** are real World of Warcraft / Ascension art, extracted from the player's own client at build time (owner decision D-032). They are not committed and not part of a public build; see "Client-origin art" below. No stock photography is used.

The Battle.net look comes only from layout, colour values, type roles and proportions (see `DESIGN-RESEARCH.md`).

## Original work (made for this project)

| File | What | Licence |
|---|---|---|
| `src/lib/components/Logo.svelte`, `static/brand/atherion-{crest,emblem}-<n>.webp` | The owner's Atherion logo art (D-039, `brand/atherion/README.md`): crest = app mark, game badges, avatars; emblem = sign-in screen and home hero. Byte-identical copies of `brand/atherion/web/` (the only raster files the bundle guards allow). Replaced the orange "B" tile and the client "B"/realm-title lettering on 2026-11-15. | owner (may ship publicly) |
| Class icons (builds without client art) | game-icons.net by **Lorc**, **CC BY 3.0** (https://creativecommons.org/licenses/by/3.0/), path data unchanged, filled with the class colour: warrior `crossed-swords`, paladin `checked-shield`, hunter `high-shot`, rogue `plain-dagger`, priest `holy-symbol`, shaman `totem-head`, mage `wizard-staff`, warlock `evil-book`, druid `paw` (`src/lib/class-icons.ts`, `components/Avatar.svelte`) | attribution line in the footer (website) and the app menu (launcher) |
| Discord card glyph in `Icon.svelte` (`discord`) | A generic speech-bubble drawing, not Discord's logo | project-owned |

## Icons: Lucide (ISC)

| What | Source | Licence |
|---|---|---|
| 70 line icons (`src/lib/components/Icon.svelte`) | npm `lucide` **1.61.0** (released 2026-10-21), https://lucide.dev | ISC, © Lucide Contributors (and Feather, MIT, © Cole Bemis). The licence ships in `node_modules/lucide/LICENSE`. The icon path data is compiled into the bundle (tree-shaken); nothing is fetched at runtime. |

## Fonts: SIL Open Font License 1.1 (D-034)

The official World of Warcraft website's own web fonts (computed styles read from worldofwarcraft.blizzard.com, 2026-11-12):
Montserrat for headings and nav caps, Roboto for body text, Open Sans for controls. They are Google Fonts (OFL), not Blizzard
property. Static WOFF2 Latin files from the Fontsource npm packages (the same 5.3.0 pins as `website/`), unmodified; licence
texts in `static/fonts/licenses/`. Plus Jakarta Sans and Noto Sans (the v3 stand-ins) are removed.

| File | Family | Package | Copyright | Role |
|---|---|---|---|---|
| `montserrat-latin-{500,600,700}-normal.woff2` | Montserrat | @fontsource/montserrat 5.3.0 | The Montserrat Project Authors | Headings (700), nav tabs and caps labels (600) |
| `roboto-latin-{400,500,700}-normal.woff2` | Roboto | @fontsource/roboto 5.3.0 | The Roboto Project Authors | Body text |
| `open-sans-latin-{400,600,700}-normal.woff2` | Open Sans | @fontsource/open-sans 5.3.0 | The Open Sans Project Authors | Buttons, chips, inputs, menus |
| `jetbrains-mono-latin-400-normal.woff2` | JetBrains Mono | @fontsource/jetbrains-mono 5.2.8 | The JetBrains Mono Project Authors | File paths, logs, error codes |

## Client-origin art (not committed, private feed only, D-032)

Real World of Warcraft / Ascension images, extracted from the player's own client (read-only) by
`launcher/tools/extract-client-art.py` using `launcher/tools/client-art.list`, into `static/client-art/`.
That folder is gitignored, never published and never part of a public build or feed (the publisher's `--public` refuses
`origin=client`; `static/client-art/manifest.json` marks every file `origin: client`). Copyright Blizzard Entertainment /
Ascension; used only on the owner's private feed. When the folder is missing, every image hides itself and the solid
surface behind it shows (`src/lib/art.ts`, `use:artFallback`).

**Inside the app (P16.6)** the same list is extracted at runtime by the shell (`bb_client::clientart`, a Rust port of the script: mpqcli + our BLP2 decoder, PNG output) into `%LOCALAPPDATA%\Bronzebeard\Launcher\client-art\` and served as `http://bbart.localhost/`; the release bundle contains none of it (`npm run build` strips `static/client-art`; src-tauri test `bundle_contains_no_client_art`).

Regenerate the dev copy on any PC from its own client:

```bash
python3 -I launcher/tools/extract-client-art.py --client <client folder> --mpqcli <mpqcli.exe> \
    --list launcher/tools/client-art.list --out launcher/ui-v3/static/client-art
```

WIDE loading screens are 2048×1024 in the client; we crop away the gold frame and the Ascension/Descension banner
(`crop=0,256,2048,870` → 2048×614) and add a 720-px `-sm` card copy. Nothing is upscaled.

| File (`static/client-art/`) | Size | Source (archive : MPQ path) | Use |
|---|---|---|---|
| `realm-bronzebeard.webp` (+`-sm`) | 2048×2048 | `Data/patch-A.MPQ` : `Interface\GLUES\RealmList\Bronzebeard.blp` | Bronzebeard realm-card art (Magni): news/featured card art, hero still fallback |
| `ls-blackrock-depths.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenblackrockdepthsWIDE.blp` | news/featured card art; patch notes; screenshot sample |
| `ls-molten-core.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenmoltencoreWIDE.blp` | Ultra-HD card art; wizard Ultra-HD tile; hero still fallback |
| `ls-blackwing-lair.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenblackwinglairWIDE.blp` | news: Ultra-HD profile |
| `ls-zulgurub.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenzulgurubWIDE.blp` | screenshot sample |
| `ls-ahnqiraj.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenahnqiraj40manWIDE.blp` | screenshot sample |
| `ls-blackrock-spire.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenblackrockspireWIDE.blp` | armory backdrop key |
| `ls-uldaman.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreenuldamanWIDE.blp` | news card art; fallback for the Dun Kazad painting; screenshot sample |
| `ls-gnomeregan.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreengnomereganWIDE.blp` | news card art |
| `ls-deeprun-tram.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreendeepruntramWIDE.blp` | news card art; fallback for the Ironforge painting; screenshot sample |
| `ls-eastern-kingdoms.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\loadscreeneasternkingdom2WIDE.blp` | wizard Standard tile; news page key; screenshot sample |
| `ls-snowgrave.webp` (+`-sm`) | 2048×614 | `Data/patch-B.MPQ` : `Interface\GLUES\LOADINGSCREENS\LoadScreenSnowgraveWIDE.blp` | news card art; fallback for the Dun Morogh painting; screenshot sample |
| `class-warrior.webp` | 224×289 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\warrior.blp` | class crest on character cards and armory |
| `class-paladin.webp` | 195×242 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\paladin.blp` | class crest on character cards and armory |
| `class-hunter.webp` | 230×247 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\hunter.blp` | class crest on character cards and armory |
| `class-rogue.webp` | 228×193 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\rogue.blp` | class crest on character cards and armory |
| `class-priest.webp` | 241×215 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\priest.blp` | class crest on character cards and armory |
| `class-shaman.webp` | 227×232 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\shaman.blp` | class crest on character cards and armory |
| `class-mage.webp` | 231×209 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\mage.blp` | class crest on character cards and armory |
| `class-warlock.webp` | 234×208 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\warlock.blp` | class crest on character cards and armory |
| `class-druid.webp` | 200×209 | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CardFrame\ClassIcons\druid.blp` | class crest on character cards and armory |
| `icon-hammer-deepforge.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_hammer_17.blp` | item icon (unused since the premium pass) |
| `icon-rhokdelar.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_weapon_bow_13.blp` | item: Rhok'delar |
| `icon-sulfuras.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_hammer_unique_sulfuras.blp` | item: Sulfuras, Hand of Ragnaros |
| `icon-lionheart-helm.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_helmet_36.blp` | item: Lionheart Helm |
| `icon-bulwark.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_shield_09.blp` | item icon (unused since the premium pass) |
| `icon-pauldrons-might.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_shoulder_29.blp` | item: Pauldrons of Might |
| `icon-breastplate-wrath.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_chest_plate09.blp` | item: Breastplate of Wrath |
| `icon-gauntlets-might.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_gauntlets_20.blp` | item: Gauntlets of Might |
| `icon-legplates-wrath.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_pants_04.blp` | item: Legplates of Wrath |
| `icon-rune-old-clans.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_misc_rune_06.blp` | item icon (unused since the premium pass) |
| `icon-beaststalker-cap.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_helmet_05.blp` | item: Beaststalker's Cap |
| `icon-beaststalker-tunic.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_chest_chain_05.blp` | item: Beaststalker's Tunic |
| `icon-circlet-prophecy.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_crown_01.blp` | item: Circlet of Prophecy |
| `icon-benediction.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_staff_30.blp` | item: Benediction |
| `icon-embersilk-coronet.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_crown_02.blp` | item: Embersilk Coronet |
| `icon-quest.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_misc_note_01.blp` | quest results |
| `icon-quest-lore.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_misc_book_09.blp` | quest results (lore) |
| `icon-npc-magni.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_misc_head_dwarf_01.blp` | NPC: King Magni Bronzebeard |
| `icon-npc-dwarf.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\achievement_character_dwarf_male.blp` | NPC: dwarf quest giver |
| `icon-fear-ward.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\spell_holy_excorcism.blp` | spell: Fear Ward |
| `icon-judgement.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\spell_holy_righteousfury.blp` | spell: Judgement |
| `icon-zone-dun-morogh.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\achievement_zone_dunmorogh.blp` | zone: Dun Morogh |
| `icon-zone-ironforge.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\Achievement_Zone_Ironforge.blp` | zone: Ironforge |
| `icon-unknown.webp` | 64×64 | `Data/patch-I.MPQ` : `Interface\icons\inv_misc_questionmark.blp` | fallback icon |

### Premium pass additions (2026-11-12): from the private asset pack

Copied from `E:\Bronzebeard\assets-private` (CATALOG.md) by `scripts/pack-art.mjs` using `launcher/tools/client-art-pack.list`
(crop/trim in headless Chromium, re-encoded to WebP; videos copied). Same rules: gitignored, client-origin, private builds only.

| File (`static/client-art/`) | Size | Source | Use |
|---|---|---|---|
| `hero-dwarf-hunter.webm` + `-poster.webp` | 1280×580, 11.4 s, 2.7 MB | `WOW_Intro_1024.avi` 37.8–50.2 s (tools/assets/hero-loops.list) | Home slide 1 |
| `hero-dunmorogh-ironforge.webm` + `-poster.webp` | 1280×580, 12.7 s, 3.4 MB | `WOW_Intro_1024.avi` 49.6–63.3 s | Home slide 2, game-page hero, welcome |
| `hero-frostwyrm-icecrown.webm` + `-poster.webp` | 1280×580, 14.8 s, 3.1 MB | `WOW_Intro_LK_1024.avi` 144.6–160.4 s | Home slide 3 |
| `hero-lichking-throne.webm` + `-poster.webp` | 1280×580, 16.9 s, 2.1 MB | `WOW_Intro_LK_1024.avi` 12.4–30.3 s | Home slide 4 |
| `hero-horde-fire.webm` + `-poster.webp` | 1280×580, 11.5 s, 3.4 MB | `WOW_Intro_1024.avi` 124.6–139.2 s | Home slide 5 |
| `map-ironforge.webp`, `map-dunmorogh.webp`, `map-dunkazad.webp` | 1002×668 | stitched `Interface\WorldMap\<zone>\<zone>1..12.blp` | news / featured card art |
| `spec-<class>.webp` (9) | 512×360 (crop 0,0,512,360) | `Data/patch-A.MPQ` : `Interface\AddOns\AwAddons\Textures\CAOverhaul\2\BG\bg-<class>-<spec>.blp` | character card banners, armory sheet |
| `crest-<class>.webp` (9) | 64×64 | `Data/patch-I.MPQ` : `Interface\Icons\crest_<class>.blp` | class badges in list rows (account list view, armory results) |

### Shop (P20.16, 2026-11-12)

Three sources, none of them bundled or committed (spec `docs/systems/P20-shop-spec.md` §3.4, D-032 / D-036):

| Files | Source | How it reaches the app | Use |
|---|---|---|---|
| `shop-dp` | `Interface\Store\dp_icon.blp` (client) | `launcher/tools/client-art.list` → runtime extraction (client-art) | DP coin: balance widget, prices, cart, packs |
| `shop-cat-<x>` (23) | `Interface\AddOns\AwAddons\Textures\Collections\category-icon-<x>.blp` (client) | same | category rail, card watermark, detail preview |
| `shopicon-<icon>`, `shopart-<stem>` | `Interface\Icons\<icon>.blp` / the offer's collection-art path, as the API names them per offer | the shell extracts exactly the shown offers' files on demand into `%LOCALAPPDATA%\…\shop-art\` (`src-tauri/src/shop.rs` `shop_art_ensure`) | product icons and art |
| `shop-hero`, `shop-side-<x>` (8), `shop-promo-<mount>` (5), `shop-tile-<tl,tr,bl,br>`, `shop-event-<winterveil,hallowsend,pilgrim>`, `shoprender-<sku>-<card,hero>` | web-captured Ascension store art (+ news 505/518/521 event art) and the per-offer renders of `assets-private/shop-renders`, `E:\Bronzebeard\assets-private\ascension-store\…\image\shop\` (Wayback 20250410010446, spec §3.2) | **only** the signed launcher-art sub-feed (`tools/publish/stage-launcher-art.ps1` stages the `shop-*` lines of `launcher/tools/client-art-pack.list` as PNG via `scripts/webp-to-png.mjs`) | featured banner background, category tiles, featured mount renders |

Not used: the store's realm/event card art (`card/*-shop.webp`: Blizzard/Hearthstone art), the payment brand marks (no real
provider) and the `PreviewItems` collection plates (ornate frames). Dev/mock copies in `static/client-art/` come from
`node scripts/pack-art.mjs` (web art) and `bb-launch client-art --list <list>` (client icons; the mock catalog's icons were
extracted from `E:\Bronzebeard\game\client`, read-only). With no art, every shop image falls back to its category icon or
hides (the card keeps its tinted surface).

## Sound: CC0 (reused from ui-v2)

| Files | Source | Licence |
|---|---|---|
| `sfx/*.ogg` | Kenney "Interface Sounds", https://kenney.nl/assets/interface-sounds | CC0 1.0 (`sfx/KENNEY-LICENSE.txt`) |

**Removed:** all Unsplash/Pexels stock photography (the former `static/img/`), the film grain, and the Cinzel, Cinzel Decorative, Cormorant and Inter fonts.

## Reference images (not shipped, git-ignored)

`screenshots/compare-*.png` place our screens next to Battle.net screenshots and next to ui-v2, for internal review only.
- Some Battle.net shots are public, from Blizzard's 2021 news post.
- Others are the owner's own captures, with the friends panel blurred.

These files are listed in `.gitignore`. They must never be committed, published or bundled.

All `screenshots/*.png` are git-ignored as well: since D-032 every page shows client-origin art. Only `screenshots/SHOTS.txt` (the list of what was shot) is kept.
