# Atherion brand kit

Owner decision 2026-11-15: the server is **Atherion** (product name **"Atherion WoW"**, as on the emblem). Both logos are
the owner's own art, supplied as `src/crest.png` and `src/emblem.png`; they may be committed and shipped in public builds.
Nothing here is AI-regenerated: every output is the owner's pixels, matted (emblem only), trimmed, padded or resized.

Rebuild everything (WSL/Linux with Python 3, Pillow, numpy, scipy):

```bash
python3 brand/atherion/tools/build_kit.py     # writes the kit and copies the product files (see "Where it is used")
```

Tauri icon set (Windows, pinned CLI): `launcher\installer\node_modules\.bin\tauri.cmd icon brand\atherion\atherion-crest-1024.png -o <tmp>`,
copy the 17 desktop files into `launcher/src-tauri/icons/` (android/ios outputs discarded), then copy
`launcher/atherion.ico` over `launcher/src-tauri/icons/icon.ico` (9 sizes, premultiplied resize + light sharpening ≤ 48 px).

## Background removal (emblem)

`src/emblem.png` (1284×856) is fully opaque: its grey/white "transparency" checkerboard (≈195/≈128 grey, 8 px cells, plus a
faint grey smudge near the art) is painted into the pixels. `tools/matte_emblem.py` removes it: low-chroma grey in the
checker value range **connected to the image border** becomes background (flood fill, so the grey stone letters inside the
dark outline are never touched); a 3 px edge band gets a solved alpha (pixel = a·F + (1−a)·B with the local background grey
and the local inner colour) and a decontaminated colour (no grey halo); specks < 60 px are dropped. Result: 51.5 %
transparent, 1.1 % soft edge, 47.4 % opaque; the castle scene inside the ring and the glow are kept. Checked on near-black,
off-white and slate backgrounds with 3× edge zooms (`tools/preview.py`); no checker remnants, no halo.
`src/crest.png` (856×856) already had real alpha; its opaque level 253 is normalised to 255.

## Files

| File | What | Used by |
|---|---|---|
| `src/crest.png`, `src/emblem.png` | owner originals (unchanged) | source |
| `atherion-crest.png` | crest master, 856², real alpha | source of all crest sizes |
| `atherion-crest-trim.png` | crest trimmed to a tight square | source |
| `atherion-crest-1024.png` | crest on a 1024² transparent square (2 % margin) | Tauri icon set |
| `atherion-emblem.png` | emblem master, matted, 1284×856 | source |
| `atherion-emblem-trim.png` | emblem trimmed, 1269×821 | source of all emblem sizes |
| `web/atherion-crest-{64,128,256,512}.{webp,png}` | crest web sizes | website nav, hero tab, avatars/fallbacks, watermark (512); launcher UI (WebP only) |
| `web/atherion-emblem-{480,960}.{webp,png}` | emblem web sizes (480×311, 960×621) | website hero/auth/footer; launcher login + home hero |
| `favicon/favicon.ico` | 16/32/48 | website `/favicon.ico` |
| `favicon/favicon-{16,32,48}.png` | PNG favicons | website |
| `favicon/apple-touch-icon.png` | 180², crest on #0e0b08 (8 % margin) | website |
| `favicon/icon-{192,512}.png` | transparent PWA icons | website `site.webmanifest` |
| `favicon/icon-maskable-512.png` | crest inside the 80 % safe zone on #0e0b08 | website `site.webmanifest` (maskable) |
| `launcher/atherion.ico` | 16, 20, 24, 32, 40, 48, 64, 128, 256 | launcher `src-tauri/icons/icon.ico` (exe, window, taskbar, tray, installer, uninstaller) |
| `social/og-image.{png,jpg}` | 1200×630, emblem on a warm dark radial background | website `og:image` / `twitter:image` (JPG) |
| `tools/matte_emblem.py`, `tools/build_kit.py`, `tools/preview.py` | the pipeline above | — |

## Where it is used

`build_kit.py` copies byte-identical files to:

- `website/public/brand/` (crest + emblem web sizes, `og-image.jpg`) and `website/public/` (`favicon.ico`,
  `favicon-{16,32,48}.png`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, `icon-maskable-512.png`; the manifest
  is `website/public/site.webmanifest`).
- `launcher/ui-v3/static/brand/` (WebP only). The launcher's no-raster-image guards (`ui-v3/scripts/strip-client-art.mjs`
  and the `bundle_contains_no_client_art` Rust test, also on the embedded asset table) allow exactly
  `brand/atherion-{crest,emblem}-<n>.webp` files that are **byte-identical** to `brand/atherion/web/`; any other raster
  file still fails the build (D-032 unchanged: client art never ships).

Website: nav = crest + "ATHERION" (Montserrat 700) + "Warcraft Reborn" caps line; home hero (first tab) = emblem above the
title and the crest as tab logo; login/register/forgot/reset/verify panel = emblem; footer = emblem; hero/auth backgrounds
without client art = faded crest watermark; empty class/character slots = crest. Launcher: title-bar mark = crest; round
game badges (favourites, version card, presence) = crest on a dark badge; game page = crest + "ATHERION" lockup; sign-in
screen and home hero = emblem; avatars = crest; window/taskbar/tray/installer = `icon.ico`.

## Placeholders removed (2026-11-15)

| Where | Placeholder | Replaced by |
|---|---|---|
| Website header (all builds) | vector "two peaks in a diamond" line mark + "BRONZEBEARD" wordmark; in private builds the client's Bronzebeard realm-title lettering (`brand-title`) | crest + "ATHERION" / "Warcraft Reborn" |
| Website footer | same wordmark / realm-title lettering | emblem |
| Website login, register, forgot, reset, verify panels | same wordmark / realm-title lettering | emblem |
| Website auth background without client art | inline SVG diamond/peaks line-art watermark | faded crest watermark (`atherion-crest-512.webp`) |
| Website home hero background without client art | same inline SVG watermark | faded crest watermark |
| Website home hero tab logos | World of Warcraft logo (client art), Project Ascension logo (client art), dwarf crest, rotated-diamond placeholder | tab 1: crest (+ emblem in the panel); tab 2: dwarf crest (private builds) or crest-in-ring; tab 3: Lucide `play` glyph in a ring |
| Website favicon | `favicon.svg` (diamond/peaks) | `favicon.ico` + PNGs + `apple-touch-icon.png` |
| Website PWA manifest / OG image | none (no manifest, no `og:image`, `twitter:card` summary) | `site.webmanifest` (crest icons, maskable) + `og-image.jpg` (`summary_large_image`) |
| Website class strip, class index, class page, account character list | class/character initial letter monograms (shown without client art) | private build: the client class crests (unchanged); public build: a distinct class icon per class (game-icons.net, CC BY 3.0) in the class colour |
| Website 404/500/503 pages | inherited the old header/footer marks | new header/footer (no separate mark) |
| Website client-art selection | `brand-title`, `logo-wow`, `logo-ascension`, `logo-wotlk`, `alliance-crest`, `horde-crest` (Blizzard/Ascension logos) | removed from `scripts/copy-client-art.ts` and the local cache |
| Launcher title bar (app mark, top-left) | the "B" cropped from the client's Bronzebeard realm title (`realm-title-mark`), fallback: orange tile with a white geometric "B" | crest |
| Launcher favourites bar, version card, presence badges, carousel kicker | same "B" on a round badge / orange "B" tile | crest on a dark badge |
| Launcher game page, wizard | client realm-title lettering "Bronzebeard" + caps line (fallback: Montserrat text) | crest + "ATHERION" + "Warcraft Reborn" |
| Launcher sign-in screen (first screen / splash) and home hero | same lettering lockup | emblem |
| Launcher `ui-v3/static/favicon.svg` | orange "B" tile | removed (a desktop app; the window icon is `icon.ico`) |
| Launcher exe / window / taskbar / tray / installer / uninstaller icons (`src-tauri/icons/*`, 17 files) | generated from the orange "B" tile | regenerated from the crest; `icon.ico` 9 sizes |
| Launcher tray "new in the Shop" badge | orange dot drawn on the "B" window icon | the same dot on the crest window icon (code unchanged) |
| Launcher avatars (own avatar, friends, saved accounts, chat peer, account page) | first-letter monograms ("B", "D", …) | class icon in the class colour when the class is known (friends from the API), otherwise a neutral silhouette (Lucide `user`) |
| Launcher character rows (account characters, armory results) without client art | character initial letter | class icon in the class colour |
| Website cards without client art (news, feature, timeline, strip) | blank dark rectangles | tinted surface (6 tones picked from the art key) + faded crest |
| Launcher art frames without client art (home tiles, news cards, character banners, hero) | hidden image = blank grey box | the same designed frame (`data-art-missing` in `ui-v3/src/app.css`) |
| Launcher friends panel / Discord card / badges in the shipped build | (mock demo people and counts in screenshots) | real data only: an empty-state message without friends, Discord card only with a configured invite, no hard-coded "Chats and Groups 1" badge; the demo data lives only in the mock build (proof: `docs/evidence/brand-atherion/launcher-no-demo-data.txt`) |
| Launcher runtime art lists | `realm-title-bronzebeard`, `realm-title-mark` (client "B") in `tools/client-art.list` / `client-art-pack.list` | removed |
| `launcher/assets-src/` | `crest.svg` (anvil hexagon, the old icon source), `hero-hall.svg` | deleted |

Not changed: the retired design studies `launcher/ui/` and `launcher/ui-v2/` (never embedded or shipped since P16.6; CI
still builds them) keep their old marks. Emails are rendered by bb-api (`server/api`, outside this change): its signature
line `— Bronzebeard` (`crates/bb-api/src/mail.rs:75`) and default sender name (`config.rs:486`) still need the rename.

## Icons and fonts

UI icons are **Lucide 1.61.0** (ISC licence, lucide.dev), the set both products already used (the home "Play" tab reuses
the existing `play` glyph; launcher avatars use `user`). Class icons are from **game-icons.net by Lorc, CC BY 3.0**
(nine SVG paths, unchanged, recoloured; list in `website/ASSETS.md`); the attribution is shown in the website footer and the
launcher app menu. Fonts unchanged (D-034: Montserrat,
Roboto, Open Sans, SIL OFL 1.1). No Blizzard, Ascension or other-server logos are used anywhere in the products.
