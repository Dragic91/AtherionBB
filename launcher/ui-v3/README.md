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
npm run check      # svelte-check, fails on warnings
npm run build      # static site → build/ (load this from Tauri)
npm run shots      # Playwright screenshots → screenshots/ (needs a build; preview on :4322)
npm run axe        # axe-core WCAG 2.x A/AA check (needs a build)
```

Dependencies are exact pins, and every one was released at least two weeks before 2026-11-11.
- The pins are the same as ui-v2.
- One addition: `lucide` 1.61.0 (ISC; line icons compiled into the bundle).

**Wiring into Tauri (lead):** point `build.frontendDist` to `../ui-v3/build` and `devUrl` to `http://127.0.0.1:1422`. Port 1422 means it can run beside v1 (1420) and v2 (1421).

## What it looks like

- **Window.** Frameless, with flat `#15171e` surfaces and the window glyphs top-right.
- **Top bar.**
  - Left: the Bronzebeard mark + a chevron that opens the app menu (Settings, Tools & diagnostics, Check for updates, launcher update, Language, Support, Log out, Exit).
  - Back/forward buttons with history (Alt+←/→).
  - Uppercase tabs **HOME · NEWS · ARMORY · DATABASE · BRONZEBEARD** (the current-game tab; it shows ": PTR" on the test channel).
  - Right: a download mini-progress and the notifications bell.
- **Favorites strip.** Round icons for Bronzebeard Live and PTR. "+" opens the first-run wizard.
- **Home.**
  - A key-art carousel with the wordmark, headline, body and a blue **Play Now** button.
  - Square arrows and a pause button.
  - Story cards that overlap the carousel and show its 9 s progress bar.
  - Below: Latest news, a development feed and the realm status.
- **Game page (BRONZEBEARD).**
  - A bronze-tinted panel with the key art, the logo, realm and last-played chips, and View less/more.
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
- the parallax/video backdrop and glass panels;
- the status footer. Its items moved to the app menu, bell, Play line and Diagnostics.

## Engine interface: swapping the mock is one line

The engine contract is unchanged from ui-v2. `src/lib/engine.ts`, `engine/types.ts`, `engine/mock.ts` and `engine/mock-data.ts` are copied verbatim, so the real engine (being moved to a shared module) swaps in the same way:

```ts
export * from "./engine/mock";   // ← today
export * from "./engine/types";
// real bridge: export * from "<shared engine module>";  (same names/signatures, IS_MOCK = false)
```

See `../ui-v2/README.md` § "Engine interface" for the full call table per feature. ui-v3 calls the same functions.

**Mock controls:**
- `Ctrl+Shift+D`, or the "Mock" pill bottom-left.
- Deep links: `/?page=home|game|news|patchnotes|armory|database|screenshots|stats|account|addons|settings|diagnostics`, `&scenario=<state>`, `&dialog=<kind>`, `&wizard=<step>`, `&panel=notifications|chat`, `&social=collapsed`, `&hero=less`, `&slide=<n>`, `&maintenance=0`, `&freeze=1`.
- Page shortcuts: `Ctrl+1…9`.

## Structure

```
src/app.css, src/fonts.css   design tokens (Battle.net-sampled palette), type roles, buttons, inputs
src/lib/app.svelte.ts        app state: engine subscriptions, navigation + history, dialogs, toasts
src/lib/components/          TitleBar, FavBar, SocialPanel, WindowControls, PlayButton, Logo, Icon (Lucide),
                             NewsCard, Modal, Popover, Dialogs, Drawers, Wizard, Welcome, Segmented, Switch, …
src/lib/pages/               Home, Game, News, PatchNotes, Armory, Database, Screenshots, Stats, Account,
                             Addons, Settings, Diagnostics
static/                      fonts (OFL), sfx (CC0); client-art/ (gitignored, client-origin, D-032)
scripts/                     shots.mjs, axe.mjs, perf.mjs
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
