# Bronzebeard launcher UI v2: “Forgelight”

This is a new design of the launcher UI that replaces “Runeforged Stone” (`launcher/ui`). It uses SvelteKit with
adapter-static, so Tauri loads it exactly like `ui`. It runs fully interactive in a browser against a realistic mock
engine.

The design combines two references:
- From the **CoA launcher**: cinematic full-bleed art and an ornate logo.
- From the **Esteria/Kalibros launcher**: a Battle.net-style layout. The left game rail holds the realm status, a
  channel picker and the Play button. The centre has a story carousel, news and a development feed. A collapsible
  social column sits on the right.

Bronzebeard’s own identity on top of that: snow peaks, forges, bronze and gold, runes.

## Run

```bash
cd launcher/ui-v2
npm ci
npm run dev        # http://127.0.0.1:1421, opens the browser (MOCK engine, --mode mock)
npm run dev:tauri  # same port, REAL engine (what tauri.conf.json beforeDevCommand starts)
npm run check      # svelte-check, fails on warnings (type-checks against the real facade)
npm run build      # static site → build/, REAL engine (embedded by src-tauri)
npm run build:mock # static site with the mock, for shots / axe / perf (rebuild with `build` before cargo)
npm run shots      # Playwright screenshots → screenshots/ (needs build:mock)
npm run axe        # axe-core WCAG 2.1 AA + best-practice check (needs build:mock)
npm run perf       # FCP/LCP/bytes probe → screenshots/perf-report.json (needs build:mock)
```

Versions are exact pins, and every one was released at least two weeks before 2026-11-11. They match `launcher/ui`,
plus `@playwright/test` 1.64.1 and `@axe-core/playwright` 4.14.0.

**Wired into Tauri (2026-11-11):** `src-tauri/tauri.conf.json` `frontendDist = ../ui-v2/build`, `devUrl =
http://127.0.0.1:1421`, `build.rs UI_DIST`, `lib.rs DEV_PORT`. The app CSP equals the build meta CSP (route-announcer
style hash, `media-src self`).

**Mock controls in the browser (mock mode only):**
- `Ctrl+Shift+D`, or the small “Mock” pill bottom-left, jumps to any engine state.
- Deep links also work, e.g.
  `/?page=home&scenario=downloading`, `&dialog=repair`, `&wizard=3`, `&panel=notifications`,
  `&social=collapsed`, `&freeze=1` (stops timers, used for screenshots).
- Scenarios: `noprofile checking update downloading paused verifying applying ready launching playing error repair
  blocked-login blocked-launcher realm-offline signed-out`.
- Page shortcuts: `Ctrl+1…9`.

## Engine interface

The UI imports **only** `src/lib/engine.ts` → `./engine/impl` → `$engine/facade` (`launcher/engine-ts/src/facade`,
the real engine). `vite --mode mock` aliases `./engine/impl` to `./engine/mock.ts`. Types live in the facade
(`src/lib/engine/types.ts` re-exports them). What is real and what is a P16.5 / P16.6 stub: `launcher/engine-ts/README.md`.
Pages whose data needs the server API show a “Not connected yet” note (`engine.connected`, `NOT_CONNECTED_TEXT`).

Events go through `on(event, cb) → unlisten` and map to the Tauri events in §3.11 of `LAUNCHER.md`: `engine-state`,
`engine-progress`, `game-state`, `realm-status`, `launcher-update`, `notice`. Errors are thrown as
`{code, message, details?, step?}`.

### Calls by feature (the mock and the facade both implement them)

**§3.11 core**

| Feature (LAUNCHER.md) | UI place | Calls |
|---|---|---|
| Boot, settings §2.8 (all keys + QoL keys) | everywhere, Settings | `bootstrap`, `settingsGet`, `settingsSave` |
| Play state machine §2.6, update/pause/resume, progress | rail Play button, progress card, title-bar download ring, footer | `engineState`, `engineCheck`, `engineUpdate`, `enginePause`, `engineResume`, `play`, events `engine-state`, `engine-progress`, `game-state` |
| Verify / repair §2.9, foreign MPQs | Play ⚙ menu, Repair dialog, Tools | `engineVerify`, `engineRepair` |
| Profiles Standard/Ultra-HD §2.7, remember last profile | rail segmented, Settings → Game | `profileSwitch` (+ `settings.activeProfile`) |
| Channel Live/PTR, client pin / roll back §3.9 | rail “Game version”, Patch Notes → Version history, Rollback dialog | `channelSwitch`, `releasesGet`, `rollbackTo`, `unpinVersion` |
| First-run wizard §2.2 (auto-detect clients, folder validation, plan) | wizard (6 steps) | `wizardDetectClients`, `wizardProbeFolder`, `wizardPlan`, `profileCreate` |
| Clean uninstall (keeps game files unless asked) | Settings → Advanced, Uninstall dialog | `profileUninstall` |
| Add-ons §2.10: per profile, deps, conflicts, outdated, user add-ons | Add-ons | `componentsGet`, `componentsSet`, `userAddonsGet`, `addonUpdatesGet`, `addonsUpdateAll` |
| Add-on profiles (QoL) | Add-ons | `addonProfilesGet`, `addonProfileApply`, `addonProfileSave` |
| Login / session §2.3, offline mode | Welcome screen, Account | `authSession`, `authLogin`, `authRegister`, `authLogout`, `accountChangePassword` |
| Saved accounts, quick switch (QoL) | title-bar account menu, Welcome “Continue as”, Account → Saved accounts | `accountsSaved`, `accountSwitch`, `accountForget` |
| Realm status §2.4, dbcSet mismatch | rail, Home realm card, Welcome chip | `realmStatus`, event `realm-status` |
| Maintenance banner + restart countdown (QoL) | banner under the title bar, Home realm card, bell | `maintenanceGet` |
| News §2.5 (sanitised Markdown), carousel, patch notes, dev feed | Home, News, Patch Notes | `newsGet`, `carouselGet`, `patchNotesGet`, `devFeedGet` |
| Launcher self-update §2.11 with release notes | footer link, bell, Launcher-update dialog | `launcherCheck`, `launcherInstall`, `launcherReleaseNotes`, event `launcher-update` |
| Notifications bell | title bar | `noticesGet`, `noticesMarkRead`, event `notice` |
| Diagnostics §2.12: export preview, copy summary, error codes with fixes | Tools & Diagnostics, Error dialog, Crash dialog | `diagnosticsGet`, `diagnosticsExport`, `diagnosticsSummary`, `errorHelp`, `errorCodesGet` |
| Open folders (game, AddOns, WTF, Logs, Screenshots) | Tools, Play ⚙ menu, Add-ons, Screenshots | `openFolder(kind)` |
| Clear WDB cache | Play ⚙ menu, Tools | `clearWdbCache` |
| WTF backup / restore, sync between PCs | Settings → Settings backup | `wtfBackupsGet`, `wtfBackupCreate`, `wtfRestore` (+ `syncWtfBetweenPcs`) |
| External links (fixed table, https only) | footer Support, Markdown links, Discord card | `openExternal(key)` |
| Window controls, close / tray behaviour | title bar, Close prompt | `windowAction` (+ `closeBehavior`) |
| Tray menu (native; previewed in the UI) | Settings → Advanced | `trayMenu` |

**Kalibros-parity additions (P16.5 API)**

| Feature | UI place | Calls |
|---|---|---|
| Characters: search, filters, sort, card/list, services, soft delete/restore | Account → Characters | `charactersGet`, `characterService`, `characterDelete`, `characterRestore`, `deletedCharactersGet` |
| Stats (tiles, bars, sortable table) | Stats | `statsGet`, `charactersGet` |
| Armory / World Database | Armory, Database | `armorySearch`, `dbSearch` |
| Screenshots gallery: tags, notes, rename, post | Screenshots | `screenshotsGet`, `screenshotUpdate`, `screenshotPost` |
| Friends, presence, chat | right social column, chat drawer | `friendsGet`, `presenceSet`, `chatGet`, `chatSend` |
| Discord community card (D-028a: counts + invite only; hidden when the invite URL is empty; no Rich Presence, no widget) | social column | `discordGet`, `openExternal("discord")` |

**QoL settings keys handled by the engine** (`QolSettings` in `types.ts`):
- `startWithWindows`, `startMinimized`
- `closeBehavior` and `launchBehaviorAsked`. The first Play asks Minimize / Tray / Keep open / Close, and the choice is remembered.
- `limitWhilePlayingKbps`, `updateSchedule` (from/to), `backgroundDownloads`
- `windowMode`, `resolution` (written to Config.wtf on Play)
- `syncWtfBetweenPcs`, `autoUpdateAddons`, `returnToLauncherOnExit`, `fontScale`, `feedAutoDetect` (LAN/Tailscale)

## Structure

```
src/lib/engine.ts            the single binding point (see above)
src/lib/engine/types.ts      API types (§2.8 settings, §3.11 events, addendum types)
src/lib/engine/mock*.ts      mock engine + invented sample data
src/lib/app.svelte.ts        app state (Svelte 5 runes): engine subscriptions, navigation, dialogs, toasts
src/lib/components/          Backdrop (parallax world), Logo (SVG lockup), TitleBar, GameRail, PlayButton,
                             ProgressCard, SocialPanel, Drawers, Dialogs, Wizard, Welcome, Modal, Popover, …
src/lib/pages/               Home News PatchNotes Armory Database Screenshots Stats Account Addons Settings Diagnostics
static/                      fonts (OFL), img (WebP), video (WebM), sfx (CC0); see ASSETS.md
scripts/                     shots.mjs, axe.mjs, perf.mjs
```

## Security / CSP

The build emits a meta CSP: `default-src 'self'`, hashed bootstrap script, `style-src 'self'`. There is one
exception: `style-src-attr 'unsafe-hashes'` with a single hash, for SvelteKit’s own route-announcer inline style.

There are no remote URLs, no `{@html}` and no inline `style="…"` in templates. Dynamic styles go through the CSSOM.
News Markdown is parsed into tokens and rendered as text nodes, and only `https:` links are kept, which open
externally.

The Tauri `app.security.csp` should match this. Add `media-src 'self'` for the ember video, and the
`style-src-attr` hash above.

## Accessibility and motion

- Every control is reachable by keyboard, and focus rings are visible (gold).
- Popovers and modals trap focus and close with Esc. A skip link is provided.
- Segmented controls work with the arrow keys. Live regions announce progress and toasts.
- `prefers-reduced-motion` or Settings → Motion → Reduce stops particles, fog, the video, parallax and the
  Ken Burns drift. Everything else becomes a fade of 150 ms or less.
- Text scale and UI scale are user settings.
- The “Snowlight” light theme gives the panels a light frosted look.

## Results (2026-11-11)

- `npm ci && npm run build` and `npm run check`: clean (0 errors, 0 warnings).
- **axe:** 0 violations (serious or otherwise) on Home, Home while downloading, Settings, Welcome, Account, Add-ons
  and Tools. Report: `screenshots/axe-report.json`.
- **Perf** (production build, cache disabled, 1280×800):

  | Screen | FCP | LCP | First-load weight |
  |---|---|---|---|
  | Home | ≈ 150 ms (≈ 250 ms at 4× CPU throttle) | ≈ 1.0 s (≈ 1.5 s at 4×) | ≈ 0.9 MB |

  LCP is the hero photo’s 1.4 s cinematic fade-in, not the network. The first load breaks down as JS 103 KB gzipped
  (321 KB raw, single bundle), CSS 18 KB, fonts 131 KB, images 429 KB, ember video 211 KB. All static assets
  total 2.6 MB.
- **Screenshots:** `screenshots/*-1280x800.png` and `*-1040x680.png`, 33 states per size. Side-by-side comparisons
  are in `screenshots/compare-coa-vs-bronzebeard.png` and `compare-kalibros-vs-bronzebeard.png` (git-ignored: they
  contain third-party UI).
