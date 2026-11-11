# ui-v3 design research: the Battle.net desktop app

Date: 2026-11-11. Goal: rebuild the Bronzebeard launcher UI in the visual language of Blizzard's own
Battle.net desktop app (owner request after rejecting `ui` "Runeforged Stone" and `ui-v2` "Forgelight").
We copy the *style* (layout grid, proportions, palette, type roles, button shapes, motion), never Blizzard's
assets: no Blizzard logos, icons, key art, screenshots or font files ship in this folder.

Evidence comes from three places. Each claim below names its source.
- **[SRC]**: Blizzard's live CSS and the installed app binary (string scan only). URLs are in §A.0.
- **[OWNER]**: two screenshots of the current app (Home and the WoW game page, 1600×1000) taken on the
  owner's PC. These are reference only. They contain personal account and friend names, so they are **not**
  in the repo, and every comparison image blurs the right panel. Hex values were sampled from the PNGs
  pixel-exactly with a canvas script.
- **[EST]**: values measured from public screenshots (Blizzard news posts, download page). See §A.

## 1. Findings: what we matched

### 1.1 Layout grid (owner screenshots, 1600×1000 window → our 1280×800 / 1040×680)

| Region | Battle.net | ui-v3 |
|---|---|---|
| Window chrome | Frameless. Tiny min/max/close glyphs top-right, above the social column | `WindowControls.svelte`, 38×22 px glyphs, fixed top-right |
| Top bar | App mark + small chevron (app menu), two 24 px square back/forward buttons on `#23262e`, uppercase tabs **HOME · GAMES · SHOP · [current game]** about 17 px bold, active tab white with a 2 px `#148eff` underline, inactive about 72 % white; bell on the right | `TitleBar.svelte`: our mark + chevron (menu: Settings, Tools, Check for updates, Language, Support, Log out, Exit), back/forward with history (Alt+←/→), tabs **HOME · NEWS · ARMORY · DATABASE · BRONZEBEARD[: PTR]**, download mini-progress, bell + badge |
| Favourites strip | Rounded `#23262e` band (about 56 px), "FAVORITES" 12 px bold caps `#8c8e91`, round game icons, "+"; the selected game cell is `#303237` with a blue bottom bar | `FavBar.svelte`: Bronzebeard Live + PTR (channel) icons, "+" opens the first-run wizard |
| Home | Rounded (4 px) key-art carousel about 1235×520. Left 40 % darkened with the game logo, a 2-line bold white headline (about 26 px), a grey body (about 17 px, `#9fa3b2`) and a solid blue **Play Now** (`#0074e0`, 4 px radius). Square-ish 28×62 outlined prev/next arrows. Pause button bottom-left. Four story cards overlap the carousel's lower edge (image, then `#313339` footer with a small caps game label and a bold 2-line title); the active card has a blue progress bar. "Recommended" title (about 21 px, 800) + outlined "Visit Shop" + arrows | `Home.svelte`: identical structure. The story cards drive the carousel (9 s auto-advance with a progress bar, paused on hover or with the pause button). "Latest news" row with an "All news" outlined button + arrows, then a development feed and a realm status panel |
| Game page | Game-tinted rounded panel (WoW: purple `#2b2549`/`#312756`) with the key art and the game logo top-left, "▲ View Less". On the right: "GAME VERSION & ACCOUNT" (13 px bold caps), a version card (dark `#0e0c1d`, 1 px light border, game icon, bold name, grey subline, chevron), a **Play** button 272×56 `#0074e0` with an attached gear segment (1 px divider), "Version: 12.1.5.70783" grey. Then a title row (bold 19 px game name, small outlined tinted buttons with line icons: Patch Notes, Shop, Forums …, "…"). Then a lighter tinted **FEATURED** panel with a "More" button and 3 large cards (image, small caps category, bold title) | `Game.svelte` + `PlayButton.svelte`: same. Tint = deep bronze (`#2e231c` hero, `#3a2c22` featured, `#45352a` cards) instead of WoW purple. Version card = channel (Live/PTR) + profile (Standard/Ultra-HD) + account. Gear menu: verify, repair, launch options, clear WDB cache, show in Explorer, change location, version history/rollback, HD patches. Progress appears under the button (phase, %, bar, MB, speed, ETA, current file). Title-row buttons: Patch Notes, Add-ons, Characters, Screenshots, "…" (Stats, Tools, Armory, Database, Website, Screenshots folder) |
| Social column | About 296 px. Avatar 48 px with a green status dot, name in light blue `#add8ff` + chevron, "Online" grey, pop-out icon. Two 40 px square grey buttons (add friend, manage) + search field. Collapsible "▾ ★ Favorites - 0/0" and "▾ Friends - 1/2" groups. Friend rows: 40 px avatar + dot, light-blue name, grey status line, game icon on the right. Bottom: "Chats and Groups" (`#313339`, bold) + a collapse icon | `SocialPanel.svelte`: same. The Discord community card (D-028a: counts + invite only) sits above "Chats and Groups". Collapses to a 60 px avatar strip (automatic below 1200 px) |

### 1.2 Colour palette

Sampled from the owner screenshots [OWNER], cross-checked against the `--battle-net-*` tokens [SRC S3]:

| Role | Sampled | Blizzard token | ui-v3 token |
|---|---|---|---|
| App background | `#15171e` | gray-600 `#15171e` | `--bg` |
| Raised (popover base, rows) | n/a | gray-500 `#1a1c23` | `--bg-raised #1b1d24` |
| Favourites band, search field | `#23262e`, `#23252b` | gray-400 `#22242c` | `--surface #23262e` |
| Grey buttons, card footers, scrollbar | `#313339` | gray-300 `#292b33` + white | `--control #313339` |
| Selected favourite cell | `#303237` | n/a | `--control` |
| Outlined button border | `#484a4f` to `#525459` | white 24-30 % | `--outline #525459` |
| Primary (Play / Play Now) | `#0074e0` | blue-600 `#0074e0` | `--blue` |
| Primary hover, progress, active tab underline | `#148eff` | blue-500 `#148eff` | `--blue-hover`, `--accent` |
| Pressed / disabled | n/a | blue-700 `#005aad` / 800 `#003f7a` | `--blue-active`, `--blue-disabled` |
| Friend names | about `#add8ff` | blue-200 `#add8ff` | `--link #a6d4ff` |
| Text primary / secondary / muted | `#ffffff` / `#bebec0` / `#8c8e91` | white 100/72/48 % | `--text`, `--text-2`, `--text-3` |
| Online dot | `#6cdb00` | alert-green-500 `#6cdb00` | `--ok` |
| Warning / error | n/a | `#ffb400` / `#dd0000` | `--warn #ffb400`, `--err #ff4545` (lighter red for contrast on dark) |

### 1.3 Typography: font identified and the free alternative

- **Battle.net uses Object Sans for headings and Noto Sans for body text** [SRC]:
  - `--battle-net-typography-heading-font-family: Object Sans` (700) and `…-body-font-family: Noto Sans`
    (news.blizzard.com CSS, S3).
  - The download page preloads `ObjectSans-Bold.woff2` (S1).
  - The app binary contains `font-family: 'Object Sans'` (bold 26 px labels) and
    `p { font: 14px Noto Sans; line-height: 20px }` (S5).
  - The app also bundles a proprietary "Blizzard" family (BlizzardReg/Bol/Lig.ttf). We do not use it.
- **Object Sans is commercial (Pangram Pangram), so we substitute Plus Jakarta Sans (SIL OFL 1.1).**
  - We rendered "HOME GAMES SHOP", "through Azeroth Midnight", "GAME VERSION & ACCOUNT", "Chats and Groups",
    "Play" and "Recommended" in Open Sans, Noto Sans, Inter, Roboto Flex, IBM Plex Sans, Source Sans 3,
    Figtree, Nunito Sans, Plus Jakarta Sans and Manrope, side by side with crops of the owner screenshots.
  - Plus Jakarta Sans 700-800 is the closest match: geometric-grotesk bowls, large x-height, flat terminals,
    wide caps for the nav and the same heavy bold colour. Manrope is the runner-up. Inter is close in weight
    but narrower and more neutral.
- **Body: Noto Sans itself (SIL OFL 1.1).** It is the identical face, so proportions and metrics match
  exactly. The owner screenshots confirm it: single-storey `g`, humanist `a`/`e`.
- **Roles in ui-v3** (`src/app.css`, `src/fonts.css`; both files bundled under `static/fonts`):
  - `--f-head` (Plus Jakarta Sans): nav tabs (about 16 px, 700, caps, +0.01em), buttons (700),
    headings (800), small caps labels (12 px, 700, caps).
  - `--f-ui` (Noto Sans): body, statuses, inputs, lists (14 px base).
  - There is **no serif and no italic** anywhere. Letter-spacing stays at about 0, never the wide-tracked
    caps of v2.

### 1.4 Spacing, radii, shadows, icons, motion

- Spacing: 4/8 px grid. 20 px outer gutter, 14-16 px card gaps, 22-28 px panel padding (S3 `--global-size-*`).
- Radii: 2 px (outlined/small buttons, fav cells, list rows), 4 px (primary buttons, carousel, cards, inputs),
  6 px (game panel). Pills only for badges. Measured: Play Now and Play are 4 px; small outlined buttons 2 px.
- Shadows: almost none. Depth comes from tonal steps (`#15171e` → `#1b1d24` → `#23262e` → `#313339`).
  Popovers and dialogs use `0 12px 32px rgba(0,0,0,.55)`. Story cards use `0 5px 15px rgba(0,0,0,.3)` (S3 md).
- Icons: thin monoline, 1.75-2 px stroke, rounded joins, 70 % white → **Lucide** (ISC), bundled at build time
  through the `lucide` package (tree-shaken, no runtime fetch).
- Motion: 100/200/300 ms, ease-out `cubic-bezier(0,0,.2,1)` (S2). Only colour/opacity fades. The carousel
  crossfades with a 9 s progress bar, popovers fade 4 px and dialogs scale from 0.98. No glows, particles,
  parallax, sweeps or sparks (all removed from v2). `prefers-reduced-motion` and Settings → Motion cut
  everything to 0-100 ms.

### 1.5 What ui-v3 deliberately does NOT copy from ui-v2

ui-v2 "Forgelight" (`../ui-v2/screenshots/home-ready-1280x800.png`) had:
- Cinzel/Cinzel Decorative serif caps and italic Cormorant taglines;
- a gold "ingot" Play button with sweep, sparks and glow;
- an ornate medallion logo, corner studs and diamond rules;
- a graded, parallax, ember-video backdrop behind translucent glass panels;
- a gold/ember palette, a 30 px status footer and flowery eyebrows ("Chronicles of the mountain").

All of it is gone. ui-v3 has:
- flat opaque dark surfaces and one blue for actions;
- one key-art image per screen (carousel, game panel, sign-in) shown in full colour without filters;
- a plain wordmark (bronze disc with two white peaks + "Bronzebeard" in 800 weight).

### 1.6 The owner's reference launcher (`wowlauncher-ref/preview.png`, no licence: ideas only)

It confirms the same Battle.net grammar: caps nav tabs, a favourites strip with round icons, a left logo column,
the Play button bottom-left with a version select and gear, story cards and a "Chats" bottom button. We took no
code or assets from it. Its golden Install button is the one thing we did *not* follow; Battle.net uses blue.

---

## Appendix A: raw research notes (sources, measurements)

Collected 2026-11-11. Purpose: build an ORIGINAL launcher "in the same style". Do not copy Blizzard
assets (logos, icons, key art, font files). Values marked **[SRC]** come from Blizzard CSS or app binaries.
Values marked **[EST]** were sampled or measured from screenshots and are approximate. JPEG compression
and the dark-overlay framing in the marketing shots push sampled colours slightly darker or warmer.

### A.0. Sources

| ID | Source |
|---|---|
| S1 | https://download.battle.net/en-us/desktop (HTML; preloads `ObjectSans-Bold.woff2/.woff/.eot` from blz-contentstack-assets.akamaized.net) |
| S2 | https://d2zsxgsqjmrnrw.cloudfront.net/css/desktop.4aa69cd73710b936d087f60fc562e9652b765491.css (download-page CSS: nav tokens, `--color-physical-*`, motion tokens) |
| S3 | https://news.blizzard.com/en-us → https://d1yyz1eeguqcjh.cloudfront.net/production-next/_next/static/css/134fbce220ccd657.css (Blizzard web design system: `--global-*`, `--semantic-*` and a **`--battle-net-*` brand theme**) |
| S4 | https://forge.akamaized.net/fonts/object-sans.css (Blizzard-hosted `@font-face` for 'Object Sans' 400/500/700, normal and italic) |
| S5 | Local install `C:\Program Files (x86)\Battle.net\Battle.net.17986\battle.net.dll` (read-only string scan of the current app build). The app is Qt5 + CEF (`libcef.dll`, `Qt5Quick.dll`). |
| S6 | https://news.blizzard.com/en-us/article/23583668/welcome-to-the-new-battle-net (2021 "new Battle.net" announcement and screenshots) |
| S7 | Apple App Store listing for the Battle.net mobile app (2025 notes: Shop, Games and News tabs; new Games-tab navigation): https://apps.apple.com/us/app/battle-net/id1241040030 |
| S8 | Softpedia changelog (Games-tab nav collapsible state; customizable games navigation): https://mac.softpedia.com/progChangelog/Battle-net-App-Changelog-139250.html |

Reference screenshots (scratchpad only, never ship). Folder:
(kept in the agent scratchpad outside the repo; never committed)
- `01-2025-games-grid-download-page.jpg`: current design (HOME / GAMES / SHOP, Favorites strip, All Games grid). Source: `header-bg-lg-Updated.png` on S1. The window is shown in perspective.
- `02-2021-game-tab-play-button.jpg`: game tab with Play button, version dropdown, news cards and friends panel (S6).
- `03-2021-all-games-grid.jpg`: All Games grid with left filter list (S6).

### A.1. Layout grid

Current structure (01, 2025 download-page hero) compared with 2.0 (02/03, 2021):

- **Window.** The app draws its own frameless chrome. Minimise, maximise and close are thin line glyphs
  (about 10 px) in the top-right corner, above the profile block, with no title text. [EST, 01/02]
- **Top bar, row 1 (about 88 px tall incl. chrome) [EST 02].**
  - Left side: Battle.net logo mark with a small chevron, which opens the app menu (about 32 px mark).
  - Current design (01): back and forward arrows follow the logo, then the text tabs **HOME · GAMES · SHOP**.
    The tabs are small, uppercase, semi-bold or bold, about 11-13 px, with about 24 px between tabs.
  - The active tab is white with a 2 px blue underline. Inactive tabs are about 60-70% white.
  - The 2021 version had GAMES · SHOP · "…" at a larger size (about 18 px) and also uppercase.
  - Right side of the content column: notification bell with a red count badge (01).
    The 2021 version also had "what's new" and downloads icons. Icons are about 20 px with about 16-24 px gaps.
  - Far right, above the social column: avatar (about 40 px circle) with a status dot (green online,
    amber away, red busy), BattleTag (about 15 px, white), status line ("Online ▾", about 12 px, grey),
    and a pop-out icon.
- **Row 2: games strip, about 62 px tall [EST 02].**
  - Current design (01): a "FAVORITES" label (about 9-10 px, uppercase, muted) followed by about 32 px
    game icons and a "+" add button. Favorites can be added from the "+", removed by right-click and
    reordered by drag (S8 and press coverage of 2.5.0).
  - The strip sits on a slightly lighter band (#282c38 to #2a2a34) [EST] with radius about 4 px.
  - In 2021 (02) the band began with an "ALL GAMES" grid button. The selected game had a lighter cell
    plus a 3 px bottom accent bar.
- **Left rail.**
  - Games view (01/03): a filter list about 200-230 px wide. Optional search field at the top.
  - Filter rows: "My Games / Installed / Favorites", a divider, then "All Games / Start For Free /
    Handheld / Mobile / MacOS". Each row is about 32 px tall, with a count badge right-aligned.
  - The active row has a lighter fill plus a 2-3 px blue left bar (#0074e0-ish) [EST 03].
- **Game page (02).**
  - Left column, about 300-340 px wide:
    - Game logo art at the top (about 280 px wide).
    - Then link rows with 16 px line icons ("Shop …", "Forums ↗", "Patch Notes"), about 32 px rows.
    - The column is pinned to the bottom. **GAME VERSION** label (12 px uppercase, muted), then the
      version/region dropdown (about 272×32, fill #2d2e33 [EST]).
    - Then the **PLAY button** (about 272×54 [EST], split button). The main area reads "PLAY", centred,
      about 20 px bold uppercase white. A gear segment of about 37 px sits on the right, separated by
      a 1 px darker divider.
    - Then a version string ("Version: 9.0.2.37142", about 12 px muted).
  - The game's key art fills the page background behind everything at low opacity, fading to the
    surface colour.
  - Centre column (about 1100 px at a 1800 px window):
    - Hero carousel about 1115×376: image left (about 60%), text panel right (#2b2b33).
    - The text panel has an eyebrow tag ("NEW EXPANSION", green #6cdb00-ish with a cart icon), a
      28 px bold title, 18 px body text and a full-width grey "Shop now" button (about 400×32).
    - Carousel pager under it: pause glyph plus dash indicators (about 40×4). The active dash is
      bright blue (#04aefb sampled; `#009dff`/`#00aeff` [SRC S2/S5]).
    - Then a row of 3 news cards: about 361×307 each, gap 16 px, image about 203 px tall. The body is
      #282b32 [EST] with a "NEWS" eyebrow (12 px uppercase bold muted) and an 18 px bold title.
    - Then "LATEST NEWS" and "ACROSS BATTLE.NET" section headers (uppercase, about 15 px bold, muted)
      with wide cards.
- **Social panel (right), about 310 px wide [EST 02], darker than content (#1d1d27).**
  - Top: add-friend and manage icon buttons (about 36×36, fill #26262e) plus a search input (#2b2b33).
  - Collapsible groups with ▾ triangles: "Playing World of Warcraft - 2", "Favorites - 4/5" and
    "Friends - 10/32". Group headers are about 14 px, light grey.
  - Friend rows are about 56 px tall:
    - 40 px avatar with a status dot at bottom-left.
    - Name about 14-15 px in light blue-grey (#7f90a0 sampled on blue-tinted names) or white, plus a
      gold ★ for favourites.
    - Activity line about 12 px muted ("Torghast - Frostmane").
    - Game icon at the right (about 24 px).
  - Bottom: a full-width **"Chats and Groups"** button (272×40, grey #393941 to #4c485f). It was
    uppercase in 2021 and is sentence case in 2025.
- **Games grid (01/03).**
  - Header "All Games" (2025: mixed case, about 22 px bold) with a right-aligned "Sort by: Last Played ▾".
  - Box-art cards are portrait, about 180×240 (3:4) in a 6-column grid with gap about 24 px and row gap
    about 60 px.
  - Each card has a gold star toggle in the top-left (about 14 px), then the title (14-15 px white,
    medium) and genre (12 px muted).
- **Notifications.** A consolidated notifications hub (messages plus download status) opens from the bell (S6).

### A.2. Colour palette

### 2a. Sourced: `--battle-net-*` brand tokens (S3)

| Token group | Values |
|---|---|
| Gray (surfaces) | 50 `#ebecef` · 100 `#d5d7dd` · 200 `#5a5d70` · 300 `#292b33` · 400 `#22242c` · 500 `#1a1c23` · 600 `#15171e` · 700 `#111218` |
| Blue | 100 `#e0f0ff` · 200 `#add8ff` · 300 `#7abfff` · 400 `#47a6ff` · **500 `#148eff`** · **600 `#0074e0`** · 700 `#005aad` · 800 `#003f7a` |
| White alpha | 3/6/12/18/24/36/48/60/72/84 % (`rgba(255,255,255,a)`) |
| Black alpha | 6/12/24/48/60/72 % |
| Alert | green 500 `#6cdb00`, 600 `#54a800` · yellow 500 `#ffb400`, 600 `#cc9000` · red 500 `#dd0000`, 600 `#b10000`, 800 `#580000`, 900 `#420000` |
| Accents ("elemental") | electro `#74eef5` `#00e6f2` `#00c6d7` · mana `#fcb4e0` `#f87dcc` `#f23b8e` · pyro `#ffb54c` `#ff9500` `#fa7900` |

### 2b. Sourced: Battle.net nav/download page (S2)

- Battle.net button: `--navbar-button-color-battlenet: #0074e0`, hover `--navbar-button-color-battlenet-hover: #148eff`.
- Secondary button: `#060c11`, hover `#101723`.
- Brand blue (logo/footer): `#009dff`. Primary scale: 300 `#66c4ff`, 400 `#33b1ff`, 500 `#009dff`, 600 `#007ecc`.
- Accent blue-grey: `#5d7198` at 40/60/80 % alpha.

### 2c. Sourced: Blizzard web design-system defaults (S3)

These cover generic Blizzard web pages, not specific to Battle.net, but they are the same family.

- Background scale: 800 `#0a0d15` · 700 `#151c28` · 500 `#232a39` · 300 `#323a48` · 100 `#3a465f`.
- Primary: 300 `#38a8ff` · 400 `#0592ff` (hover) · 500 `#0076d1` (default) · 600 `#00599e` (disabled) · 700 `#003c6b`.
- Text: heading `#fff`. Label rgba(255,255,255,.7). Description/inactive rgba(255,255,255,.5).
  Placeholder rgba(255,255,255,.3). Link `#0592ff`, link hover white.
- Feedback: success `#00ff94` / `#66ffbf`. Warning `#ffbb33` / `#ffdd99`. Error `#f31d77` / `#f87cb0`.
- Feedback tints: fill at 12 % alpha, border at 24 % alpha.
- Secondary buttons use translucent `rgba(93,113,152,.4)`, hover .6. Tertiary buttons are transparent,
  hover rgba(255,255,255,.05).

### 2d. Sourced: inside the app binary (S5)

- Embedded HTML style: `a:active, a:visited { color: #00aeff }` and `p { font: 14px Noto Sans; line-height: 20px }`.
- Qt label style: `color: #ffffff; font-weight: bold; font-size: 26px; font-family: 'Object Sans'`.

### 2e. Estimated from screenshots (02 is the 2021 build; 01 is the 2025 build)

| Element | Hex [EST] | Closest token |
|---|---|---|
| App base / social panel / top bar | `#1b1e25` to `#1d1d27`; 2025 top bar `#171a23` | gray-500 `#1a1c23` |
| Left column / page behind art | `#191d28` | gray-500/600 |
| Raised panels, cards, inputs | `#282b32` to `#2b2b33`; games strip `#282c38` | gray-300 `#292b33` |
| Dropdown fill | `#2d2e33` | gray-300 + white 3 % |
| Icon button fill | `#26262e` | gray-400 `#22242c` |
| Grey button (Shop now / Chats) | `#393941` to `#4b494c` | white 12-18 % on gray-300 |
| PLAY button | sampled `#0070b2` (darkened by JPEG/overlay) | **blue-600 `#0074e0`** (hover blue-500 `#148eff`) |
| Carousel active dash / links | `#04aefb` | `#00aeff` / `#009dff` |
| Count badge | `#53506f`-ish | `#5a5d70` gray-200 |
| Text: primary / secondary / muted | `#ffffff` / about 72 % white / about 48 % white | white-100/72/48 |
| Favourite star | gold, about `#ffb400` | alert-yellow-500 |
| Status dots | green `#6cdb00`, amber `#ffb400`, red `#dd0000` | alert tokens |

**Recommended palette (original, in-style):**
- Surfaces: base `#111218`, app `#15171e`, panel `#1a1c23`, raised `#22242c`, card/input `#292b33`.
- Borders: white 6-12 %.
- Primary: `#0074e0`, hover `#148eff`, pressed `#005aad`, disabled `#003f7a` with white 48 % text.
- Focus: 2 px white outer ring with a dark inner ring (S3 `accessibility-focus-*`).

### A.3. Typography

- **Headings and display text: Object Sans** (Pangram Pangram, commercial).
  - Evidence: `--battle-net-typography-heading-font-family: Object Sans`, weight 700, letter-spacing 0 (S3).
  - The download page preloads `ObjectSans-Bold.woff2` (S1).
  - Blizzard hosts `object-sans.css` with weights 400/500/700 (S4).
  - The app binary styles labels with `font-family: 'Object Sans'` (S5).
- **Body and UI text: Noto Sans**, regular 400 and bold 700.
  - Evidence: `--battle-net-typography-body-font-family: Noto Sans` (S3).
  - The app binary contains `p { font: 14px Noto Sans; line-height: 20px }` (S5).
  - The app's CEF cache holds Noto Sans Thai/Arabic `@font-face` rules for localisation (local cache, S5).
- **The app also bundles a proprietary "Blizzard" family.** battle.net.dll references
  `resources/fonts/BlizzardReg.ttf`, `BlizzardBol.ttf` and `BlizzardLig.ttf`, plus a font CSV mapping (S5).
  This is presumably the "Blizzard"/"Blizzard Global" face fans mention. It is proprietary; do not use it.
- **"Blizzard Global", Open Sans, Roboto and Inter are not the Battle.net brand fonts.**
  - Roboto/Montserrat/Archivo appear only as defaults or fallbacks for other Blizzard sites in S2/S3.
  - Other games' themes use their own faces (Exocet, Belwe, Field Gothic, BigNoodle, Config,
    Alegreya Sans…) (S3).
- **Scale** (S3 semantic tokens, desktop):
  - Body: xs 12/17, sm 14/20, md 16/22, lg 18/25, xl 20/28, xxl 24/34.
  - Heading: xxs 12, xs 14, sm 16, md 18, lg 20, xl 24, xxl 32 (line-height about 110 %).
  - Title: sm 36, md 48, lg 60.
  - Weights: regular 400, medium 500, bold 600-700.
  - Letter-spacing: 0 by default. "Comfy" is 0.5 px, used for small uppercase.
- **Uppercase.**
  - Nav tabs (HOME/GAMES/SHOP), the "FAVORITES" label, eyebrows ("NEWS", "NEW EXPANSION"), the
    "GAME VERSION" label, section headers and the PLAY button are uppercase, bold and small.
    Add about +0.5 px tracking at 11-13 px [EST 01/02].
  - Content titles, friend names and the 2025 "All Games" heading are sentence or title case.
- **Recommended FREE alternatives.**
  - Body: use **Noto Sans** itself (SIL OFL 1.1, Google Fonts). It is identical to Blizzard's body
    face, so proportions match exactly.
  - Headings: **Plus Jakarta Sans** (OFL) at weight 700-800.
    - Object Sans is a geometric neo-grotesk with round, near-circular bowls, wide-ish proportions,
      a single-storey feel, flat terminals and a large x-height.
    - Plus Jakarta Sans shares the geometric/grotesk hybrid, generous x-height, open apertures and
      similar bold colour, and it has 400-800 weights.
    - Runner-up: **Manrope** (OFL), slightly narrower and more technical.
    - For a wider, more display-like look: **Sora** (OFL).
    - Avoid Montserrat as the main heading face. It is wider and more "poster", and Blizzard uses it
      only as a generic accent.

### A.4. Spacing, radii, shadows, borders

- **Spacing scale (S3 `--global-size-*`):** 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 24, 28, 32, 36, 40,
  48, 56, 64, 72, 80 px. An 8 px base with 4 px half-steps.
- **Spacing seen in the app [EST 02]:** outer gutters about 16-24 px. Card gaps 16 px. Panel padding
  about 16 px. Friend-row pitch about 56 px. List-row pitch about 32 px.
- **Radii (S3):** xs 2, sm 3, **md 4 (all buttons/actions)**, lg 6, xl 8, pill 100 px.
  - The app is fairly square: buttons, inputs and cards are about 2-4 px; badges are pills. [EST 02]
  - The download-page nav buttons use `--nav-size-100` (8 px).
- **Shadows (S3):** sm for headings; md `0 5px 15px rgba(0,0,0,.3)` for actions; lg `0 10px 24px rgba(0,0,0,.3)`.
  In-app depth comes mostly from flat tonal steps, not shadows. [EST]
- **Borders:** 1 px (sm) and 2 px (md) sizes (S3). Input border white 30 %, hover 80 %, focus 70 %.
  Primary-button border white 15 % (S3). Dividers inside panels are tonal or white 6-12 %, never bright.

### A.5. Iconography, buttons, motion

- **Icons [EST 02/01]:** monoline outline icons, about 1.5-2 px stroke at 20-24 px, rounded joins, white
  or 70 % white. Examples: bell, download, add-friend, gear, cart, speech bubble, search, ▾ chevrons.
  Game icons in strips are full-colour emblems (do not copy them; make your own).
  Badges are a small red pill with white numerals.
- **Primary button:** fill `#0074e0`, hover `#148eff` (S2), pressed darker (`#005aad`), radius 4.
  Text is white, bold, uppercase for PLAY/INSTALL/UPDATE.
  The PLAY button's split gear segment shares the fill with a 1 px dark divider.
  In the 2021 build, a download/update shows as a progress bar replacing or under the button.
- **Secondary / grey button:** translucent blue-grey (`rgba(93,113,152,.4)`, hover .6) or flat grey
  (#393941 to #4c485f) with white text. Example: "Chats and Groups", "Shop now".
- **Tertiary:** transparent, with a 5 % white hover fill.
- **Disabled:** primary turns a darker blue (`#00599e` S3 / `#003f7a`) with 48-50 % white text.
  Inputs show a white 10 % border when disabled (S3).
- **Focus:** a 2 px dual ring, white outer and near-black inner (S3).
- **Motion (S2):**
  - Durations: fast 100 ms, medium 200 ms, slow 300 ms.
  - Easings: ease-out `cubic-bezier(0,0,.2,1)`, ease-in `cubic-bezier(.8,0,1,1)`, in-out `cubic-bezier(.5,0,.5,1)`.
  - Transitions affect colour, border-colour and background only, at 200 ms ease-out.
  - The carousel auto-advances with a pause control (02).
  - Expect subtle hover lightening on cards and icons, not scale or bounce. [EST]

### A.6. Caveats

- No public full-resolution screenshot of the 2025 game page (with Play) was found. Game-page layout
  details come from the 2021 2.0 shots (02). The 2025 hero shot (01) confirms that the top bar,
  Favorites strip, left filter rail, grid and social panel keep the same structure with refreshed
  type (sentence-case labels, HOME tab added).
- Pixel sizes assume screenshot 02 is about 1:1 (window about 1805×1055 px).
