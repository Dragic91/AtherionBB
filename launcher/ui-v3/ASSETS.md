# ui-v3 asset provenance

This file lists every bundled third-party file with its source, author and licence. Nothing is loaded from the network at runtime (strict CSP).

**Not used here:** Blizzard logos, icons, key art, screenshots or fonts. No Ascension or CoA art, and nothing ripped from the game.

The Battle.net look comes only from layout, colour values, type roles and proportions (see `DESIGN-RESEARCH.md`).

## Original work (made for this project)

| File | What | Licence |
|---|---|---|
| `src/lib/components/Logo.svelte`, `static/favicon.svg` | Bronzebeard mark (flat bronze disc `#b87440` with two white peaks) and the wordmark, set in Plus Jakarta Sans 800 with a "WARCRAFT REBORN" caps line. Plain shapes, no gradients. | project-owned |
| Discord card glyph in `Icon.svelte` (`discord`) | A generic speech-bubble drawing, not Discord's logo | project-owned |

## Icons: Lucide (ISC)

| What | Source | Licence |
|---|---|---|
| 70 line icons (`src/lib/components/Icon.svelte`) | npm `lucide` **1.61.0** (released 2026-10-21), https://lucide.dev | ISC, © Lucide Contributors (and Feather, MIT, © Cole Bemis). The licence ships in `node_modules/lucide/LICENSE`. The icon path data is compiled into the bundle (tree-shaken); nothing is fetched at runtime. |

## Fonts: SIL Open Font License 1.1

The fonts come from the Fontsource npm packages, which repackage the Google Fonts releases. Only the WOFF2 Latin subset is bundled, unmodified. The licence texts are in `static/fonts/licenses/`.

| File | Family | Package | Copyright | Role |
|---|---|---|---|---|
| `plus-jakarta-sans-latin-wght-normal.woff2` | Plus Jakarta Sans (variable 200–800) | @fontsource-variable/plus-jakarta-sans 5.2.8 (2025-09-17) | The Plus Jakarta Sans Project Authors (Tokotype) | Headings, nav tabs, buttons, caps labels: the free stand-in for Battle.net's **Object Sans** |
| `noto-sans-latin-wght-normal.woff2` | Noto Sans (variable 100–900) | @fontsource-variable/noto-sans 5.2.10 (2025-09-17) | The Noto Project Authors | Body/UI text: the **same** face the Battle.net app uses for body text |
| `jetbrains-mono-latin-400-normal.woff2` | JetBrains Mono | @fontsource/jetbrains-mono 5.2.8 (copied from ui-v2) | The JetBrains Mono Project Authors | File paths, logs, error codes |

## Photography: Unsplash License (reused from ui-v2)

Licence: Unsplash License, https://unsplash.com/license. Free use in apps; no attribution is required, but credit is given here.

Images are used at full colour, with no CSS grading. There is one key-art image per screen:
- `hero`: the game page and the first carousel slide.
- `peaks-dusk`: sign-in.
- The others: carousel slides, news cards and screenshot samples.

| File(s) | Source page | Author |
|---|---|---|
| `img/hero*.webp` | https://unsplash.com/photos/a-view-of-a-mountain-range-at-sunset-PPoWdNggYu8 | Marek Piwnicki |
| `img/peaks-dusk*.webp` | https://unsplash.com/photos/golden-sunlight-illuminates-snow-capped-mountain-peaks-at-sunset-rZUL32jxROo | Kirill Fokin |
| `img/rockface*.webp` | https://unsplash.com/photos/jagged-mountain-peak-bathed-in-warm-sunset-light-lm_CeNw9bH4 | Marek Piwnicki |
| `img/valley*.webp` | https://unsplash.com/photos/snow-capped-mountains-bathed-in-golden-sunlight-TliweUwl4Bw | Ryan Klaus |
| `img/forge*.webp` | https://unsplash.com/photos/view-of-campfiree-x6vw3XmRm-s | Matt Benson* |
| `img/forge2*.webp` | https://unsplash.com/photos/molten-metal-pouring-into-ladle-zHK__gTTTds | yasin hemmati |
| `img/hall*.webp` | https://unsplash.com/photos/a-dimly-lit-room-with-stone-arches-and-pillars-0uRkA06VtAU | Alexandra Zelena* |
| `img/mine*.webp` | https://unsplash.com/photos/a-dark-tunnel-with-a-light-at-the-end-PDhSqtLG4cw | Alpha Perspective* |
| `img/cave*.webp` | https://unsplash.com/photos/a-dimly-lit-cave-tunnel-with-rough-textured-walls-bzcgzKmLO_A | Yosuke Ota* |
| `img/aurora*.webp` | https://unsplash.com/photos/snow-covered-mountain-with-aurora-borealis--3h8OXvt4-0 | Jonatan Pie* |
| `img/village*.webp` | https://unsplash.com/photos/a-castle-in-the-middle-of-a-snowy-mountain-nHUMEjU_g6k | Ivars Utināns |
| `img/ice*.webp` | https://unsplash.com/photos/a-large-ice-cave-in-the-middle-of-a-mountain-vcyJ0ozRRBw | Salomé Guruli* |
| `img/runes*.webp` | https://unsplash.com/photos/a-stone-sculpture-of-a-person-KYvZsRaY86M | Håkan Sundblad* |

\* Author and free-licence status come from Unsplash search listings, as recorded in ui-v2 `ASSETS.md`. Before release, open each starred page once to confirm the photo is not "Unsplash+".

All images were resized and re-encoded to WebP by ui-v2 (see `../ui-v2/ASSETS.md`).

## Sound: CC0 (reused from ui-v2)

| Files | Source | Licence |
|---|---|---|
| `sfx/*.ogg` | Kenney "Interface Sounds", https://kenney.nl/assets/interface-sounds | CC0 1.0 (`sfx/KENNEY-LICENSE.txt`) |

**Removed from v2:** the ember video, the film grain, and the Cinzel, Cinzel Decorative, Cormorant and Inter fonts.

## Reference images (not shipped, git-ignored)

`screenshots/compare-*.png` place our screens next to Battle.net screenshots and next to ui-v2, for internal review only.
- Some Battle.net shots are public, from Blizzard's 2021 news post.
- Others are the owner's own captures, with the friends panel blurred.

These files are listed in `.gitignore`. They must never be committed, published or bundled.
