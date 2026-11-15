# Asset provenance — Atherion launcher (legacy ui/ and ui-v2/ design studies)

> **2026-11-15 Atherion rebrand:** the shipped app (ui-v3 + `src-tauri/icons/`) uses only the owner's Atherion logo art
> from `brand/atherion/` (see `brand/atherion/README.md`). The placeholder marks below (`assets-src/crest.svg` anvil
> hexagon, `assets-src/hero-hall.svg`) were deleted; the copies inside the retired design studies `ui/` and `ui-v2/`
> (never embedded or shipped since P16.6) are historical.

Every visual asset shipped by the launcher is listed here. Rule (LAUNCHER.md §7): original art made
for this project, or SIL OFL fonts bundled locally. No Blizzard, Ascension or CoA logos, icons, fonts,
screenshots or textures.

## Original art (made for this project, 2026-11-11)

| File | What | Used by |
|---|---|---|
| `assets-src/crest.svg` | Crest: hex shield, anvil, braided-beard chevrons. Hand-written SVG paths. | `ui/static/crest.svg` (copy), app icons in `src-tauri/icons/` (generated with `npx tauri icon assets-src/crest.svg`), mocks (inline paths in `ui/mocks/mock.js`) |
| `assets-src/hero-hall.svg` | Abstract carved hall under a mountain (gradients and polygons). | reference for the Direction A/B hero; not shipped yet |
| `ui/mocks/runes.js` | The 24 rune glyphs of the Direction B dial, generated from fixed seeds as 2–4 straight strokes on a 3×4 grid plus a stave. Invented shapes, not an existing alphabet or game script. | mocks + app (`RuneDial.svelte`) |
| CSS-only decoration in `ui/mocks/*.css` and `ui/src/**` | Gradients, the rune dial, the ingot, the wax seal, the map grid. | mocks + app |

## Fonts (SIL Open Font License 1.1, bundled in `ui/static/fonts/`)

Source: the `@fontsource/*` npm packages, version 5.3.0 (published 2026-07-19), latin subset, woff2.
Each family's licence text is copied to `ui/static/fonts/licenses/<family>-OFL.txt`.

| Family | Weights | Used in | Licence file | Copyright line |
|---|---|---|---|---|
| Cinzel | 400, 700 | A, B headings | `cinzel-OFL.txt` | Copyright 2020 The Cinzel Project Authors (github.com/NDISCOVER/Cinzel) |
| Cinzel Decorative | 700 | B wordmark | `cinzel-decorative-OFL.txt` | Copyright 2012 Natanael Gama, Reserved Font Name "Cinzel" |
| Inter | 400, 500, 600 | B body | `inter-OFL.txt` | Copyright 2016 The Inter Project Authors (github.com/rsms/inter) |
| JetBrains Mono | 400 | numbers, logs | `jetbrains-mono-OFL.txt` | Copyright 2020 The JetBrains Mono Project Authors |
| Alegreya Sans | 400, 700 | A body | `alegreya-sans-OFL.txt` | Copyright 2013 The Alegreya Sans Project Authors |
| EB Garamond | 400, 600 | C body | `eb-garamond-OFL.txt` | Copyright 2017 The EB Garamond Project Authors |
| IM Fell English SC | 400 | C headings | `im-fell-english-sc-OFL.txt` | Google Inc. (OFL 1.1) |

SHA-256 of the bundled woff2 files (as copied on 2026-11-11):

```
b2a5a35a2563a2f9bf9fb91939fc6ea6c115e9811cda5c4a37d02f623c7c4dbe  alegreya-sans-latin-400-normal.woff2
5acd19a588614d23e52b741a21dd8555178ab4932c3195c6d8fb4b296f84acae  alegreya-sans-latin-700-normal.woff2
0826d61da654ac987a9f0046cdc6bcb95eba7f8d2d20f93531d51d008fedea14  cinzel-decorative-latin-700-normal.woff2
b873cdd90d6bd9ca4793c805b4175abfae00b3611ee8afccf63067133dcf1217  cinzel-latin-400-normal.woff2
8efa224fe70fef188a39c095e218b81fd31061809f2752537e33a9ec7b9c2263  cinzel-latin-700-normal.woff2
912929dba0faab5e151849ea5e988adba3080ad6d2bcc4dbff27aa427896498d  eb-garamond-latin-400-normal.woff2
6a195b7e4f518d53813581f415d7956e02049dd2762b4b9a3af80d56b4257e28  eb-garamond-latin-600-normal.woff2
f0f85c4edd2c3dc659db649e9fd0258951445d2fa0735eb43b44a1052ed3d2f5  im-fell-english-sc-latin-400-normal.woff2
8909904ab6c872eb994093482a88a28eca2cd95912d7b6fecd72103b0dc07edc  inter-latin-400-normal.woff2
f3779f1efccc4bdcdf9c0a02ab95bf6bd092ed09c48c08cedc725889edd1d19f  inter-latin-500-normal.woff2
f9a06e79cd3a2a20951c0f0e28f66dd0e6d3fda73911d640a2125c8fcb78f21a  inter-latin-600-normal.woff2
14425ba9c695763c1547f48a206b7aa60350a33ae23de09f0407877f3fcd89eb  jetbrains-mono-latin-400-normal.woff2
```

OFL note: the fonts are bundled unmodified and not sold on their own; the licence files travel with
them in the app bundle (`ui/build/fonts/licenses/`).
