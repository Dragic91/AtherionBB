# ui-v2 asset provenance

Every bundled third-party file, its source, author and licence. Nothing is loaded from the network at
runtime (strict CSP). No Blizzard, Ascension, CoA or game-ripped art, logos, fonts or screenshots are used.
All files were downloaded on **2026-11-11**.

Total static assets: **2.6 MB** (budget 40 MB). `static/img` 2.2 MB, `static/fonts` 224 KB,
`static/video` 216 KB, `static/sfx` 61 KB.

## Original work (made for this project)

| File | What | Licence |
|---|---|---|
| `src/lib/components/Logo.svelte` | Lockup: a rune-ringed forge medallion (snow peaks over an anvil, a spark and a crown gem), an engraved bronze nameplate with bevelled gold “BRONZEBEARD” lettering (Cinzel Decorative, SVG lighting filter), and a “Warcraft Reborn” ribbon. The rune glyphs are our own simplified strokes, not a font. | project-owned |
| `static/favicon.svg` | Medallion mark (peaks + anvil) | project-owned |
| `static/img/grain.svg` | Film-grain texture (SVG feTurbulence) | project-owned |
| `src/lib/components/Icon.svelte` | 24×24 stroke icon set (60+ icons). The Discord glyph is a generic chat-face drawing, not Discord’s logo. | project-owned |

## Photography: Unsplash License

Licence: Unsplash License, https://unsplash.com/license (free use in apps, no attribution required; credit given here anyway).

| File(s) | Source page | Author | Use |
|---|---|---|---|
| `img/hero.webp`, `img/hero-sm.webp` | https://unsplash.com/photos/a-view-of-a-mountain-range-at-sunset-PPoWdNggYu8 | Marek Piwnicki | Home backdrop (jagged snow ridge in golden light) |
| `img/peaks-dusk*.webp` | https://unsplash.com/photos/golden-sunlight-illuminates-snow-capped-mountain-peaks-at-sunset-rZUL32jxROo | Kirill Fokin | Welcome/sign-in backdrop, News |
| `img/rockface*.webp` | https://unsplash.com/photos/jagged-mountain-peak-bathed-in-warm-sunset-light-lm_CeNw9bH4 | Marek Piwnicki | spare backdrop |
| `img/valley*.webp` | https://unsplash.com/photos/snow-capped-mountains-bathed-in-golden-sunlight-TliweUwl4Bw | Ryan Klaus | Settings backdrop, wizard “Standard” card |
| `img/forge*.webp` | https://unsplash.com/photos/view-of-campfiree-x6vw3XmRm-s | Matt Benson* | Patch Notes backdrop, news art |
| `img/forge2*.webp` | https://unsplash.com/photos/molten-metal-pouring-into-ladle-zHK__gTTTds | yasin hemmati | Diagnostics backdrop |
| `img/hall*.webp` | https://unsplash.com/photos/a-dimly-lit-room-with-stone-arches-and-pillars-0uRkA06VtAU | Alexandra Zelena* | Armory backdrop, news art |
| `img/mine*.webp` | https://unsplash.com/photos/a-dark-tunnel-with-a-light-at-the-end-PDhSqtLG4cw | Alpha Perspective* | Stats backdrop |
| `img/cave*.webp` | https://unsplash.com/photos/a-dimly-lit-cave-tunnel-with-rough-textured-walls-bzcgzKmLO_A | Yosuke Ota* | Add-ons backdrop |
| `img/aurora*.webp` | https://unsplash.com/photos/snow-covered-mountain-with-aurora-borealis--3h8OXvt4-0 | Jonatan Pie* | Screenshots backdrop, Ultra-HD art |
| `img/village*.webp` | https://unsplash.com/photos/a-castle-in-the-middle-of-a-snowy-mountain-nHUMEjU_g6k | Ivars Utināns | Account backdrop, “Winter” slide |
| `img/ice*.webp` | https://unsplash.com/photos/a-large-ice-cave-in-the-middle-of-a-mountain-vcyJ0ozRRBw | Salomé Guruli* | news art |
| `img/runes*.webp` | https://unsplash.com/photos/a-stone-sculpture-of-a-person-KYvZsRaY86M | Håkan Sundblad* | Database backdrop (Rök runestone, cropped) |

\* Author and free-licence status were taken from Unsplash search listings, not from the photo page itself. Before
release, open each starred page once to confirm it is not “Unsplash+”.

**Modifications (all photos):** resized (backdrops to 2560 or 1600 px wide, cards to 640 px), re-encoded to
WebP (q 74–80) with sharp 0.35.5. `runes` is cropped to the carved face (x 380, y 700, 1300×860). At runtime
the colour grade is CSS only: saturate / contrast / brightness / sepia, a soft-light split-tone (amber highlights,
cold teal shadows), a multiply deepen layer, a vignette and film grain, so that all photos read as one painted world.

## Video: Pexels License

| File | Source | Author | Licence | Modifications |
|---|---|---|---|---|
| `video/embers.webm`, `video/embers-poster.webp` | https://www.pexels.com/video/flashing-sparks-on-black-background-9665455/ | cottonbro studio | Pexels License, https://www.pexels.com/license/ | first 12 s, scaled to 1280 px, 30 fps, VP9 CRF 40, no audio (211 KB); poster frame at 4 s as WebP. Shown with `mix-blend-mode: screen` at 32 % opacity, masked to the lower part of the screen. |

## Sound: CC0

| Files | Source | Author | Licence |
|---|---|---|---|
| `sfx/click_002.ogg`, `toggle_002.ogg`, `confirmation_002.ogg`, `error_004.ogg`, `open_002.ogg` | Kenney “Interface Sounds”, https://kenney.nl/assets/interface-sounds | Kenney (kenney.nl) | CC0 1.0, https://creativecommons.org/publicdomain/zero/1.0/ (licence text: `sfx/KENNEY-LICENSE.txt`). Unmodified. |

## Fonts: SIL Open Font License 1.1

Fetched from the Fontsource npm packages (they repackage the Google Fonts releases). Only the WOFF2 Latin subset is bundled
(no CDN). Licence texts are in `static/fonts/licenses/`. Unmodified.

| File | Family | Package | Copyright |
|---|---|---|---|
| `cinzel-latin-wght-normal.woff2` | Cinzel (variable 400–900) | @fontsource-variable/cinzel 5.3.0 | The Cinzel Project Authors (Natanael Gama) |
| `cinzel-decorative-latin-{700,900}-normal.woff2` | Cinzel Decorative | @fontsource/cinzel-decorative 5.3.0 | Natanael Gama, Reserved Font Name “Cinzel” |
| `inter-latin-wght-normal.woff2` | Inter (variable 100–900) | @fontsource-variable/inter 5.3.0 | The Inter Project Authors (Rasmus Andersson) |
| `cormorant-garamond-latin-{500,600}-italic.woff2` | Cormorant Garamond Italic | @fontsource/cormorant-garamond 5.3.0 | The Cormorant Project Authors (Christian Thalmann) |
| `jetbrains-mono-latin-400-normal.woff2` | JetBrains Mono | @fontsource/jetbrains-mono 5.2.8 | The JetBrains Mono Project Authors |

**Why these fonts:**
- **Cinzel / Cinzel Decorative** are inscriptional Roman capitals based on carved letterforms, so they suit runes cut into stone. They give the engraved “epic fantasy” voice of a Blizzard-era launcher without imitating any game’s typeface (no Friz Quadrata, Beaufort or Morpheus). Cinzel Decorative is used only in the logo.
- **Inter** is a UI sans built for screens. It has tabular figures for speeds, ETAs and stats, and stays legible at 11–13 px. Every control and body text uses it.
- **Cormorant Garamond Italic** sets taglines and ledes. It is a calligraphic “storyteller” voice that contrasts with the hard Cinzel capitals, the way Blizzard pairs a display face with a book italic.
- **JetBrains Mono** shows file paths, logs and error codes.

## Reference images (not shipped)

`screenshots/compare-*.png` place third-party launcher screenshots (CoA v0.7.6, Esteria/Kalibros) next to ours
for internal review. They are git-ignored and must never be published or bundled.
