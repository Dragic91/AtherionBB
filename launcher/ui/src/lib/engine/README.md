# `$lib/engine` — UI bindings for the launcher engine

Framework-light TypeScript + Svelte stores (no components, no styling). Any Bronzebeard UI
(`launcher/ui`, `launcher/ui-v2`) imports it unchanged:

```ts
import { startEngine, playState, playAction, checkNow, engine, wizard, client } from "$lib/engine";
const stop = await startEngine();          // once, at app start (events + 2 s snapshot poll)
$playState                                 // { id, label, fraction, detail, profile, error? }
await playAction($playState);              // what a Play-button click does in every state
```

Dependencies: `@tauri-apps/api` (core `invoke`, `event.listen`) and `svelte/store`. Outside
Tauri every command rejects with `{code: "no_tauri"}`; `startEngine()` is a no-op.

## Files
| File | What |
|---|---|
| `types.ts` | Every payload shape: `Settings`, `Bootstrap`, `ReleaseInfo`, `Progress`, `EngineSnapshot`, `CheckResult`, `VerifyReport`, `FolderReport`, `ForeignReport`, `GameExit`, events, P16.5 shapes |
| `api.ts` | One typed wrapper per shell command, grouped: `app`, `feed`, `wizard`, `engine`, `addons`, `client`, `diagnostics`, `realm`. Rejections are `CommandError {code, message}` (`asError()` normalises) |
| `stores.ts` | `bootstrapInfo`, `settings`, `snapshot`, `progress`, `lastResult`, `lastError`, `lastExit`, `notices`, `activeProfile`; `startEngine()`, `refresh()`, `saveSettings(patch)` |
| `play.ts` | Play-button state machine (§2.6) as a derived store `playState` + `playAction()`, `checkNow()`, `check` store, `fmtBytes()` |
| `stubs.ts` | P16.5 server-API features (login, saved accounts, characters, news, notifications bell, realm API) — reject with `not_implemented`, TODOs inside |

## Commands (shell → `api.ts`)
| Group | Call | Notes |
|---|---|---|
| app | `bootstrap()`, `settingsGet()`, `settingsSave(patch)` | settings are sanitised in Rust; the result is what was stored |
| app | `openExternal(key)` | fixed https table, plus `"discord-invite"` (D-028a, configured in the installer's `feed.json`, `bootstrap().links.discordInvite`, hide when `null`) |
| app | `openFolder(kind, profile?)` | `profile`, `addons`, `screenshots`, `wtf`, `logs`, `wtf-backups` |
| app | `autostartSet(enabled, minimized)`, `autostartGet()`, `systemInfo()` | HKCU Run key, `--minimized` starts hidden in the tray |
| feed | `tokenSet(token)`, `tokenClear()`, `status()` | device token stored with DPAPI (never in settings); `status()` fetches + verifies the channel manifest |
| wizard | `detectClients()`, `probeFolder(path, "new"\|"in-place"\|"source")` | folder rules of §2.2 step 4 (drive root, user/system dirs, OneDrive, network, junctions, length, contents, write + hard-link probe, baseline/CoA refusal) |
| wizard | `createProfile(profile, path, mode, source?)` | `adopt` = seed read-only from `source` (hard links, 0 bytes download for unchanged files), `in-place`, `full`; starts an `install` op |
| wizard | `removeProfile(profile, removeFiles, removeUserData)` | clean uninstall keeps WTF/Screenshots/AddOns unless asked |
| engine | `state()` | `EngineSnapshot`: op, progress, game, lastExit, resumable, bandwidth, profiles (installed version, running) |
| engine | `check(profile?, "update"\|"repair")` | plan only: needsUpdate, files, download bytes, **space needed vs free** (disk-space check before download) |
| engine | `update()`, `repair()`, `pause()`, `resume()` | background op; progress via `engine-progress`; resume re-uses finished objects and `.part` files |
| engine | `setBandwidth(kbps)` | live limit for the running download; settings `bandwidthLimitKbps` / `bandwidthLimitWhilePlayingKbps` apply automatically |
| engine | `verify()` | full hash check + foreign MPQ scan, saved as `last-verify.json` |
| engine | `rollbackPrevious()`, `unpin()` | pin `previousVersion` and install it / follow the channel again |
| addons | `setComponents(ids)`, `applySet(name)`, `userAddons()` | components = addons inside the signed manifest; `settings.addonSets` = named sets ("addon profiles") |
| client | `play(profile?)` | full Play sequence; refuses double launch; applies `launchBehavior`; watches the process; `returnOnGameExit` restores the window |
| client | `clearCache()`, `foreignScan()`, `foreignDisable(path)` | WDB cache; foreign `Data\*.MPQ` with `DBFilesClient\` flagged |
| client | `wtfBackup()`, `wtfBackups()`, `wtfRestore(name)` | local zip archives of `WTF\` (keybinds, macros, layouts, SavedVariables) |
| diagnostics | `preview()`, `export()`, `summary()` | redacted zip on the Desktop; nothing uploaded |
| realm | `status()` | TCP probe of 3724/8085 until the P16.5 API |

## Events
| Event | Payload | Store |
|---|---|---|
| `engine-progress` | `Progress` (phase, bytes, files, rate, ETA, current) every 200 ms | `progress` |
| `engine-state` | `{event: started\|finished\|failed, kind, profile, result?/error?}` | `lastResult`, `lastError` |
| `game-state` | `{state: running, pid}` / `{state: exited, exit: GameExit}` | `lastExit` (+ snapshot) |
| `notice` | `update-available`, `update-scheduled`, `crash`, `play-failed`, `check` | `notices` |

## Settings keys added in P16.4 (QoL)
`launchBehaviorAsked` (first Play asks minimise/tray/keep-open — the UI shows the question and stores
the answer in `launchBehavior`), `returnOnGameExit`, `bandwidthLimitWhilePlayingKbps`,
`updateWindow {enabled, startHour, endHour}` (scheduled background updates, local time, wraps
midnight), `startWithWindows`, `startMinimized`, `launchWindowMode`
(`default|windowed|fullscreen|windowed-fullscreen` → `gxWindow`/`gxMaximize`), `launchResolution`
(`WxH` → `gxResolution`), `addonSets`. `feedUrl` also accepts `http://` on loopback / private LAN /
tailnet addresses (owner LAN feed before TLS).

## Error codes worth a plain-language message
`no_feed`, `no_profile`, `login_required` (feed token missing/revoked), `feed_unreachable`,
`feed_busy`, `no_release`, `signature_*`/`bad_signature`, `rollback_refused`, `disk_space`,
`game_running`, `busy`, `repair_needed`, `graphics_twins`, `launcher_update_required`,
`folder_rejected` (details = folder problems), `offline` (download needed while offline).
