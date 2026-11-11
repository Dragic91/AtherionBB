# CoA Launcher v0.7.6 – Interoperability Analysis

Read-only study of the "Conquest of AzerothCore" Electron launcher (package `conquest-of-azerothcore-launcher` 0.7.6), done to specify behaviour for our own, independently written Bronzebeard launcher. Nothing here is copied code. Short quoted strings are there only so each claim can be found again.

**Locator convention:** `a.cjs` = `runtime/a.cjs` (main process, esbuild-bundled, not obfuscated). `b.cjs` = `runtime/b.cjs` (preload). `c.js` = `public/c.js` (renderer, javascript-obfuscator with `_0x` string tables). `cfg` = `launcher.config.json`. After each claim, the locator is a short string you can grep for.

**Confidence:** HIGH = read directly in non-obfuscated code. MED = inferred from code paths or UI strings. LOW = guessed from obfuscated or partial evidence.

---

## 1. Architecture

| Claim | Conf | Locator |
|---|---|---|
| Electron app with entry `runtime/a.cjs`. The only runtime dependency is `electron-updater@6.8.9`. node_modules holds only its own dependency tree (builder-util-runtime, js-yaml, semver, fs-extra, lazy-val, sax, debug, ms, lodash.*, tiny-typed-emitter). | HIGH | package.json `"main": "runtime/a.cjs"` |
| The main bundle is a set of small CommonJS modules: launch, settings, i18n tables (fr/es-ES/ru/zh-CN), fs-safety utils, addon storage, addon service, client updater, folder validation, cache clear, graphics toggle, account portal, realm/process helpers, launcher self-update, taskbar badge, then the app wiring. | HIGH | a.cjs `var z=(t,e)=>()=>` |
| Single frameless BrowserWindow, 1440x900 (min 1060x720), `contextIsolation`, `sandbox`, no nodeIntegration, preload `b.cjs`. Window-open, navigation and webview attach are all denied. | HIGH | a.cjs `frame:!1,backgroundColor:"#160e0d"` |
| The UI is served from a privileged custom scheme, `conquest://launcher/index.html`, which maps to `public/` with a path-traversal guard. | HIGH | a.cjs `an="conquest://launcher/index.html"` |
| Every IPC handler checks that the sender is the main window's main frame at that exact URL ("Untrusted launcher request"). Each returns an envelope `{ok:true,value}` or `{ok:false,error}`, and the preload turns `ok:false` into a thrown Error. | HIGH | a.cjs `function y(t,e){at.handle`; b.cjs `if(!t.ok)throw` |
| Single-instance lock. A second launch focuses the existing window. AppUserModelId is `com.conquestofazerothcore.launcher`. | HIGH | a.cjs `requestSingleInstanceLock` |
| The renderer uses no framework: plain JS with template-literal HTML strings, `innerHTML`, `data-action`/`data-page`/`data-setting` attributes and one global state object. CSP is strict (`script-src 'self'`; YouTube frames only). | HIGH | c.js no React/Vue; index.html `Content-Security-Policy` |
| When `window.launcher` is missing (browser preview), the renderer falls back to a localStorage mock (`conquest-preview-settings`) and has a fake download demo listing `Data/patch-A..D.MPQ`. Demo only, not real file names. | MED | c.js `conquest-preview-settings`, `DEMO · Downloading` |
| Database and Armory pages are separate sandboxed `WebContentsView`s (partitions `coa-database`/`coa-armory`) laid over the window at bounds the renderer sends. All permissions are denied, and off-origin links open in the system browser. | HIGH | a.cjs `Te.fromPartition(o)`, `coa-${t}` |
| The "Builder" page is a local talent-builder prototype that reads a static `public/builder/data/coa-data.js` (`window.COA_DATA`). | HIGH | index.html `builder/data/coa-data.js` |
| Bugtracker reads open GitHub issues from `api.github.com/repos/<repo>/issues` (cached 120 s, 15 s on forced refresh). Submitting POSTs to `bugtracker.submitUrl` if configured; otherwise it opens a prefilled `github.com/<repo>/issues/new`. | HIGH | a.cjs `X-GitHub-Api-Version`, `issues/new` |
| Windows taskbar overlay badge shows 0–2 pending notifications (`notification-badge-N.png`). There is an optional notification sound `assets/sounds/notification.mp3`. | HIGH | a.cjs `setOverlayIcon`; c.js `notification.mp3` |
| UI languages: en, fr, es-ES, ru, zh-CN. Main-process dialogs are translated through `translateNative`. | HIGH | a.cjs `["en","fr","es-ES","ru","zh-CN"]` |

### 1.1 Preload API → IPC channels (all `ipcRenderer.invoke` unless noted)

| Preload method | Channel | Main-side behaviour | Conf |
|---|---|---|---|
| bootstrap | `launcher:bootstrap` | Returns `{config, settings, client, version, clientProgress, launcherUpdate}` | HIGH |
| window(action) | `launcher:window` | minimize / maximize-toggle / close | HIGH |
| saveSettings(obj) | `launcher:settings` | Merges whitelisted keys, sanitizes, saves atomically, returns the settings | HIGH |
| chooseClient / chooseInstall | `launcher:choose-client` / `launcher:choose-install` | Same handler: folder picker, validation, saves installPath | HIGH |
| checkClient(repair) | `launcher:client-check` | Fetches the manifest and builds a plan → `{version, files, removed, bytes, needsUpdate, warnings}` | HIGH |
| updateClient(repair) | `launcher:client-update` | Full download/stage/apply; returns client info | HIGH |
| pauseClient | `launcher:client-pause` | Aborts the download (not during applying/finalizing) | HIGH |
| clearCache | `launcher:clear-cache` | Deletes `<client>/Cache` | HIGH |
| account | `launcher:account` | GET `/api/auth/session` (null on 401) | HIGH |
| discord | `launcher:discord` | GET `/api/community/discord` | HIGH |
| login(user, pass) | `launcher:login` | See section 4 | HIGH |
| register(u, email, pw, pw2, ack) | `launcher:register` | See section 4 | HIGH |
| accountOverview / accountCharacters | `launcher:account-overview` / `-characters` | GET `/api/account/overview`, `/api/account/characters` | HIGH |
| discordLinkStatus / discordLink / discordUnlink | `launcher:discord-link-status` / `-start` / `-unlink` | `/api/account/discord[...]`. Start opens the returned `authorizeUrl` (must be discord.com/oauth2/authorize) | HIGH |
| logout | `launcher:logout` | POST `/api/auth/logout`, deletes the session file | HIGH |
| checkLauncher / installLauncherUpdate | `launcher:launcher-check` / `launcher:launcher-install` | electron-updater check / quitAndInstall | HIGH |
| taskbarBadge(n) | `launcher:taskbar-badge` | Overlay icon | HIGH |
| clientInfo | `launcher:client-info` | `{installed, addonsReady, running, detectionError, path, error}` | HIGH |
| launch | `launcher:launch` | See section 5 | HIGH |
| openFolder / openAddonsFolder | `launcher:open-folder` / `launcher:open-addons-folder` | shell.openPath (creates Interface/AddOns if needed) | HIGH |
| external(key) | `launcher:external` | Opens `config.links[key]` in the browser (HTTPS only) | HIGH |
| databaseView(bounds) / reloadDatabase(page) | `launcher:database-view` / `-reload` | Show, position or reload the embedded views | HIGH |
| issues(force) / openIssue(n) / submitBug(obj) | `launcher:issues` / `launcher:open-issue` / `launcher:submit-bug` | GitHub bugtracker | HIGH |
| addons(rescan) / installAddon(id) / uninstallAddon(id, force) | `launcher:addons` / `launcher:addon-install` / `launcher:addon-uninstall` | Addon catalog (section 3.6) | HIGH |
| Events (main→renderer via `ipcRenderer.on`) | `launcher:client-progress`, `launcher:update-status`, `launcher:database-status`, `launcher:game-exit` | Progress/status objects `{phase, message, bytes?, totalBytes?, completed?, total?, version?, warnings?, percent?}` | HIGH |

### 1.2 Pages
- Nav `data-page` values: `home`, `news`, `store`, `builder`, `armory`, `bugtracker`, `database`, `addons`. `wiki` is an external-link action. (HIGH, index.html `data-page="home"`)
- Valid `startPage` settings are only `home` and `news`. (HIGH, a.cjs `["home","news"].includes(t.startPage)`)
- News is hard-coded in the renderer (`newsUrl` is empty in cfg). (MED, c.js `'category':'ANNOUNCEMENT'`)

---

## 2. Client install / update

### 2.1 Manifest (`manifestUrl` = `https://launcher-api.coa-development.org/downloads/client/latest.json`)
| Claim | Conf | Locator |
|---|---|---|
| Top-level fields read: `schema` (must equal 1), `version` (1–80 chars, `[a-zA-Z0-9._-]`), `files` (array, 1–100 000 entries), and optionally `minimumLauncherVersion` (strict `major.minor.patch`). Other fields are kept but ignored. | HIGH | a.cjs `t.schema!==1` |
| File entry: `{path, size, sha256}`. `path` uses forward slashes, is relative and at most 220 chars, has no backslash, `.`/`..`, Windows-reserved names, illegal chars or trailing dot/space. `size` is a safe non-negative integer. `sha256` is 64 lowercase hex chars. | HIGH | a.cjs `Invalid release path.` |
| Paths must be unique case-insensitively, and no path may be both a file and a directory. The manifest must contain `Ascension.exe`. | HIGH | a.cjs `Release must contain Ascension.exe` |
| "Protected" (player-owned) paths are rejected in a manifest: `WTF/`, `SavedVariables/`, `Cache/`, `Logs/`, `Errors/`, `Screenshots/`, `Interface/`, `.coa-launcher/`, any `realmlist.wtf`, and any dot-file/dir. Runtime logs `MemoryBridge.log` / `Ascension_d3d9.log` are silently dropped from the manifest. | HIGH | a.cjs `wtf|savedvariables|cache|logs|errors|screenshots|interface|\.coa-launcher` |
| If `minimumLauncherVersion` is above the running launcher version, the launcher refuses and tells the user to update the launcher first. | HIGH | a.cjs `requires launcher` |
| The manifest fetch uses `cache:no-store`, `redirect:"error"`, a 30 s timeout and a 32 MiB body cap. 404 means "No client release has been published yet". 429/5xx are flagged as service-unavailable, which allows an offline check against the saved state. | HIGH | a.cjs `32*1024*1024` |
| Object URL: `new URL("objects/<sha256>", manifestUrl)` → `.../downloads/client/objects/<sha256>`. Storage is content-addressed by hash; there are no per-file URLs in the manifest. | HIGH | a.cjs `` `objects/${a.sha256}` `` |

### 2.2 Local metadata (`<client>/.coa-launcher/`)
- `state.json`: the last applied manifest, with each file entry extended by the local `mtimeMs`/`ctimeMs`. Used as a fast "unchanged" cache. (HIGH, a.cjs `"state.json"`)
- `downloads/<sha256>.part`: download buffer, one per unique hash. Stale `.part` files not in the current plan are deleted. (HIGH, a.cjs `/^[a-f0-9]{64}\.part$/`)
- `stage/<n>`, `backup/<n>`, `transaction.json` (`{phase:"applying"|"committed", entries:[{path, existed, remove}]}`): crash-safe apply. (HIGH)
- `realmlist-backups/<relpath>`, `addons.json`, `addon-transaction.json`, `addon-stage/`, `addon-backup/`, `preserved-addons/<sha>/<path>`, `write-test-<uuid>`, `staging-link-probe*`. (HIGH)
- JSON files are written atomically (tmp file + fsync + rename). (HIGH, a.cjs `atomicJson`)
- Observed on disk: `E:\Bronzebeard\Client\.coa-launcher\downloads` holds 122 `.part` files and no `state.json` yet, i.e. a first install still in the download phase. (HIGH, observation)

### 2.3 Plan (check) algorithm
For each manifest file (HIGH, a.cjs `async plan(e,a,n,o,i=!1)`):
1. Recover any interrupted transaction, then prune stale `.part` files.
2. A file counts as up to date when one of these holds:
   - Fast path: it is not a repair, not offline, not `Extensions.dll`, the state.json sha matches, and size, mtime and ctime are all identical.
   - Slow path: the size matches and a full SHA-256 of the file equals the manifest hash.
3. Player customisations are kept on normal update (not on repair):
   - A missing `*.MPQ` whose `*.MPQ.DISABLED` twin exists, or the reverse, is treated as the player's patch toggle and is not re-downloaded.
   - A missing `d3d9.dll`/`dxgi.dll` whose `.DISABLED` twin exists is kept. This also applies in repair mode when the matching graphics setting is on.
   - Any existing `*.dll` with a different hash is kept ("Kept player customization"), except `Extensions.dll`, which is always restored.
4. Obsolete files (in the old state.json but not in the new manifest) are deleted only if still unmodified (hash matches). Obsolete DLLs and toggled MPQs are kept on normal update.
5. Output: `{changes, removed, warnings, current, bytes}`. `needsUpdate` is true when changes or removed is non-empty.

### 2.4 Download (HIGH, a.cjs `async download(e,a,n,o)`)
- Downloads run sequentially, one file at a time, with no parallelism. They are deduplicated by sha256 (identical content is downloaded once).
- Resume: if the `.part` exists and is smaller than `size`, the launcher sends `Range: bytes=<len>-`. If the `.part` is larger, it is deleted. If it is equal, it is re-hashed and reused.
- It requires `Accept-Encoding: identity` and rejects any Content-Encoding. A 206 must have exactly `Content-Range: bytes <start>-<size-1>/<size>`, and a 200 restarts from 0. Redirects are rejected (`redirect:"error"`).
- 30 s initial timeout, then a 30 s stall watchdog reset on every chunk. Bytes beyond `size` are an error. The file is fsynced, then the whole `.part` is SHA-256 verified. A hash mismatch deletes it and retries.
- Up to 3 attempts per file, with progress events throttled to 200 ms.
- Before downloading it checks free disk space: remaining bytes plus staging copies (zero extra if hard links work) plus a 256 MiB margin.

### 2.5 Apply / verify / repair (HIGH, a.cjs `Applying verified files`)
- Staging: each change is hard-linked from `.part` into `stage/<n>`. If hard links are unsupported (exFAT etc.: EPERM/ENOTSUP/EXDEV…), it is stream-copied instead.
- It writes `transaction.json` (applying), moves each existing target to `backup/<n>`, renames the stage into place, deletes removed files, rewrites `state.json` with fresh mtimes/ctimes, and marks the transaction committed. On any error it rolls back in reverse order from the backups.
- After success it deletes backups, stage and the `.part` files.
- Repair = `checkClient(true)`/`updateClient(true)`. This forces a full hash of every file and restores published names and DLLs. Player-owned paths are never touched.
- Before apply and between phases, a `beforeApply` hook refuses to continue if the game is running (tasklist check for `Ascension.exe` or `Wow.exe`) or an addon operation is active.
- Closing the window while busy is blocked with a dialog. Pausing is not allowed during applying/finalizing.

### 2.6 Folder selection (HIGH, a.cjs `validateClientFolder`)
- Refused folders: drive root, home, Documents, Desktop, the launcher's own folder (or anything nested with it), `%WINDIR%`, Program Files (both).
- The folder must be empty, or contain `Ascension.exe`, or contain `.coa-launcher`. A write/rename/delete probe must succeed.
- Symlinked or junctioned path components are rejected everywhere (`safePath`).

### 2.7 "mandatoryAssetFolders" / "mandatoryAddons"
- Both are empty arrays in cfg. `mandatoryAddons` are addon catalog folders that are auto-installable and cannot be uninstalled. `mandatoryAssetFolders` are catalog folders accepted even without a `.toc` (asset-only addon folders). They have nothing to do with the client manifest. (HIGH, a.cjs `assetFolders:n=[]`, `Mandatory addon is missing`)

---

## 3. What is written into the client folder before launch

| Claim | Conf | Locator |
|---|---|---|
| Config.wtf is never written. No CVars are set anywhere ("Config.wtf"/"CVar" appear in neither bundle). | HIGH | grep returns 0 hits |
| Realmlist: the configured host (`cfg.realmlist` = `logon.coa-development.org`; `127.0.0.1` in local test mode) is written only at launch time, never during updates. | HIGH | a.cjs `configureRealm`; c.js "Your realmlist changes only when you launch the game." |
| Targets: root `realmlist.wtf` if it exists, plus `Data/<xxXX>/realmlist.wtf` for every locale-named dir under Data (e.g. enUS). If none exists, root `realmlist.wtf` is created. | HIGH | a.cjs `/^[a-z]{2}[A-Z]{2}$/` |
| Format: every existing `set realmlist ...` line (case-insensitive, any indentation) is replaced with `set realmlist <host>`. If no such line exists, one is appended. The file's existing CRLF/LF style is kept. The hostname must match `[a-zA-Z0-9.-]+`. | HIGH | a.cjs `set realmlist ${e}` |
| Before the first change, the original content is backed up once (write-exclusive) to `.coa-launcher/realmlist-backups/<path>`. A read-only file gets its write bit restored and the write is retried. Errors explain AV/editor locks. | HIGH | a.cjs `realmlist-backups` |
| HD patches are not files the launcher manages. The `hdPatches` setting only adds the command-line args `-hd 0` when it is turned off; with it on, there are no args. | HIGH | a.cjs `e===!1?["-hd","0"]:[]` |
| Cache: when `clearCacheOnLaunch` is on (or on the manual "Clear cache" action), the launcher recursively deletes `<client>/Cache` after verifying it holds no symlinks or special files. WTF and addons are untouched. | HIGH | a.cjs `clearClientCache` |
| Graphics: `graphicsCompatibility=true` renames `d3d9.dll` → `d3d9.dll.DISABLED` (UI: "Use compatibility graphics (disable DXVK)", a fix for "Failed to find a suitable display device"). `false` renames it back. | HIGH | a.cjs `configureClientGraphics`; c.js `disable DXVK` |
| `disableGraphicsEnhancements=true` does the same for `dxgi.dll` (UI: "Try this for graphics-related Error #132 crashes"). The toggles are independent. The rename is done as hard link + unlink with a copy fallback, and it errors if both `x.dll` and `x.dll.DISABLED` exist. | HIGH | a.cjs `["d3d9.dll","dxgi.dll"]` |
| So the DXVK `d3d9.dll` and the `dxgi.dll` (an "enhancement" layer, likely a ReShade/dxgi-type wrapper) both come from the release manifest itself, not from the launcher. | MED | inference from the plan + toggle logic |
| `Extensions.dll` is part of the release, client-required, and always restored on normal update. | HIGH | a.cjs `"extensions.dll"`; c.js changelog |

### 3.6 Addons (HIGH unless noted, a.cjs `AddonService`, `AddonStorage`)
- The catalog ships inside the launcher at `resources/AddonCatalog/` (one subfolder per addon folder) with an optional `catalog-index.json` `{schema:1, folders:[...]}` whitelist. The installed catalog is empty (`folders: []`); its README says it was "intentionally cleared". There is no remote addon catalog.
- `Blizzard_*` folders are ignored unless mandatory. A folder needs a `.toc` (preferring `<Folder>.toc`) unless it is an asset folder.
- TOC parsing reads the `## Key: value` lines: Title, Notes, Version, Dependencies/RequiredDeps/Dependancies, OptionalDeps, LoadOnDemand, LoadWith. WoW colour/link escapes are stripped.
- Folders are grouped into packages by hard-coded "families" (Altoholic*, AtlasLoot*, Bagnon*, DataStore*, DBM-*, Details*, ElvUI*, Kui_Nameplates*, ShadowedUnitFrames/ShadowedUF_*, TradeSkillMaster*, WeakAuras*). Others are one package per folder. Categories come from a fixed map plus keyword heuristics.
- Install resolves dependencies (cycle detection, a confirm dialog when more than one package is involved). It refuses to overwrite unmanaged files and preserves any modified managed file under `preserved-addons/<sha>/...`. It installs transactionally into `Interface/AddOns/` and records ownership in `.coa-launcher/addons.json` `{schema:1, packages:{<id>:[{path:"Interface/AddOns/...", sha256}]}}`.
- Uninstall removes only launcher-owned, unmodified files (or all of them with force). It refuses if another installed addon depends on the package and prunes empty dirs. Packages that have left the catalog stay uninstallable ("retired").
- The list shows local, unmanaged addon folders as read-only "Local addons". "Rescan" verifies hashes. Addons are never auto-installed.

---

## 4. Authentication (`apiBaseUrl` = `https://launcher-api.coa-development.org/`)

| Claim | Conf | Locator |
|---|---|---|
| Auth uses an HTTP-only cookie session, not a bearer token. The main process keeps the cookie(s) whose name matches `coa_launcher` or chunked `coa_launcherC<n>`, taken from `Set-Cookie`, and sends them back as a `Cookie:` header. | HIGH | a.cjs `cookieName:"coa_launcher"` |
| Every request: `Accept: application/json`, `X-CoA-Request: 1` (CSRF marker), `credentials:"omit"`, `redirect:"error"`, 20 s timeout. POST bodies are JSON. | HIGH | a.cjs `"X-CoA-Request":"1"` |
| Session persistence: the cookie string is encrypted with Electron `safeStorage` (DPAPI) and written to `%APPDATA%/Conquest of AzerothCore/launcher-account-session.bin` (mode 0600, atomic). If encryption fails, the session lasts only for the current run and a warning is shown. A 401 clears it. | HIGH | a.cjs `launcher-account-session.bin` |
| Login: GET `/api/site-config` (refuses if `previewMode`), then POST `/api/auth/login` `{login, password}` (login = account name or email, ≤254 chars; password ≤128), then GET `/api/auth/session`. | HIGH | a.cjs `/api/auth/login` |
| Register: GET `/api/site-config` (needs `registrationEnabled`; refuses if `turnstileEnabled`), then POST `/api/register` `{username, email, password, confirmPassword, acceptTestWarning:true, turnstileToken:"", website:""}`. `website` is a honeypot field. The user must tick a "public test realm" acknowledgement. | HIGH | a.cjs `acceptTestWarning:!0` |
| Error mapping: 401 → "Please sign in with your game account."; 429 → rate-limit message; otherwise the body's `message` field. | HIGH | a.cjs `Too many attempts` |
| Session/overview fields the renderer uses (shapes partly inferred): `username`, `email`, `userId`, `joinDate`, `lastLogin`. Characters: `name`, `level`, `class`, `online`… Discord: `linked`, `globalName`. Community: `members`, `online`. | LOW | c.js property list `['joinDate']`, `['lastLogin']`, `['globalName']` |
| The "Account"/"Register" links open `launcher-api.coa-development.org/#account` and `#register` in the browser. | HIGH | cfg `links.account` |

---

## 5. Launch

| Claim | Conf | Locator |
|---|---|---|
| Sequence for `launcher:launch`: preflight (no client operation running, game not running) → apply graphics toggles → write-probe the folder → `check(path, repair=false, offlineOk=true)`. If `needsUpdate`, it returns `{running:false, needsUpdate:true}` and the renderer then runs the update. Otherwise: clear cache (optional) → write the realmlist → spawn. | HIGH | a.cjs `y("launcher:launch"` |
| Spawn: `<installPath>\Ascension.exe` (from `cfg.clientExecutable`), args `[]` or `["-hd","0"]`, `cwd` = the exe folder, `shell:false`, `detached:true`, `stdio:"ignore"`, no env changes, then `unref()`. No elevation is used (`elevate.exe` in resources is only electron-builder's NSIS helper). | HIGH | a.cjs `detached:!0,stdio:"ignore"` |
| `launchBehavior`: `close` quits the launcher 250 ms after spawn, `minimize` minimizes the window, `keep-open` does nothing. | HIGH | a.cjs `applyLauncherLaunchBehavior` |
| After spawn, the PID is polled every 2 s with `process.kill(pid,0)`. On exit the launcher emits `launcher:game-exit`. "Running" is also detected by `tasklist /FI "IMAGENAME eq Ascension.exe"` (and `Wow.exe`). | HIGH | a.cjs `tasklist.exe` |
| Play button (renderer): if the client phase is `available`/`paused`, it updates first; if `autoLaunchAfterUpdate===false` it stops after the update; otherwise it calls launch, and if that returns `needsUpdate` it updates and launches again. | HIGH | c.js `['autoLaunchAfterUpdate']===!0x1` |

---

## 6. Launcher self-update

| Claim | Conf | Locator |
|---|---|---|
| electron-updater with the generic provider. `app-update.yml`: `provider: generic`, `url: https://launcher-api.coa-development.org/downloads/launcher/`, `updaterCacheDirName: conquest-of-azerothcore-launcher-updater`. No channel is set, so it uses the default `latest` channel → `latest.yml` at that URL. | HIGH (channel MED) | resources/app-update.yml; a.cjs no `channel` |
| `autoDownload=true`, `autoInstallOnAppQuit=false`, `allowDowngrade=false`, `disableWebInstaller=true`. The first check runs 5 s after start, then every 4 h. Install = `quitAndInstall(false, true)` (not silent, relaunch), blocked while a client operation is busy. | HIGH | a.cjs `i.autoDownload=!0` |
| Packaging: NSIS (`Uninstall ConquestOfAzeroth.exe`, `elevate.exe`). Product exe `ConquestOfAzeroth.exe`. Only active when `app.isPackaged`. | HIGH | install folder listing |
| Dev mode: `COA_LOCAL_TEST=1` (unpackaged) points everything at `http://127.0.0.1:5082/` and uses the userData folder `ConquestLauncher-LocalTest`. `COA_DOWNLOAD_DEMO=1` turns on the fake download demo. | HIGH | a.cjs `COA_LOCAL_TEST` |

---

## 7. Endpoints on launcher-api.coa-development.org

| Method | Path | Purpose | Conf |
|---|---|---|---|
| GET | `/downloads/client/latest.json` | Client release manifest | HIGH |
| GET | `/downloads/client/objects/<sha256>` | Content-addressed file blob (supports Range) | HIGH |
| GET | `/downloads/launcher/latest.yml` (+ installer/blockmap) | electron-updater feed | MED |
| GET | `/api/site-config` | `{previewMode, registrationEnabled, turnstileEnabled, ...}` | HIGH |
| POST | `/api/auth/login` | Login, sets cookie | HIGH |
| GET | `/api/auth/session` | Current account or 401 | HIGH |
| POST | `/api/auth/logout` | Logout | HIGH |
| POST | `/api/register` | Create account | HIGH |
| GET | `/api/account/overview` | Account dashboard data | HIGH |
| GET | `/api/account/characters` | Character list | HIGH |
| GET | `/api/account/discord` | Discord link status | HIGH |
| POST | `/api/account/discord/start` | → `{authorizeUrl, expiresInSeconds}` | HIGH |
| POST | `/api/account/discord/unlink` | Unlink Discord | HIGH |
| GET | `/api/community/discord` | Community/guild info | HIGH |
| (web) | `/#account`, `/#register` | Browser links | HIGH |

External, non-API services: `api.github.com/repos/jealous-sound/azerothcore-wotlk-coa/issues`, the embedded database `ascension-db.ascension-archive.workers.dev`, the armory `coa-development.org/armory/`, and YouTube nocookie frames (with a spoofed Referer `https://com.conquestofazerothcore.launcher/`).

---

## 8. settings.json (`%APPDATA%\Conquest of AzerothCore\settings.json`)

All values are sanitized on load and on save. Invalid values fall back to the defaults. A corrupt file is copied to `settings.json.corrupt-<ts>` and defaults are used. Writes are atomic (`.tmp` + rename). (HIGH, a.cjs `ue=Object.freeze({language:"en"`)

| Key | Type / values | Default | Meaning |
|---|---|---|---|
| language | en, fr, es-ES, ru, zh-CN | en | UI language |
| languageSelected | bool | false | First-start language dialog already answered |
| startPage | home, news | home | Page shown at start |
| launchBehavior | close, minimize, keep-open | close | What the launcher does after the game starts |
| autoLaunchAfterUpdate | bool | true | Play button launches automatically after updating |
| addonCleanupDismissed | bool | false | "Please remove old launcher addons" notice dismissed |
| rememberClient | bool | true | Persist installPath (otherwise it is saved as "") |
| hdPatches | bool | true | false → launch with `-hd 0` |
| clearCacheOnLaunch | bool | false | Delete `Cache/` before every launch |
| graphicsCompatibility | bool | false | Disable DXVK by renaming `d3d9.dll` → `.DISABLED` |
| disableGraphicsEnhancements | bool | false | Rename `dxgi.dll` → `.DISABLED` |
| reducedMotion | bool | false | UI animation reduction |
| sound | bool | true | Notification sounds |
| installPath | absolute path | "" | Client folder (normalized) |

Other userData files: `launcher-account-session.bin` (encrypted cookie), plus standard Chromium folders. Those were not inspected.

---

## Implications for the Bronzebeard launcher

### Replicate (behavioural parity)
1. **Manifest + content-addressed objects.** A `latest.json` with `{schema:1, version, minimumLauncherVersion?, files:[{path,size,sha256}]}`, blobs at `objects/<sha256>` relative to the manifest. Use the same path rules (forward slashes, no reserved names) and a protected-path denylist (WTF, Interface, Cache, Screenshots, Logs, Errors, SavedVariables, realmlist.wtf, dotfiles).
2. **Resumable, verified downloads.** Use a `.part` per hash, HTTP Range resume with a strict Content-Range check, identity encoding, a stall watchdog, 3 retries and a full SHA-256 after download. Dedupe by hash. Check free space first. We may add 2–4 parallel downloads (CoA is sequential), but should keep per-file verification.
3. **Fast-path state cache** (size + mtime + ctime + previous hash) for normal checks, with a full re-hash for Repair.
4. **Transactional apply** (stage → backup → rename → state → commit, with rollback on crash and recovery at the next start). Use hard-link staging with a copy fallback for exFAT.
5. **Respect player customisations** on normal update: `.MPQ`/`.MPQ.DISABLED` toggles, custom DLLs, `d3d9.dll`/`dxgi.dll` `.DISABLED`. Always restore required DLLs (our equivalent of `Extensions.dll`). Delete only unmodified obsolete files.
6. **Realmlist only at launch.** Rewrite `set realmlist` in root and `Data/<locale>/realmlist.wtf`, keep line endings, back up the original once, handle read-only files. Do not touch Config.wtf (CoA does not either).
7. **Launch semantics.** Run `<client>\Ascension.exe` (or our exe) with cwd = client dir, detached, no shell; `-hd 0` when HD is off; launchBehavior close/minimize/keep-open; detect the running game via PID poll plus tasklist; block file operations while the game runs.
8. **Same settings keys and defaults** so the UX matches and a settings import is possible.
9. **Folder safety.** Refuse system/home/launcher folders, require an empty or recognised folder, write-probe, reject symlinks.
10. **Hardened Electron.** Sandbox, context isolation, a narrow preload API, a sender-frame check on every IPC handler, a custom scheme for UI assets, HTTPS-only external links.

### Do differently
1. **Our own realmlist host** (Bronzebeard logon server). Never point at `logon.coa-development.org`.
2. **Our own update feeds.** A client manifest/objects host and an electron-updater (or equivalent) feed on Bronzebeard infrastructure, with our own app id, userData folder (not `Conquest of AzerothCore`), metadata folder name (e.g. `.bronzebeard-launcher/`, never `.coa-launcher/`) and protocol scheme. Never call `launcher-api.coa-development.org` or reuse their cookie or header names.
3. **Never redistribute CoA/Ascension client files or their objects.** Our manifest may only list files we have the right to distribute. For a user-supplied client, offer a "verify only / locate existing client" mode that checks files against hashes without serving them. Do not mirror their blobs or reuse their `.part` cache. Treat `E:\Bronzebeard\Client\.coa-launcher` as foreign data: never read it as a source and never write into it.
4. **Our own auth backend.** If accounts are needed, design our own API (a cookie session or token, stored with DPAPI/safeStorage like CoA). Don't mimic their `X-CoA-Request` header or endpoint paths. Consider proper human verification instead of a disabled Turnstile.
5. **No shipped addon catalog of third-party addons** unless the licences allow it. If we offer addons, use a remote, signed catalog, but keep CoA's good ownership model (owned-file record, preserve modified files, refuse to overwrite unmanaged addons).
6. **Sign the manifest** (e.g. an Ed25519 signature over `latest.json`). CoA relies only on HTTPS, so a signature is a cheap integrity improvement.
7. **Optional parallelism and a bandwidth limit**, plus a clear repair/verify UI. Keep the explicit "Repair restores DLLs and patch names" warning dialog.
8. **Branding/assets.** Do not reuse their artwork, fonts bundle, builder dataset (`coa-data.js`) or the embedded third-party database. Write our own renderer, which can be vanilla JS or a framework of our choice.
