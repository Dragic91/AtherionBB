# `launcher/engine-ts` — UI-agnostic engine bindings for every launcher UI

Framework-light TypeScript + Svelte stores (no components, no styling). Two entry points:

| Import | For | What |
|---|---|---|
| `$engine` (`src/index.ts`) | low level | one typed wrapper per shell command, the raw events as Svelte stores, the §2.6 Play state machine |
| `$engine/facade` (`src/facade/`) | **a UI** | one flat module of async functions + `on(event, cb)` with UI-shaped types (first written as ui-v2's mock interface, so a UI swaps mock ↔ real in one line). REAL for everything this PC can do; P16.5/P16.6 features are marked stubs (below) |

### Using it from a UI (SvelteKit)
```js
// svelte.config.js → kit
alias: { $engine: "../engine-ts/src" },
// vite.config.js
resolve: { dedupe: ["svelte", "@tauri-apps/api"] }, server: { fs: { allow: [".."] } },
```
```ts
import * as engine from "$engine/facade";
engine.on("engine-state", (s) => …);       // EngineState: play state, versions, progress, error
await engine.bootstrap();                    // starts the engine once (events + 2 s snapshot poll)
await engine.play();                         // §2.6 launch sequence
```
Low level, as `launcher/ui` does:
```ts
import { startEngine, playState, playAction, checkNow, engine, wizard, client } from "$engine";
const stop = await startEngine();          // once, at app start (events + 2 s snapshot poll)
$playState                                 // { id, label, fraction, detail, profile, error? }
await playAction($playState);              // what a Play-button click does in every state
```
`ui` keeps `$lib/engine` as a one-line re-export of `$engine`; `ui-v2/src/lib/engine/impl.ts` and **`ui-v3/src/lib/engine/impl.ts`**
(the embedded UI) re-export `$engine/facade` (and `vite --mode mock` swaps in their in-browser mocks).
Checks: `npm ci && npm run check` here (tsc strict); the consumers' svelte-check also type-checks these files.

Dependencies: `@tauri-apps/api` (core `invoke`, `event.listen`, `window`) and `svelte/store` (peer deps; this folder has
its own `node_modules` for tsc). Outside Tauri every command rejects with `{code: "no_tauri"}`; `startEngine()` is a no-op.

### Facade: real vs stub
| Real (shell → `bb-client`) | Real (P16.5: shell `account.rs` → `bb-api-client` → `server/api`) | Stub (honest "not connected yet") |
|---|---|---|
| bootstrap, settings (§2.8 + QoL keys, mapped both ways, only changed keys saved), Play + ask-once launch prompt (`launchBehaviorAsked`), update / pause / resume / repair / verify, progress, pre-download of a scheduled release (`EngineState.predownload`, `predownloadStart` / `predownloadPause`, setting `autoPredownload`), profiles + switch, channel Live/PTR, version history (`releases_list`) + roll back to any listed version (`rollback_to`) + unpin, components + addon sets, user addons, wizard (detect, probe, **plan** for a not-yet-created profile, create, second Ultra-HD profile after the first install), feed connect (URL + DPAPI device token + signature check), uninstall, WTF backup / restore, WDB cache, open folders, diagnostics (system, live checks, log tail, export, summary), error codes with fixes, start with Windows, bandwidth limit + live change + "while playing", update schedule + background downloads, tray menu preview, window controls / close behaviour, realm TCP probe (fallback), Discord invite (D-028a), **client art** (`clientArtStatus` / `clientArtExtract` + event `client-art`: D-032 runtime cache, never bundled) | `authSession` (null = signed out → sign-in screen; offline → stored session, `offline: true`), `authLogin` (DPAPI session, password never stored), `authLogout`, `accountsSaved` / `accountSwitch` / `accountForget` (one DPAPI session per account), `charactersGet`, `deletedCharactersGet`, `characterService`, `characterDelete`, `characterRestore`, `statsGet`, `armorySearch`, `dbSearch`, `newsGet`, `carouselGet` (news items, local art keys only), `devFeedGet`, `patchNotesGet` (API patch notes + feed release notes), `realmStatus` (API players / uptime / population; TCP probe fallback), `friendsGet` (in-game friend lists + online) | `authRegister`, `accountChangePassword` (website flows: captcha + email; codes `register_on_website` / `password_on_website`), screenshots gallery + posting, chat, `presenceSet`, maintenance schedule (no API endpoint), Discord counts, launcher self-update (P16.6), WTF sync between PCs |

`connected`: `accounts`, `realmApi`, `news`, `armory` = true; `social`, `launcherUpdate`, `wtfSync` = false. Stub
lists are empty and stub actions reject with `{code: "not_connected", message}`; `NOT_CONNECTED_TEXT[feature]` is the
sentence to show. When the account server is unreachable its lists come back empty too (the UI's "Play offline" path
keeps working). Nothing invents data. Account errors carry `{code, message, status?, retryAfter?, field?}`:
`login_required` (401: the session was cleared), `invalid_credentials`, `rate_limited` (+ `retryAfter` s), `locked`,
`api_unreachable`, `no_api`, plus the character-service codes (`character_online`, `already_pending`, …).

## Files
| File | What |
|---|---|
| `facade/index.ts` | the UI surface described above (`IS_MOCK = false`; `mockControl` / `scenarios` / `simulateGameExit` are no-ops) |
| `facade/types.ts` | UI types (`EngineState`, `FullSettings`, `InstallPlan`, …, `Connected`, `NOT_CONNECTED`) |
| `types.ts` | Every payload shape: `Settings`, `Bootstrap`, `ReleaseInfo`, `Progress`, `EngineSnapshot`, `CheckResult`, `VerifyReport`, `FolderReport`, `ForeignReport`, `GameExit`, events, P16.5 shapes |
| `api.ts` | One typed wrapper per shell command, grouped: `app`, `feed`, `wizard`, `engine`, `addons`, `client`, `diagnostics`, `realm`, `account` (P16.5). Rejections are `CommandError {code, message, status?, retryAfter?, field?}` (`asError()` normalises) |
| `stores.ts` | `bootstrapInfo`, `settings`, `snapshot`, `progress`, `lastResult`, `lastError`, `lastExit`, `notices`, `activeProfile`; `startEngine()`, `refresh()`, `saveSettings(patch)` |
| `play.ts` | Play-button state machine (§2.6) as a derived store `playState` + `playAction()`, `checkNow()`, `check` store, `fmtBytes()` |

## Commands (shell → `api.ts`)
| Group | Call | Notes |
|---|---|---|
| app | `bootstrap()`, `settingsGet()`, `settingsSave(patch)` | settings are sanitised in Rust; the result is what was stored |
| app | `openExternal(key)` | fixed https table, plus `"discord-invite"` (D-028a, configured in the installer's `feed.json`, `bootstrap().links.discordInvite`, hide when `null`) |
| app | `openFolder(kind, profile?)` | `profile`, `addons`, `screenshots`, `wtf`, `logs`, `wtf-backups` |
| app | `autostartSet(enabled, minimized)`, `autostartGet()`, `systemInfo()` | HKCU Run key, `--minimized` starts hidden in the tray |
| app | `quit()` | `app_quit`: exit for real (app menu Exit, close prompt Quit) whatever `closeBehavior` says; saves the window geometry |
| engine | `predownloadStart(profile?)`, `predownloadPause()` | pre-download of the channel's scheduled release (LAUNCHER.md §3.13): own slot (Play stays available), events `predownload-progress` / `predownload-state`, status in `check().scheduled` and `state().predownload`; never applied before `goLive` |
| feed | `tokenSet(token)`, `tokenClear()`, `status()` | device token stored with DPAPI (never in settings); `status()` fetches + verifies the channel manifest |
| wizard | `detectClients()`, `probeFolder(path, "new"\|"in-place"\|"source")` | folder rules of §2.2 step 4 (drive root, user/system dirs, OneDrive, network, junctions, length, contents, write + hard-link probe, baseline/CoA refusal) |
| wizard | `createProfile(profile, path, mode, source?)` | `adopt` = seed read-only from `source` (files are COPIED, never hard-linked to the source, D-030; 0 bytes download for unchanged files), `in-place`, `full`; starts an `install` op |
| wizard | `removeProfile(profile, removeFiles, removeUserData)` | clean uninstall keeps WTF/Screenshots/AddOns unless asked |
| engine | `state()` | `EngineSnapshot`: op, progress, game, lastExit, resumable, bandwidth, profiles (installed version, running) |
| engine | `check(profile?, "update"\|"repair")` | plan only: needsUpdate, files, download bytes, **space needed vs free** (disk-space check before download) |
| engine | `update()`, `repair(profile?, {restoreToggles, restoreUserEditable})`, `pause()`, `resume()` | background op; progress via `engine-progress`; resume re-uses finished objects and `.part` files |
| engine | `setBandwidth(kbps)` | live limit for the running download; settings `bandwidthLimitKbps` / `bandwidthLimitWhilePlayingKbps` apply automatically |
| engine | `verify()` | full hash check + foreign MPQ scan, saved as `last-verify.json` |
| engine | `rollbackPrevious()`, `unpin()` | pin `previousVersion` and install it / follow the channel again |
| addons | `setComponents(ids)`, `applySet(name)`, `userAddons()` | components = addons inside the signed manifest; `settings.addonSets` = named sets ("addon profiles") |
| client | `play(profile?, behavior?)` | full Play sequence (`behavior` = one-off launchBehavior from the first-Play prompt); refuses double launch; applies `launchBehavior`; watches the process; `returnOnGameExit` restores the window |
| client | `clearCache()`, `foreignScan()`, `foreignDisable(path)` | WDB cache; foreign `Data\*.MPQ` with `DBFilesClient\` flagged |
| client | `wtfBackup()`, `wtfBackups()`, `wtfRestore(name)` | local zip archives of `WTF\` (keybinds, macros, layouts, SavedVariables) |
| diagnostics | `preview()`, `export()`, `summary()` | redacted zip on the Desktop; nothing uploaded |
| realm | `status()` | TCP probe of 3724/8085 (fallback when `account.realmStatus()` fails) |
| account | `login(account, password, remember)`, `session()`, `logout()`, `refresh()` | P16.5 API (`apiUrl` setting); session + feed token in DPAPI `session.bin`; `session()` refreshes / rotates the feed token when < 3 days are left; 401 anywhere → `login_required` and the session is cleared |
| account | `saved()`, `switchTo(name)`, `forget(name)` | saved accounts = `sessions\<NAME>.bin` (DPAPI) for quick switch |
| account | `characters()`, `charactersDeleted()`, `characterService(guid, service)`, `characterDelete(guid, confirmName)`, `characterRestore(guid)`, `stats()`, `friends()`, `feedChannels()` | bearer calls |
| clientArt | `status()`, `extract()` | D-032 art cache in `%LOCALAPPDATA%\Bronzebeard\Launcher\client-art` (extracted from the Standard profile with mpqcli; PNGs served as `http://bbart.localhost/<name>.png`); event `client-art` when an extraction ends |
| account | `armorySearchCharacters(q)`, `armorySearchGuilds(q)`, `armoryCharacter(name)`, `dbSearch(kind, q, page)`, `content(kind)`, `realmStatus()` | public reads (rate limits: searches 30/min, reads 120/min per IP) |
| app | `trayMenu()` | labels of the native tray menu (Play, Profile ▸ Standard / Ultra-HD, Pause / resume updates, Check, Open launcher, Quit) |
| wizard | `plan(path, mode, source?, profile?)` | Review step for a profile that does not exist yet (read-only; seed files are always copied, D-030) |
| engine | `releases(limit?)`, `rollbackTo(version)` | version history (channel release + `previousVersion` chain, signature-checked) and pin + install any of them |
| diagnostics | `logTail(lines?)` | newest launcher log lines (redacted at write time) |

## Events
| Event | Payload | Store |
|---|---|---|
| `engine-progress` | `Progress` (phase, bytes, files, rate, ETA, current) every 200 ms | `progress` |
| `engine-state` | `{event: started\|finished\|failed, kind, profile, result?/error?}` | `lastResult`, `lastError` |
| `game-state` | `{state: running, pid}` / `{state: exited, exit: GameExit}` | `lastExit` (+ snapshot) |
| `notice` | `update-available`, `update-scheduled`, `crash`, `play-failed`, `check` | `notices` |
| `settings-changed` | `Settings` (tray profile switch) | `settings` |
| `close-requested` | none: close button / Alt+F4 while `closeBehavior = ask` (the window stays; the UI shows its prompt) | facade `on("close-requested")` |
| `client-art` | `ClientArtStatus` (ready, files, missing, error, source) | facade `on("client-art")` |

## Settings keys added in P16.4 (QoL)
`closeBehavior` (ask | close | minimize | tray: the window close button), `fontScale`, `backgroundDownloads` (the scheduler may download, else it only notifies), `launchBehaviorAsked` (first Play asks minimise/tray/keep-open — the UI shows the question and stores
the answer in `launchBehavior`), `returnOnGameExit`, `bandwidthLimitWhilePlayingKbps`,
`updateWindow {enabled, startHour, endHour}` (scheduled background updates, local time, wraps
midnight), `startWithWindows`, `startMinimized`, `launchWindowMode`
(`default|windowed|fullscreen|windowed-fullscreen` → `gxWindow`/`gxMaximize`), `launchResolution`
(`WxH` → `gxResolution`), `addonSets`. `feedUrl` also accepts `http://` on loopback / private LAN /
tailnet addresses (owner LAN feed before TLS). P16.5: `apiUrl` (account server, default `http://127.0.0.1:8095`, same rule, `""` = none).

## Error codes worth a plain-language message
`no_feed`, `no_profile`, `login_required` (feed token or account session missing/revoked: sign in again), `feed_unreachable`,
`feed_busy`, `no_release`, `signature_*`/`bad_signature`, `rollback_refused`, `disk_space`,
`game_running`, `busy`, `repair_needed`, `graphics_twins`, `launcher_update_required`,
`folder_rejected` (details = folder problems), `offline` (download needed while offline).

## P20.16 shop (real: shell `shop.rs` → `bb-api-client::shop` → bb-api `/v1/shop/*`)
Shapes: `facade/shop-types.ts` (= the API JSON, `docs/systems/P20-shop-spec.md` §11 "CHANGED (launcher): response shapes";
passed through unchanged). Rules the UI shows: `facade/shop-logic.ts` (pure, `test/shop-logic.test.ts`): `newIdemKey`,
`countdown`, `offerBadges`, `buyState` (+ the reason in words), `lockedText`, `cartTotal`, `ORDER_STATE` / `LINE_STATE`,
`SHOP_ERRORS` / `shopErrorText`, `noticeText`, `wishlistOnSale`, `shopBadge`, `cleanQuery`, `giftNameOk`, `fmtDp`, `fmtMoney`.

| Facade | Shell command | Notes |
|---|---|---|
| `shopConfig()` | `shop_config` | + `mockCheckoutAllowed` (false in a `public-build` shell) |
| `shopCatalog(q)` | `shop_catalog` | bearer when signed in (owned / wishlisted); cached per query, `offline: true` + `cachedAt` when unreachable |
| `shopOffer(sku)`, `shopSuggest(q)`, `shopPacks()` | `shop_offer`, `shop_suggest`, `shop_packs` | public |
| `shopWallet()`, `shopLedger(p)` | `shop_wallet`, `shop_ledger` | bearer (401 → session cleared, `login_required`) |
| `shopOrderCreate(o)`, `shopOrders(p)`, `shopOrder(id)`, `shopOrderCancel(id)`, `shopRefundRequest(id, reason, lines?)` | `shop_order_create`, … | `o.idemKey` = one UUIDv4 per attempt (retry = same order) |
| `shopWishlist()`, `shopWishlistSet(sku, on, notifySale)` | `shop_wishlist`, `shop_wishlist_put/delete` | |
| `shopNotices()`, `shopNoticesSeen(ids?)`, `shopNoticesPoll()` | `shop_notices`, `shop_notices_seen`, `shop_notices_poll` | badge; the poll wakes the shell's background task |
| `shopCheckout(pack, idemKey)`, `shopPayments(p)`, `shopPayment(id)` | `shop_checkout`, … | the shell opens the checkout URL in the system browser (https or the API origin only) |
| `shopArtEnsure(icons, art)` | `shop_art_ensure` | extracts the shown offers' icons / collection art from the player's client (D-032); event `client-art` when done |

Event `shop-notices` (`ShopNotices`): every background poll (60 s visible, 15 min hidden / tray). `connected.shop` = true.
`mockShop` is a no-op here (ui-v3's mock has the scenarios).
`facade/shop-normalize.ts` maps bb-api's f9e6aac JSON (and the launcher-note names it later added) onto these shapes
(`test/shop-normalize.test.ts`). Also: `shopOrderResend(id)` (`shop_order_resend`), `shopPreviewInGame(sku)` (`shop_preview`).
