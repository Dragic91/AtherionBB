# Asset provenance (WEBSITE §1.4.2, §3.10)

Every file the website ships that is not code written for this project is listed here. Rule for every build that can be
published (default, staging, `PUBLIC_MODE`): original art only, no Blizzard / Warcraft / Project Ascension / Conquest of
AzerothCore logos, icons, fonts, screenshots, textures, crests, maps or login-screen art; no text copied from them. The
only exception is the private client art below (D-032/D-033b), which never reaches such a build. P18.4 T-ART checks that
every file in `dist/` has an entry.

## Fonts (self-hosted, no CDN at runtime)

Copied at build time by `scripts/copy-fonts.ts` from pinned npm packages into `public/fonts/` (Latin + Latin-Ext WOFF2
subsets only). Licence files are copied next to them (`public/fonts/OFL-*.txt`) and served with the site.

D-034 (owner, 2026-11-12): exactly the families the official World of Warcraft website uses (computed styles read from
worldofwarcraft.blizzard.com): Montserrat for headings, Roboto for body text, Open Sans for UI and buttons. Their
proprietary faces (Blizzard, Blizz Quadrata, Semplicita Pro, Futura Demi) are not used. Code and the realmlist line use the
system monospace font (nothing shipped). Retired: Marcellus, Gelasio, Cinzel Decorative, JetBrains Mono.

| Family | Weights | Role | Source package (exact version) | Licence | Upstream |
|---|---|---|---|---|---|
| Montserrat | 500, 600, 700 | headings, eyebrows, public wordmark | `@fontsource/montserrat@5.3.0` | SIL OFL 1.1 | The Montserrat Project Authors |
| Roboto | 400, 500, 700 | body text | `@fontsource/roboto@5.3.0` | SIL OFL 1.1 | The Roboto Project Authors |
| Open Sans | 400, 600, 700 | nav, buttons, labels | `@fontsource/open-sans@5.3.0` | SIL OFL 1.1 | The Open Sans Project Authors |

## Atherion logo art (owner-supplied, D-039)

The site logo, favicons, PWA icons and social image are the owner's own Atherion art. Source, background removal, every
size and every place it is used: `../brand/atherion/README.md` (rebuilt by `brand/atherion/tools/build_kit.py`, which also
copies the files below). Shipped in every build (it is not client art).

| Asset | Files | Used for |
|---|---|---|
| Crest ("A" in a gold/stone ring) | `public/brand/atherion-crest-{64,128,256,512}.{webp,png}` | nav mark, home hero tab, empty class/character slots, faded watermark of the hero/auth backgrounds without client art |
| Emblem ("Atherion WoW") | `public/brand/atherion-emblem-{480,960}.{webp,png}` | home hero panel, login/register/forgot/reset/verify panel, footer |
| Favicons | `public/favicon.ico` (16/32/48), `public/favicon-{16,32,48}.png`, `public/apple-touch-icon.png` | browser tab, iOS home screen |
| PWA icons + manifest | `public/icon-192.png`, `public/icon-512.png`, `public/icon-maskable-512.png`, `public/site.webmanifest` | install/home-screen icons |
| Social image | `public/brand/og-image.jpg` (1200×630) | `og:image`, `twitter:image` |

The nav wordmark text "ATHERION" / "Warcraft Reborn" is set in Montserrat (D-034). Neutral graphite surfaces (CSS gradients
only) stand in wherever client art is not available (no stock photos).

## Icons

| Asset | Source / licence | Attribution shown |
|---|---|---|
| Class icons (builds without client art) | game-icons.net by **Lorc**, **CC BY 3.0** (https://creativecommons.org/licenses/by/3.0/), path data unchanged, filled with the class colour: warrior `crossed-swords`, paladin `checked-shield`, hunter `high-shot`, rogue `plain-dagger`, priest `holy-symbol`, shaman `totem-head`, mage `wizard-staff`, warlock `evil-book`, druid `paw` (`src/lib/class-icons.ts`) | attribution line in the footer (website) and the app menu (launcher) |


`src/components/Icon.astro` holds the path data of 18 icons copied from **Lucide 1.61.0** (ISC licence, lucide.dev; the
same version `launcher/ui-v3` uses). No brand logos: the Discord button uses a generic chat icon. Game icons appear only as
client art (below).

## Client art (D-032 / D-033b): never committed, never public

Real WoW/Ascension images and cinematic loops from the owner's own client, taken from the private asset pack
`E:/Bronzebeard/assets-private/` (catalogued in its `CATALOG.md`, made by `repo/tools/assets/`). `npm run art`
(`scripts/copy-client-art.ts`) selects files by name, converts/resizes them to WebP with sharp (videos and posters copied
unchanged) and writes them with `manifest.json` (key → pack path) into the **gitignored** `public/client-art/`. Used:

| Use | Pack files |
|---|---|
| Log in / register / forgot / reset / verify background (P20 redesign) | `video/bb-dunmorogh-ironforge` loop + posters (poster only for reduced motion, Save-Data, phones) |
| Home hero "game version" loops + posters | `video/bb-dwarf-hunter`, `video/bb-horde-fire`, `video/bb-lichking-throne`; closing band `video/bb-dunmorogh-ironforge` |
| Home hero tab logo ("The world" tab) | `credits/dwarfcrest` (the Blizzard/Ascension logos `logo-wow`, `logo-ascension`, `logo-wotlk`, the faction crests and the realm-title lettering were removed from the selection on 2026-11-15) |
| Realm band | `realm/bronzebeard` (Magni realm-card art) |
| Class pages and class strip | `logos/class-crest-<class>`, `logos/crest-<class>`, `ascui/2-bg-bg-<class>-<spec>` (27 class-spec paintings) |
| Page heroes, cards, news covers | 17 wide loading screens `loading/loadscreen*wide` (top 16 % with the WoW banner cropped), `maps/ironforge`, `maps/dunmorogh`, `maps/dunkazad`, `credits/*` concept art |
| Shop (P20, `/shop/*`) | client: `shop/dp-icon` (`Interface\Store\dp_icon.blp`, the DP coin), `shop/category-icon-*` (Store-tab category icons, `…\Collections\category-icon-*.blp`), `shopicons/*` (item icons of shop offers, `Interface\Icons\*`; selection lines `shop`/`shopicons` in `tools/assets/asset-pack.list`). Live web shop captures (`assets-private/ascension-store/`, INDEX.tsv): `currency/CurrencyVP.png` (LP/VP icon), `image/shop/Big_Center.webp` (promo tile), `image/shop/mounts/*` (featured banner tiles, matched to offers by name). P20 redesign (2026-11-13): `image/shop/sidebar/*` (the store's category cutout renders → `shop-side-*`, category tiles and the bundles note), `Big_Center.webp` also as the picture of bundle offers, the wide loading screens `ls-*` as card/hero/product-stage backdrops behind framed item icons (`visual()` in `src/islands/shop/shop.svelte.ts`: per category, a name keyword wins), and per-offer renders made from the client models by the P20 renders pipeline (`assets-private/shop-renders/<sku>/{card,hero,cutout}.webp` → `shop-render-<sku>-card|hero|cut.webp`, `model.glb` → `shop-render-<sku>.glb` for the on-demand 3D viewer; armor offers also on the female mannequin: `variants.female` of `shop-renders/index.json` → the same names with `-f`; optional, picked up when present). **Never used** (reference only): `image/shop/card/*-shop.webp` (realm/event cards with Blizzard/Hearthstone art), `visa.png`/`mastercard.png` (no card brands without a real provider), the captured HTML/CSS. |
| Shop product renders (P20, `/shop/*`, private builds only) | `assets-private/shop-renders/<sku>/{card,hero}.webp` + `model.glb` (copied as `shop-render-<sku>-card.webp` / `-hero.webp`, `shop-render-<sku>.glb`): rendered by `tools/shop-renders` from the owner's client models (M2/BLP via the client MPQs; docs/systems/P20-shop-renders.md); composites reuse the offer's client icon, the captured store cutouts `image/shop/sidebar/{featured,hearthstone,progressionbag}`, and client loading-screen paintings `loading/*wide.webp` as banners; armor offers also ship `*-female` files. The 3D viewer (`src/islands/shop/ModelViewer.svelte`, `src/lib/shop-viewer/`) is our code; it loads three.js (npm `three@0.170.0`, MIT licence) on demand only. |

The shop islands get client art only as the `art` prop (`shopArt()` in `src/lib/art.ts`), which is `null` in every build
without client art, so no shop bundle contains a client-art path; without art the shop shows Lucide glyphs and a CSS gold
disc for the DP mark. Shop UI icons (`src/islands/shop/SIcon.svelte`) are 26 more Lucide 1.61.0 glyphs: heart,
shopping-cart, search, gift, sliders-horizontal, x, check, clock, columns-2, package, plus, eye, bell, trash, layout-grid,
chevron-right, arrow-right, star, shield, and (P20 redesign) rotate-3d, lock, user, coins, key-round, pause, play. The spam
check widget (`src/islands/Captcha.svelte`) draws Lucide's shield and check inline; the shop search field's magnifier is
Lucide's search as a CSS data URI. In builds without client art the shop's product pictures are these glyphs over a
category colour field (CSS only).

`src/lib/art.ts` uses them only in `astro dev` (BB_BUILD=dev) and in explicit `PRIVATE_ART=1` builds (output
`dist-private/`, noindex, a "never publish" banner; refused together with `PUBLIC_MODE`). Every other build deletes
`<outDir>/client-art` (integration in `astro.config.mjs`), renders neutral surfaces and the vector wordmark, and
`scripts/postbuild.ts` plus `tests/unit/build.test.ts` assert that `dist/` has no client-art file or reference.
Screenshots that show client art (`screenshots/*.png`) are gitignored as well. Video policy: autoplay muted loop
playsinline with a poster; poster only for reduced motion, Save-Data and screens below 768 px; loops below the fold load
when they come near the viewport.

## Text

Feature, class, timeline and news text is written by us from `refs/bronzebeard-live/` research, `docs/systems/` audits
and `docs/PROGRESS.md` milestones (paraphrased; sources in each content file's front-matter and in `src/lib/classes.ts`).
No invented news, numbers or names (D-034). Rules, FAQ, Discord, Bug report and Privacy text are working drafts written for
this project; Legal notice text is owner-supplied in P17.6.

## Mock API fixtures

Character, guild, item and account names in `dev/mock-api/fixtures.mjs` and the `Mock …` world-database rows in
`dev/mock-api/server.mjs` are invented for this project (dev/test only, never shown by a real build). No real player
data and no game data are used.
