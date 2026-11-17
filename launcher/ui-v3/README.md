# Bronzebeard launcher UI v3: Battle.net style

This is the third design of the launcher UI. It replaces `launcher/ui` ("Runeforged Stone") and `launcher/ui-v2` ("Forgelight").

The owner rejected v2: "so AI generated and the font is so bad — check the Blizzard launcher online and do the same style and font". v3 therefore follows the visual language of Blizzard's own Battle.net desktop app. It copies the layout grid, palette, type roles, button shapes and motion, and uses no Blizzard assets.

Research, sources, sampled colours and the font decision are in **`DESIGN-RESEARCH.md`**. Asset licences are in **`ASSETS.md`**.

The stack is the same as v2: SvelteKit with adapter-static, Svelte 5 runes, a strict CSP, and a realistic in-browser mock engine.

## Run

```bash
cd launcher/ui-v3
npm ci
npm run dev        # http://127.0.0.1:1422 (mock engine)
npm run dev:tauri  # http://127.0.0.1:1422 (real engine; what `tauri dev` loads)
npm run check      # svelte-check, fails on warnings
npm run build      # REAL engine → build/ (embedded by src-tauri); strips static/client-art and fails if any client art is left
npm run build:mock # mock engine → build/ (for shots / axe / perf)
npm run shots      # Playwright screenshots → screenshots/ (needs build:mock; preview on :4322)
npm run axe        # axe-core WCAG 2.x A/AA check (needs build:mock, or BASE=http://127.0.0.1:1422)
node scripts/pack-art.mjs     # copy the launcher's share of the private asset pack into static/client-art (gitignored)
node scripts/shop-snapshot.mjs   # refresh src/lib/engine/mock-shop-live.json from bb-api (read-only GETs): the live category tree + every offer
node scripts/pack-shop-art.mjs   # dev only: copy the snapshot's shop renders + icons from assets-private into static/client-art (gitignored)
node scripts/video-check.mjs  # hero loops: play / pause when hidden / resume / reduced motion (mock dev server)
node scripts/app-drive.mjs <step>  # drive the REAL app over WebView2 DevTools (start it with
                   # WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9333); used for P16.6 evidence
```

Dependencies are exact pins, and every one was released at least two weeks before 2026-11-11.
- The pins are the same as ui-v2.
- One addition: `lucide` 1.61.0 (ISC; line icons compiled into the bundle).

**Embedded (P16.6):** `src-tauri/tauri.conf.json` `frontendDist = ../ui-v3/build`, `devUrl = http://127.0.0.1:1422`, `build.rs UI_DIST`, `lib.rs DEV_PORT = 1422`.

**Colours (D-033):** the palette values in `src/app.css` `:root` belong to the owner's iteration; components use only tokens (`--primary`, `--on-primary`, `--accent`, `--accent-tint`, `--brand`, `--panel-game`, `--scrim`, `--avatar-*`, `--err-*`, …, all derived from the palette). `static/favicon.svg` mirrors `--brand` by value. Contrast report: `docs/evidence/P16.6-ui-v3-palette-contrast.txt`.

## What it looks like

- **Window.** Frameless, with flat `#15171e` surfaces and the window glyphs top-right.
- **Top bar.**
  - Left: the Bronzebeard mark (the "B" of the realm's own title lettering; vector fallback) + a chevron that opens the app menu (Settings, Tools & diagnostics, Check for updates, launcher update, Language, Support, Log out, Exit).
  - Back/forward buttons with history (Alt+←/→).
  - Uppercase tabs **HOME · NEWS · ARMORY · DATABASE · BRONZEBEARD** (the current-game tab; it shows ": PTR" on the test channel).
  - Right: a download mini-progress and the notifications bell.
- **Favorites strip.** Round badges (the title "B" on charcoal) for Bronzebeard Live and PTR. "+" opens the first-run wizard.
- **Home.**
  - A cinematic carousel: silent seamless hero loops cut from the client's own intro cinematics (poster first; paused when the window is hidden; reduced motion = poster only), the real realm title lettering, headline, body and the orange **Play Now** button.
  - Square arrows and a pause button.
  - Story cards that overlap the carousel and show its 9 s progress bar.
  - Below: Latest news, a development feed and the realm status.
- **Game page (BRONZEBEARD).**
  - A bronze-tinted panel with the Dun Morogh → Ironforge hero loop, the realm title lettering, realm and last-played chips, and View less/more.
  - The **Game version & account** card covers channel (Live/PTR), profile (Standard/Ultra-HD) and account.
  - A big blue **Play** button with a gear segment. The gear menu has verify, repair, launch options, clear WDB cache, show in Explorer, change location, version history/rollback and HD patches.
  - Progress, version and error lines appear under the button.
  - A title row with outlined shortcuts: Patch Notes, Add-ons, Characters, Screenshots, and "…" (Stats, Tools, Armory, Database, Website).
  - Featured news cards and the development feed.
- **Right social column.**
  - Your avatar, name and presence menu (presence, saved-account quick switch, log out), plus a pop-out.
  - Add friend, manage, and search.
  - Collapsible "Favorites / Friends - n/m" groups.
  - The **Discord community card** (D-028a: online/member counts + invite only).
  - "Chats and Groups" and a collapse button. Below 1200 px wide it collapses to an avatar strip.
- **Every other screen uses the same language:** Welcome/log-in, News, Patch Notes + version history, Armory, World Database, Screenshots, Stats, Account (characters with services, soft delete/restore, security, saved accounts), Add-ons (profiles, update all, conflicts), Settings (every key incl. QoL), Tools & Diagnostics, the first-run wizard, and all dialogs (error, repair, launch prompt, close prompt, launcher update, rollback, crash, uninstall), notifications and chat.

**Removed from v2:**
- serif and italic type;
- the gold ingot button, sparks and glows;
- the medallion logo and ornaments;
- the parallax backdrop and glass panels (the premium pass brought motion back only as the real cinematic hero loops);
- the status footer. Its items moved to the app menu, bell, Play line and Diagnostics.

## Engine interface: real engine, mock only in `--mode mock`

`src/lib/engine.ts` → `./engine/impl` → `$engine/facade` (launcher/engine-ts; `$engine` alias in svelte.config.js, `resolve.dedupe` in vite.config.js). `vite --mode mock` (`npm run dev`, `build:mock`) aliases `./engine/impl` to `engine/mock.ts`; the real bundle contains no mock data. `engine/types.ts` re-exports the facade types. Call table and real-vs-stub list: `../engine-ts/README.md`.

Stubbed server features show honest "not connected yet" states (`engine.connected`, `NOT_CONNECTED_TEXT`): launcher self-update (app menu line, Settings switch disabled, notification), WTF sync between PCs (Settings switch disabled), chat (drawer says so, input disabled; no fake conversation), maintenance schedule (notification line; the banner stays hidden while there is no schedule endpoint), screenshot gallery (page banner), Discord counts (card shows only when an invite is configured, counts only when known).

**Client art at runtime (D-032):** `src/lib/art.ts` uses `http://bbart.localhost/<name>.png` inside the app (the shell's cache, extracted on first run from the Standard profile; Tools & Diagnostics shows its state and can re-extract) and `/client-art/<name>.webp` in the browser (dev/mock). Images retry when the `client-art` event says the cache is ready.

**Mock controls:**
- `Ctrl+Shift+D`, or the "Mock" pill bottom-left.
- Deep links: `/?page=home|game|news|patchnotes|armory|database|screenshots|stats|account|addons|settings|diagnostics`, `&scenario=<state>`, `&dialog=<kind>`, `&wizard=<step>`, `&panel=notifications|chat`, `&social=collapsed`, `&hero=less`, `&slide=<n>`, `&maintenance=0`, `&freeze=1`, `&lang=en|de|fr|es|ru`, shop: `&shopview=`, `&cat=`, `&sku=`, `&shop=live|offline|lowfunds|locked|empty|disabled|public` (`live` = exactly the live store snapshot).
- Page shortcuts: `Ctrl+1…9`.

## Languages

English, Deutsch, Français, Español, Русский. `en.ts` is the source; a key missing in another language falls back to
English, and `npm run i18n` fails on any missing/extra key, placeholder mismatch or missing plural form (`--strict` also
on unused keys). The choice is the shell setting `language` (Settings → General, the title-bar menu or the first-run
wizard; applies at once). Until the player picks one (`languageSelected`), the OS/browser language is used when supported.
Server content (news, shop items, item / talent names, health-check lines from the shell) stays as sent.

## Structure

```
src/app.css, src/fonts.css   design tokens (orange on Battle.net charcoal), type roles (Montserrat/Roboto/Open Sans), buttons, inputs
src/lib/app.svelte.ts        app state: engine subscriptions, navigation + history, dialogs, toasts
src/lib/i18n/                t()/tn()/num()/dt(), en.ts (source dictionary) + de/fr/es/ru, engine-text.ts (engine-ts copy by code)
src/lib/components/          TitleBar, FavBar, SocialPanel, WindowControls, PlayButton, Logo, Icon (Lucide),
                             NewsCard, Modal, Popover, Dialogs, Drawers, Wizard, Welcome, Segmented, Switch, …
src/lib/pages/               Home, Game, News, PatchNotes, Armory, Database, Screenshots, Stats, Account,
                             Addons, Settings, Diagnostics
static/                      fonts (OFL), sfx (CC0); client-art/ (gitignored, client-origin, D-032; dev/mock only, stripped from `npm run build`)
scripts/                     shots.mjs (SHOTS_LANG=de,ru), i18n-check.mjs (npm run i18n), axe.mjs, perf.mjs, strip-client-art.mjs, app-drive.mjs, pack-art.mjs, video-check.mjs
```

## Security / CSP

The CSP is the same as v2:
- `default-src 'self'`, a hashed bootstrap script and `style-src 'self'`.
- One `style-src-attr` hash, for SvelteKit's route announcer.

Templates contain no remote URLs, no `{@html}` and no inline `style="…"`. Dynamic values use Svelte `style:` directives (CSSOM). Icons are compiled SVG nodes.

## Results (2026-11-11)

See the end of this file: the build, check, axe and screenshot results are appended after each verification run.

### Verification run (2026-11-11)

- `npm ci` (clean), `npm run check`: **0 errors, 0 warnings**; `npm run build`: clean (`build/`, single JS bundle).
- `npm run axe`: **0 violations** (none serious/critical) on Home, Game, Game while downloading, Settings, Welcome,
  Account, Add-ons and Diagnostics. Report: `screenshots/axe-report.json`.
- `npm run shots`: 45 states × 2 sizes = **90 PNGs** in `screenshots/` (`*-1280x800.png`, `*-1040x680.png`).
  If the auto-started preview drops on Windows, run `npx vite preview` yourself and use `BASE=http://127.0.0.1:4322 npm run shots`.
- Side-by-side review images (git-ignored, third-party UI) are in `screenshots/`:
  - `compare-home-vs-battlenet.png`
  - `compare-game-vs-battlenet.png`
  - `compare-game-vs-battlenet-2021-public.png`
  - `compare-v3-vs-v2.png`
- Static assets: img 2.2 MB, fonts 116 KB, sfx 61 KB.

## Premium pass (2026-11-12)

Owner brief: real assets and logos, no AI slop, no random fonts, beat the CoA launcher while keeping the Battle.net layout.

- **Typography (D-034):** Montserrat 600/700 (headings, nav caps, tracked caps labels), Roboto (body), Open Sans (buttons,
  chips, inputs, menus): the official WoW website faces, bundled (`src/fonts.css`, tokens `--f-head` / `--f-ui` / `--f-ctl`).
  Plus Jakarta Sans and Noto Sans are gone; every 800 weight is 700.
- **Logo:** the realm's own title lettering from the client (`realm-title-bronzebeard`) on Home, the game hero, welcome and
  wizard; its "B" (`realm-title-mark`) as the app mark top-left and on round favourites/presence badges. Fallback (public
  build / empty cache): an orange vector tile with a geometric "B" (`static/favicon.svg`) and a Montserrat wordmark.
- **Cinematic heroes:** `HeroVideo.svelte` plays the silent hero loops (asset pack, `video/bb-*-1280.webm`) poster-first,
  fades the video in once it really plays, pauses when the window is hidden, shows only the poster under reduced motion or
  `freeze=1`, and falls back loop → poster → still key art → ember surface. Home: 5 loops, one per slide; game page and
  welcome: Dun Morogh → Ironforge. `scripts/video-check.mjs` proves play / pause-on-hidden / resume / reduced-motion.
- **Real art everywhere:** zone paintings (Ironforge, Dun Morogh, Dun Kazad) and loading screens on news cards (repeated
  feed keys are rotated so no two cards share art, `distinctArt`), class-spec paintings as character-card banners and the
  armory sheet, class crest icons in list rows. Dev copies: `node scripts/pack-art.mjs` (list
  `launcher/tools/client-art-pack.list`); runtime additions for the shell: `launcher/IMPLEMENTATION-NOTES.md`
  "ui-v3 premium pass: runtime art set".
- **No slop:** no invented content in production code (the chat drawer's hard-coded friend, the armory placeholder and the
  "Ready to forge" pun are gone). Mock-only content (`--mode mock`) now mirrors the project's real news
  (`website/dist-feed/news.json`) and real work instead of invented lore ("Deepforge", "Runestones", "frost-forged" removed;
  real item/quest/NPC ids; player-style friend names instead of lore NPCs). Empty states for news and the development feed.
- **Fixes found by the passes:** Welcome version line overlapped "Can't log in?" at 1040×680; wizard lockup overlapped the
  step heading; WebView2 drew a box behind the title (backdrop-filter on the welcome card, removed); axe issues on friends
  (name mismatch), screenshots tiles, armory/news selected rows (contrast), Markdown heading order, modal header landmark,
  boot spinner ARIA.

### Verification (2026-11-12)

- `npm run check`: 0 errors, 0 warnings. `npm run build`: clean; `strip-client-art: build/ contains no client art`
  (25 files, 0.7 MB; `.webm/.mp4` now also refused).
- `npm run axe` against the mock dev server (`BASE=http://127.0.0.1:1422`), now **19 states** (added news article, patch
  notes, armory, database, screenshots, stats, view-less, error dialog, notifications, chat, wizard): **0 violations**.
- `node scripts/video-check.mjs`: 7/7 PASS.
- Screenshots: 45 states × 1280×800 + 1040×680 = 90 PNGs; `NOART=1` adds `*-noart-*` (public-build look);
  `realapp-*.png` = the REAL shell (debug build, real engine on `dev:tauri`, portable home, real news + realm status from
  the API); side-by-sides `compare-home-vs-coa.png`, `compare-realapp-vs-coa.png`, `compare-home-vs-battlenet.png`,
  `compare-game-vs-battlenet.png` (owner's Battle.net names blurred). All gitignored.

## Shop (P20.16, 2026-11-12)

Contract: `docs/systems/P20-shop-spec.md` §11 (+ its "CHANGED (launcher)" notes) and §13.4/§13.5. Data path: UI →
`$engine/facade` shop functions → shell `src-tauri/src/shop.rs` → `crates/bb-api-client/src/shop.rs` → bb-api `/v1/shop/*`,
reusing the signed-in session (DPAPI). The mock (`src/lib/engine/mock-shop.ts`) mirrors that contract in the browser.

- **Top bar:** a **SHOP** tab between Armory and Database with a badge (unseen shop notices + items new since the last
  visit; screen-reader text says which), and the **balance widget** (client DP coin + balance; panel: Loyalty Points, orders on
  their way, spent this month, Buy points, history; TEST label in test mode).
- **Shop page** (`src/lib/pages/Shop.svelte`, components in `src/lib/components/shop/`): category rail with the client's
  VanityStore category icons; search with suggestions (ARIA combobox); cart; TEST MODE pill.
  - Home: rotating featured banner (pause, arrows, thumbnails; reduced motion = no rotation), Updates (deliveries, gifts,
    refunds, wishlist sales; "Mark all read"), On sale now with real end-time countdowns, New, category tiles.
  - Browse: owned/not owned, New, On sale, origin, DP price range, sort (featured, newest, price ↑↓, name), Load more.
  - Detail: preview from the player's client (collection art, else the captured store render, else the icon), price with sale
    end time, delivery / scope / origin, tooltip lines, bundle contents with owned lines struck through; Buy now, Add to cart,
    Send as a gift, wishlist heart. Owned items cannot be bought twice; every disabled action says why.
  - Checkout dialog: one confirmation, character picker (no realm step), gift with recipient + 140-character message,
    total and balance after; then the live order state and Undo while the API allows it (60 s).
  - Wishlist, Orders & history (orders with per-line delivery state, refund request, Donation Points ledger, point purchases),
    Buy points (packs with the live bonus tiers; the checkout opens in the system browser; **TEST PAYMENT** banner; a public
    build — `VITE_PUBLIC_BUILD=1` + shell feature `public-build` — shows "Payments are not available" for a mock provider).
  - Offline: the shell's cached catalog with a banner; buying off with the reason.
- **Keyboard / controller:** one tab stop per card grid, arrows move (↑↓ by row), Home/End, Enter opens, Esc goes back /
  closes; rail ↑↓; the confirm button takes the focus when the order can be confirmed. A gamepad (`src/lib/gamepad.ts`,
  standard mapping) drives the same paths: D-pad/stick = arrows, A = activate, B = Esc, LB/RB = tabs, Start = cart.
- **Toasts:** the shell polls `/v1/shop/notices` (60 s visible, 15 min hidden/tray), puts a dot on the tray icon and shows a
  Windows notification once per delivered / gift / refund / sale notice; the open UI also shows an in-app toast.

Mock deep links: `?page=shop&shopview=browse|detail|wishlist|orders|points`, `&cat=<slug>`, `&q=<text>`, `&sale=1`,
`&sku=<sku>` (detail), `&checkout=buy|cart|gift`, `&shop=offline|lowfunds|locked|empty|disabled|public`.

Checks: `npm run build:mock && node scripts/shop-test.mjs` (15 flows: catalog, suggestions, buy + charged once + delivered,
owned refused, delivery badge + toast + mark read, gift (own character refused, unknown name), Undo, wishlist, preview in game, not enough points, offline,
keyboard-only purchase, test payment followed to the credit, public build, no page errors) and `node scripts/axe.mjs` (now 34
states incl. 15 shop states). Both run in `launcher/ci.ps1`. Screenshots: `node scripts/shots.mjs shop-` (31 states × 2 sizes).

**Product art (owner review of the web shop, 2026-11-13: "only icons … feels random").** No card or detail shows a lone
icon in an empty box: `src/lib/components/shop/ProductArt.svelte` layers, best first, (1) the offer's own render
(`assets-private/shop-renders/<sku>/{card,hero}.webp`, made by another agent; slot `shoprender-<sku>-card|hero`) or a captured
store render of the same mount, (2) the store's own category render (transparent sidebar art) on a per-category tint
(frost mounts, fel pets, arcane toys, blood appearances, gold convenience/tokens, sky services, ember bundles), (3) without any
web art the category's client key art with the item icon large. The item icon stays as a quality-ringed chip; a rarity bar
runs along the bottom. Cards are 208 px+ wide with 168 px art; the detail page has a 440 px art panel; the featured banner
uses the same art over the sale's event art (Winter Veil / Hallow's End / Pilgrim's Bounty captures) or the store banner.
Web art and renders reach the app only through the launcher-art sub-feed (D-036). `model.glb` (3D) is not delivered yet: the
sub-feed carries only `.png`/`.webm` and the launcher has no 3D viewer; the detail art panel is the slot it would replace.
Before/after: `screenshots/before/shop-*.png` (first pass) vs `screenshots/shop-*.png` (gitignored).
