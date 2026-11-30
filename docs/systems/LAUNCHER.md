# LAUNCHER — Bronzebeard launcher + patcher specification (P16.1)

Status: **spec, nothing built.** Written 2026-11-11 for plan step P16.1. Every behaviour below is a requirement for
P16.2–P16.6; each milestone in §8 names the tests that prove it. Statements about CoA come from
`refs/coa-launcher-analysis.md` (cited as "CoA §n"). Anything not yet proven is marked `UNVERIFIED:`.

Decisions this spec implements: D-010 (own launcher), D-011 (CoA-style pipeline on a private feed), D-012 (client
binaries are ours to modify and ship through the feed), D-016..D-022 (environment, mpqcli pin, realm identity; they set
the content of releases, not the launcher mechanics). GOAL.md §2 and §3 set the bar: "ours ≥ CoA in every row".

> **Conflict note.** MASTER_PROMPT §6 P16 ("never hosts, ships or redistributes the client") and `launcher/README.md`
> predate D-010/D-011. D-011 is newer and wins: the launcher **may** install the full client, but **only from the
> owner's private feed** (§1.3). Those two texts should be updated in a later change (this task does not touch them).

---

## 1. Goals, non-goals, boundary

### 1.1 Goals
| # | Goal | Proven in |
|---|---|---|
| G1 | A fresh owner PC goes from nothing to in-game with only our launcher (full install from the private feed). | P16.6 E2E-1 |
| G2 | Adopt an existing client folder (e.g. `E:\Bronzebeard\game\client`) without re-downloading 43 GB and without writing to it. | P16.4 T-ADOPT |
| G3 | One publish command ships anything: client files, our patched binaries/DLLs, MPQ patches, addons, configs, news, realm config, launcher self-updates. | P16.3 T-PUB |
| G4 | Integrity: ed25519-signed manifests, SHA-256 per file, resume, transactional apply with crash recovery, repair, keeps player changes. | P16.3 T-* |
| G5 | Channels `stable` / `test`, every release kept, one-command rollback. | P16.3 T-ROLL |
| G6 | A design unique to Bronzebeard, chosen by the owner (§7). Better than CoA in every row of §3.12. | P16.6, P15 COMPARISON |
| G7 | Small, signed Windows binary; engine crates unit-tested and reused by the publisher. | P16.2/P16.6 |

### 1.2 Non-goals (v1)
- No public distribution, no registration UI (accounts come from `server/scripts/65-account.sh` until P17.2). ~~No store~~ **Superseded by P20 (owner, 2026-11-12):** the launcher gets the Shop page, badge and delivery toasts of `docs/systems/P20-shop-spec.md` §13.4 (plan row P20.16); payments open in the system browser and use only the MOCK provider until the owner adds a real one (P20-O1/O3).
- No embedded third-party web views (CoA's database/armory `WebContentsView`s), no GitHub bug tracker, no talent builder,
  no Discord linking, no YouTube embeds. External links open in the system browser only.
- No telemetry. Diagnostics leave the PC only when the user exports them by hand (§2.12).
- No macOS/Linux launcher build (the engine crates are cross-platform because the publisher runs on Linux, P17).
- No binary delta (bsdiff) inside files; "delta" = by file hash (§3.12). Revisit if a large MPQ changes often.
- Never reads from or writes into CoA's own data (`.coa-launcher/`, `%APPDATA%\Conquest of AzerothCore`), never calls
  `*.coa-development.org` (CoA "Do differently" 1–3).

### 1.3 Boundary (hard, D-010/D-011)
1. Every manifest file carries an `origin`: `own` (we authored it), `client` (Ascension/CoA/Blizzard client file),
   `thirdparty` (e.g. Ultra-HD pack, third-party addons).
2. A feed that holds any `client` or `thirdparty` object is **private**: reachable only on the owner's LAN or tailnet,
   and every request except `launcher/` and `news/` needs a feed token (§5). No public URL, no CDN, no mirror.
3. The publisher has a `--public` mode that **refuses** any non-`own` entry (needed only if P17.6 ever allows a public
   feed). The launcher has no code path that uploads client files anywhere.
4. Nothing from the client is committed to git; release definitions (`release.toml`) reference folders outside the repo.

---

## 2. User-facing features

### 2.1 Terms
| Term | Meaning |
|---|---|
| Feed | HTTPS root serving channels, releases, objects (§3.2). |
| Channel | `stable` or `test`; a moving pointer to one release. |
| Release | An immutable, signed manifest `releases/<version>/manifest.json`. |
| Profile | A managed install folder fed from one channel with one profile filter: `pristine` (UI label "Standard": our release without HD files) or `hd` ("Ultra-HD": release incl. `profile:["hd"]` files). Not the same as the baseline snapshot `E:\Bronzebeard\game\client`, which the launcher never writes. |
| Library root | Parent folder for profile folders. Default `<drive>:\Games\Bronzebeard\` (never Program Files). |
| Metadata dir | `<profile>\.bronzebeard\` (CoA's equivalent is `.coa-launcher\`, which we never touch). |

### 2.2 First run (wizard)
1. **Language** (en first; strings externalised, more locales later). Sets `language`, `languageSelected`.
2. **Feed** — prefilled from the installer's `feed.json` (feed URL + pinned CA, no secret). The user pastes a device
   token or signs in (§2.3); the launcher fetches the channel manifest and verifies its signature. Failure here stops the
   wizard with a precise error (DNS / TLS / 401 / bad signature / no release yet).
3. **Client source** — three choices:

| Choice | What happens | Writes to source? |
|---|---|---|
| **Adopt (seed) from an existing folder** (default if a folder with `Ascension.exe` is found in common places, incl. `E:\Bronzebeard\game\client`) | Creates a new profile folder. Every source file whose size + SHA-256 equals a manifest entry is **hard-linked** (same NTFS volume, `linkable` true) or copied into the profile; everything else is downloaded. Source files not in the manifest are listed in the adopt report, never copied. | **Never.** Source opened read-only. |
| **Manage in place** | The chosen folder becomes the profile. Allowed only if it has no `.coa-launcher\` and no `.bronzebeard-baseline` marker (P16.4 adds that marker to `01-snapshot-client.ps1`). Player files (WTF, AddOns, …) are kept. | Yes, transactional (§3.7). |
| **Full install from feed** | Empty folder → everything downloaded. | n/a |

4. **Folder validation** (CoA §2.6 parity, stricter): refuse drive root, `%USERPROFILE%`, Documents, Desktop, `%WINDIR%`,
   both Program Files, the launcher's own folder or anything nested with it, OneDrive-synced folders, network shares
   (UNC/mapped), paths with junction/symlink components, paths longer than 120 chars (leaves room for 220-char
   relative paths). Folder must be empty, contain `Ascension.exe`, or contain `.bronzebeard\`. Write/rename/delete/
   hard-link probe must pass; hard-link support decides seed mode (link vs. copy) and staging mode.
5. **Profiles** — tick `pristine` and/or `hd`. The second profile seeds from the first by hard links (same volume).
6. **Plan preview** — "N files from source, M files (X GB) to download, Y GB free, ~ETA" → Install.

Hard-link safety rule: a hard-linked file shares data with the source, so it must never be written in place. The engine
only ever *renames* into place (§3.7) and protected files (realmlist, WTF, …) are never linked. Runtime writes: closed
by P16.4 T-RUNTIME-WRITES (all files hashed before/after two sessions of 94 s and 474 s: `Ascension.exe` wrote **no**
manifest file, so no `linkable:false` entry is needed; `docs/evidence/P16.4-tests.txt`, IMPLEMENTATION-NOTES note 51).
Any file a later client writes gets `linkable:false` in the manifest; re-run T-RUNTIME-WRITES when the client changes.

### 2.3 Login
- Our own HTTPS API (§2.3.1), not CoA's paths or headers. The password goes over TLS once, is checked **server side**
  against `bb_auth.account` salt+verifier (AzerothCore SRP6 verifier recomputation, constant-time compare), and is never
  stored or logged by the launcher (held in a `zeroize` buffer, wiped after the call).
- The API returns an opaque **session token** (256-bit random; server keeps only its SHA-256) and a **feed token**
  (scoped `feed:read:<channels>`, revocable per device). Both are stored with **Windows DPAPI** (`CryptProtectData`,
  CurrentUser scope, app-specific entropy) in `%APPDATA%\Bronzebeard\Launcher\session.bin`, written atomically. If DPAPI
  fails the session lives in memory for this run only, with a visible warning (CoA §4 parity).
- 401 on any call → session cleared → login screen. 429 → "too many attempts, retry in N s" (from `Retry-After`).
- Offline mode: if the API is unreachable but a stored feed token exists, update/play still work; the account panel
  shows "offline".
- Owner-only bootstrap before the API exists (P16.3/P16.4): settings accept a pasted device token (stored with DPAPI,
  never in settings.json).

#### 2.3.1 API contract (implemented in `server/api/`, P16.5; hosted with the feed, P17.2 later)
| Method | Path | Body / response | Notes |
|---|---|---|---|
| POST | `/v1/auth/login` | `{account, password, deviceId, deviceName}` → `{session:{token,expiresAt}, feedToken:{token,expiresAt,channels}, account:{id,name}}` | Rate limit per IP and per account (5/min, exponential lockout); respects `account.locked`. Account name upper-cased like the authserver. |
| GET | `/v1/auth/session` | → `{account, expiresAt}` or 401 | `Authorization: Bearer <session>` |
| POST | `/v1/auth/logout` | → 204 | revokes session + that device's feed token |
| POST | `/v1/feed/token` | → new feedToken | rotation before expiry (30 days) |
| GET | `/v1/realm/status` | → `{name, online, flags, population, uptimeSec, playersOnline, build, dbcSet}` | from `bb_auth.realmlist`, `uptime`, `bb_characters.characters.online` |
| GET | `/v1/account/characters` | → `[{name, level, race, class, online}]` | optional panel |
| GET | `/v1/health` | → `{ok, version}` | |
| POST | `/v1/launch/ticket` | `{realmId?}` → `{account, ticket, realmId, realmName, expiresAt, ttlSecs}` | **P21**, bearer launcher session only (cookie → 401). One-time game login ticket, §2.3.2. Rate limit 6/min + 60/h per account, 20/min per IP; `invalid_realm` (400) for any realm but the API's; `locked` for banned accounts; 503 `unavailable` when `launch.tickets_enabled = false` or the core table is missing. |
All responses JSON, `Cache-Control: no-store`, TLS only, no cookies (bearer tokens, so no CSRF surface).

#### 2.3.2 Automatic game login (P21, owner 2026-11-13) — one-time launch ticket
Owner request: Play logs the game in by itself, the account/password screen never shows, and no password is stored or
visible. This **amends** §2.6 step 6 and the 2026-11-11 addendum ("never the password"): the password is still never
written anywhere; what the client gets is a single-use ticket.

| Part | Behaviour | Code / proof |
|---|---|---|
| Ticket | Play (setting `autoLogin`, default on; needs a signed-in launcher) calls `POST /v1/launch/ticket`. bb-api makes 128 random bits → 26 upper-case base32 chars (unchanged by the client's upper-casing), valid **60 s**, bound to the account (from the bearer session) and the realm (`realm.id`). bb-api keeps only its SHA-256 (`bb_web.launch_ticket`, audit) and writes a **fresh salt + the SRP6 verifier of (ACCOUNT, TICKET)** into the core table `account_launch_ticket` (INSERT-only grant). Audited (`launch_ticket`, `launch_ticket_refused`). | `server/api/crates/bb-api/src/routes/launch.rs`, `tests/launch.rs` |
| Authserver | On a logon challenge the authserver claims the account's **newest valid** row (`UPDATE … SET claim=<random> WHERE claim IS NULL AND expires_at > now ORDER BY id DESC LIMIT 1`), uses that salt + verifier instead of the password's and deletes **every** ticket of the account. The client's **unmodified SRP6 exchange** proves the ticket. No pending ticket → the password verifier, exactly as before. A refused ticket is not counted by `WrongPass.MaxCount` (no lockout); accounts with an authenticator and the Ascension local login never use tickets; a ticket logon lists only its realm; expired rows are purged by the ban-expiry timer; `LaunchTicket.Enable` (default 1). | core `bb/autologin`: `AuthSession::ClaimLaunchTicket`, `LaunchTicket.h`, `pending_db_auth/rev_20261113_01_bb_launch_ticket.sql`; harness `apps/test-framework/test_launch_ticket.py` |
| Client channel | The launcher writes `WTF\Config.wtf`: `SET accountName "<ACCOUNT>"` and `SET accountList "BBLT1:<TICKET>[:E]"`. `accountList` is the stock CVar of `GetSavedAccountList()` (remembered Battle.net game accounts), unused on a 3.3.5a realm. Our glue file `Interface\GlueXML\Bronzebeard_AutoLogin.lua` (patch-ZYBB, loaded last from GlueXML.toc) reads it once, clears it at once with `SetCVar` (never saved back), hides `AccountLoginUI` and calls the stock `DefaultServerLogin(account, ticket)`. No client binary is changed. | `client/glue/Bronzebeard_AutoLogin.lua`, `client/patches/z03/build_stage.py` step 7 |
| Scrub | The launcher removes the `BBLT1:` line as soon as the client has loaded its glue (`Logs\GlueXML.log` written after the spawn, + 2 s), at the latest after 60 s, after a failed spawn, when the game exits (an older client patch would save the CVar back) and before every launch (crash left-overs). The ticket is never in a log, a Play step, `last-play.json` or the one-time `Config.wtf.orig` backup (no backup is made for the ticket write). | `launcher/crates/bb-client/src/autologin.rs`, `service.rs` test `play_hands_the_ticket_only_to_config_wtf` |
| Failure | Expired/used ticket, authserver down, cancel: the glue shows the normal login screen with "Automatic login failed: <reason> … Log in with your password." (any non-CANCEL status dialog, an OKAY status update, 2 s without a status dialog or 45 s without reaching the realm list). No ticket (API down, not signed in, `autoLogin` off) → the client just shows its login screen (account name prefilled when known). | glue file; bb-api `unavailable`/`rate_limited` logged by code only |
| Character select | The authserver lists only the ticket's realm, so the client goes to character select. `autoEnterWorld` (default off) appends `:E`: the glue presses Enter World once when the character list has arrived. | UNVERIFIED in game until the P21 e2e |

Why this design (safest that works with the stock SRP6 client): the server must commit to a salt + verifier before it
sees the client's proof, so the ticket must *be* the verifier for that one challenge; storing it as a salted verifier
means a DB reader learns nothing usable, and a claim-then-delete makes it single use even under concurrent challenges.
The password verifier is never touched, so password logins keep working. The only interaction window: a password typed
by hand **while a ticket is pending** (≤ 60 s after Play) meets the ticket verifier once, fails without counting as a wrong
password and burns the ticket; the next attempt uses the password. Alternatives refused: a stored password (forbidden),
a command-line argument (visible to every process of the user), binary hooks (not needed: stock CVar + stock glue API).
VERIFIED 2026-11-13 (probe on the Z03 test client copy, dummy ticket, unused auth port; docs/evidence/P21-autologin-report.txt,
`P21-autologin-probe-failed.png`): `accountList "BBLT1:…"` survives client load, the glue reads it, hides the login frame,
logs in, falls back to the login screen with the message, and after a normal exit Config.wtf no longer holds the line.
UNVERIFIED until the live P21 e2e: a ticket login through the real authserver (26-character password through
`DefaultServerLogin`) reaching character select, and `autoEnterWorld`.

### 2.4 Realm status
- Primary: `/v1/realm/status` every 60 s while the window is visible (paused when minimised).
- Fallback (no API): TCP connect probe to auth port 3724 and world port 8085 of the selected realm endpoint
  (3 s timeout) → "Online / Login server only / Offline".
- `realm/realm.json` on the feed (signed like manifests) lists endpoints:
  `{schema:1, realmName, endpoints:[{id:"lan",host:"192.168.x.y"},{id:"tailnet",host:"bb.<tailnet>.ts.net"}], authPort:3724, dbcSet:"<sha256>"}`.
  The launcher picks the first endpoint that answers on 3724; that host is what Play writes into realmlist. The user can
  override with `realmEndpointOverride`.
- If `realm.json.dbcSet` ≠ the installed release's `requires.dbcSet`, show "client and server data differ — update"
  (CLAUDE.md §3.3: client and server DBCs must be identical).

### 2.5 News
- `news/news.json` + `news/news.json.sig` on the feed (public part, no token): `{schema:1, items:[{id, date, category:
  "release"|"maintenance"|"news", title, body (CommonMark subset: headings, emphasis, lists, links), url?}]}`.
- Rendered with a sanitising Markdown renderer (no raw HTML, links → system browser, https only). Cached for offline.
- Release notes come from the manifest's `notes` and appear as a "What's new in 1.2.0" card after an update.
- Unread badge on the taskbar overlay (CoA §1 parity), cleared when News is opened.

### 2.6 Play
Button state machine (one per active profile):

| State | Label | Click → |
|---|---|---|
| `NoProfile` | Set up | wizard |
| `Checking` | Checking… (disabled) | — |
| `UpdateAvailable` | Update (size) | `Updating` |
| `Updating` / `Paused` | progress / Resume | pause / resume |
| `Ready` | **Play** | launch sequence |
| `GameRunning` | Running (disabled; shows elapsed time) | — |
| `Blocked` | e.g. "Launcher update required", "Login required", "Feed unreachable — play offline?" | resolve action |
| `Error` | Retry / Repair / Details | |

Launch sequence (all steps logged; any failure → `Error` with the step name):
1. Preflight: no engine operation running; game not running (process snapshot for `Ascension.exe`/`Wow.exe` whose image
   path is inside this profile, via ToolHelp32, not `tasklist`); journal clean.
2. If `autoCheckUpdates` and online: fast plan (§3.5). If changes → update first; if `autoLaunchAfterUpdate` is false,
   stop after the update (CoA §5 parity). Offline: fast verify against `state.json` only.
3. Apply graphics toggles (`graphicsCompatibility` → `d3d9.dll`⇄`.DISABLED`; `disableGraphicsEnhancements` →
   `dxgi.dll`⇄`.DISABLED`; `d3d11.dll` → `.DISABLED` always). Error if both twins exist (CoA §3 parity). The Ultra-HD
   pack's DXVK `d3d11.dll` is never loaded by the d3d9 client, but Discord's overlay hook loads it from the game folder
   about 35 s after start and its Vulkan device hangs the client (seen 2026-11-25); with it disabled the hook loads the
   system `d3d11.dll` and the overlay works.
4. `clearCacheOnLaunch` or a pending `clearCache` flag from the last release → delete `<profile>\Cache\` after checking
   it holds no reparse points.
5. Realmlist: resolve the host (§2.4); rewrite every `set realmlist …` line (case-insensitive) in root `realmlist.wtf`
   and every `Data\<xxXX>\realmlist.wtf`; create root + `Data\<locale>\realmlist.wtf` if none exist; ASCII, no BOM, keep
   existing CRLF/LF; host must match `^[A-Za-z0-9.-]{1,253}$`; first change backs up the original once to
   `.bronzebeard\realmlist-backups\`; read-only bit cleared and retried.
6. `fixConfigRealmlist` (default on): if `WTF\Config.wtf` has a `SET realmList` / `SET realmlist` line with another
   value, remove that line (one-time backup to `.bronzebeard\config-backups\`). Reason: refs/client-facts.md "Remove
   stale `SET realmList` from `WTF\Config.wtf`". `prefillAccountName` (default off) sets `SET accountName "<name>"`. P21: with `autoLogin` and a ticket (§2.3.2) the step also writes `accountName` + the one-time `accountList "BBLT1:…"` line, which is scrubbed again after start.
   No other Config.wtf edits except an explicit CVar preset (§2.8).
7. Spawn `<profile>\Ascension.exe` with cwd = the exe folder, args = `[]`, or `["-hd","0"]` when `ascensionHdPatches`
   is false (CoA `hdPatches` semantics), plus validated `extraLaunchArgs`; `CreateProcessW` with
   `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`, no shell, no elevation, inherited env, no handles inherited.
8. Keep the process handle and `WaitForSingleObject` on a worker (event-driven, no 2 s poll) → `game-exit` event with exit
   code and run time; a non-zero exit or a new file in `Errors\` offers "Export diagnostics".
9. `launchBehavior`: `close` (quit 250 ms after a successful spawn), `minimize`, `tray`, `keep-open`.

Linux build (branch `feat/linux-wine`): step 7 runs `Ascension.exe` through a Wine runner (umu-run → wine → Steam Proton,
or a custom command; settings `wineRunner` / `wineCommand` / `winePrefix` / `wineDxvkHudOff`) after a `runner` step that
fails with `no_runner` / `bad_runner_command`; step 1's process check reads `/proc`. Details and what is unverified:
`docs/systems/LINUX.md`.

### 2.7 Profile switch (pristine / HD)
- Header selector "Standard | Ultra-HD"; each profile has its own folder, state, toggles and play button. Switching never
  moves files; it only changes `activeProfile`. Disabled while an operation or the game runs.
- Creating the second profile seeds by hard links from the first (§2.2), so the HD profile costs only the HD files.
- The `hd` profile also gets files with `profile:["hd"]` (Ultra-HD MPQs, DXVK build, `dxvk.conf`, optional ReShade as a
  component). The publisher refuses HD MPQs with `DBFilesClient\` entries (§4.4), same rule as `03-verify-client.ps1`.

### 2.8 Settings
File `%APPDATA%\Bronzebeard\Launcher\settings.json`; sanitised on load and on save; unknown keys dropped; invalid values
→ default; corrupt file copied to `settings.json.corrupt-<ts>` and defaults used; atomic write (tmp + fsync + rename).
Secrets (tokens) are **never** in this file.

| Key | Type / values | Default | CoA equivalent | Meaning |
|---|---|---|---|---|
| `schemaVersion` | int | 1 | — | settings migration |
| `language` | `en` (+ later locales) | `en` | language | UI language |
| `languageSelected` | bool | false | languageSelected | first-run language answered |
| `startPage` | `home`, `news`, `addons` | `home` | startPage | page at start |
| `launchBehavior` | `close`, `minimize`, `tray`, `keep-open` | `minimize` | launchBehavior (`close`) | after the game starts. Default differs on purpose: we watch the game process for exit/crash reports. |
| `autoLaunchAfterUpdate` | bool | true | autoLaunchAfterUpdate | Play continues into launch after an update |
| `rememberLogin` | bool | true | (rememberClient) | keep DPAPI session across runs |
| `lastAccountName` | string ≤ 32 | "" | — | prefill login field |
| `ascensionHdPatches` | bool | true | hdPatches | false → `-hd 0` |
| `clearCacheOnLaunch` | bool | false | clearCacheOnLaunch | delete `Cache\` before each launch |
| `graphicsCompatibility` | bool | false | graphicsCompatibility | `d3d9.dll` → `.DISABLED` (DXVK off) |
| `disableGraphicsEnhancements` | bool | false | disableGraphicsEnhancements | `dxgi.dll` → `.DISABLED` |
| `fixConfigRealmlist` | bool | true | — | §2.6 step 6 |
| `prefillAccountName` | bool | false | — | write `SET accountName` |
| `autoLogin` | bool | true | — | P21: Play logs the game in with a one-time ticket (§2.3.2); effective only while signed in |
| `autoEnterWorld` | bool | false | — | P21: after an automatic login, enter the last character |
| `extraLaunchArgs` | string[] from allow-list (`-console`, `-windowed`, `-d3d9`, …) | [] | — | extra args |
| `reducedMotion` | `system`, `on`, `off` | `system` | reducedMotion (bool) | honours Windows "animation effects" |
| `sound` | bool | true | sound | notification sounds |
| `theme` | `system`, `dark`, `light` | `dark` | — | colour scheme of the chosen direction |
| `uiScale` | 0.8–1.5 | 1.0 | — | on top of DPI scaling |
| `channel` | `stable`, `test` | `stable` | — | release channel (launcher follows it too) |
| `pinnedVersion` | version or null | null | — | stay on/roll back to one release (§3.9) |
| `activeProfile` | `pristine`, `hd` | `pristine` | — | |
| `profiles` | `{pristine:{path, components[]}, hd:{path, components[]}}` | `{}` | installPath | absolute normalised paths, optional components per profile |
| `libraryRoot` | path | `<drive>:\Games\Bronzebeard` | — | default parent for new profiles |
| `feedUrl` | https URL | from installer `feed.json` | (manifestUrl in config) | feed root |
| `feedCaPin` | sha256 or null | from `feed.json` | — | SHA-256 (hex) of a certificate the https feed **presents**; set = only that chain is accepted (leaf validated by rustls-webpki anchored at the matched certificate: name, validity, signatures; system roots not used), for every feed fetch, object download, the launcher-art sub-feed and the self-updater; null = system roots. For Caddy `tls internal` = the Caddy root, with `sign_with_root` (§5). `server/feed/ca-pin.ps1` prints it. |
| `realmEndpointOverride` | host or null | null | (realmlist in config) | bypass `realm.json` selection |
| `autoCheckUpdates` | bool | true | — | check on start + interval |
| `checkIntervalMinutes` | 15–1440 | 60 | (4 h, launcher only) | client + launcher check interval |
| `maxParallelDownloads` | 1–8 | 4 | (fixed 1) | concurrent object downloads |
| `bandwidthLimitKbps` | 0 = unlimited, ≥ 256 | 0 | — | shared token bucket |
| `allowHardLinks` | bool | true | (implicit) | seed/stage by hard link when possible |
| `autoUpdateLauncher` | bool | true | (always) | download launcher updates automatically; install asks unless idle at start |
| `notifyOnRelease` | bool | true | — | toast + badge on a new release |
| `logLevel` | `info`, `debug`, `trace` | `info` | — | |
| `dismissedNotices` | string[] | [] | addonCleanupDismissed | generic replacement |
| `window` | `{x,y,w,h,maximized}` | centred 1280×780 | — | restored on start |

CoA's `installPath`/`rememberClient` are replaced by `profiles`; `addonCleanupDismissed` by `dismissedNotices`. A
one-time import reads nothing from CoA's settings (D-010: CoA launcher is not used again).

**CVar presets** (optional, P16.4): the manifest may ship `config/cvar-presets.json` (`own`). On explicit user action
only, the launcher sets the listed `SET <cvar> "<v>"` lines in `WTF\Config.wtf` (backup first) — the in-launcher
replacement for `client/scripts/05-apply-ultra-cvars.ps1`.

### 2.9 Repair / verify
- **Verify** (read-only): full SHA-256 of every manifest file for the profile (parallel, bounded to `min(4, cores)`
  readers), report: OK / modified / missing / player toggles / unknown files in `Data\`.
- **Repair**: Verify, then restore every `managed`/`required` file that differs, re-download missing ones. A confirm
  dialog states exactly what will be reset: "restores renamed patches (`.DISABLED`) and replaced DLLs" (CoA "Do
  differently" 7). Player-owned paths are never touched. `user-editable` files are restored only if ticked
  individually. `seed` files are restored only if missing.
- **Foreign archive check** (P16.4, same rule as `03-verify-client.ps1`): any `*.MPQ` in `Data\` that is not in the
  manifest is listed; if it contains `DBFilesClient\` entries it is flagged **red** ("overrides client data; the server
  will disagree"). Offered actions: disable (rename to `.DISABLED`) or keep.
- Repair runs through the same transaction as an update (§3.7), so it is rollback-safe.

### 2.10 Addons
- Addons are **manifest components** (`optional:true`, `component:"addon.<id>"`, files under `Interface/AddOns/<Folder>/`),
  described in the manifest's `components[]` (title, description, category, dependsOn, default). Installing/removing an
  addon = toggling a component → plan → the same transactional apply. One engine instead of CoA's separate addon store.
- Dependency resolution with cycle detection; confirm when more than one component changes; refuse to remove a
  component another enabled one depends on.
- Ownership: files from a component are recorded in `state.json`; removal deletes only unmodified owned files and prunes
  empty dirs; modified owned files move to `.bronzebeard\preserved\<version>\…`.
- Unmanaged folders in `Interface\AddOns\` are listed under "Your addons" (`bb_client::addons`: `.toc` Title/Notes/
  Version/Author/Interface/deps/SavedVariables, colour escapes stripped; grouped by family, search, missing-dependency
  and out-of-date (≠ 30300) flags). On/off per character or all characters is written to
  `WTF\Account\<ACC>\<Realm>\<Char>\AddOns.txt` (`Name: enabled|disabled`, unknown lines kept; an existing
  account-level `AddOns.txt` is edited for "all") only while the game is closed and after a WTF backup; delete goes to
  the Recycle Bin (else `.bronzebeard\deleted-addons\`); add-on sets travel as `ATHA1.` share codes. If a new component's folder collides with an unmanaged folder, that component is blocked
  with "a folder with this name already exists" + "Replace (keep a backup)".
- "Open AddOns folder" creates it if needed. Addons are never auto-installed unless `components[].default` is true
  and this is the first install of the profile.

### 2.11 Launcher self-update
- `tauri-plugin-updater` reading `launcher/<channel>/update.json` from the feed (public part, no token), signed with the
  separate Tauri updater key; installer is the NSIS package, additionally Authenticode-signed (§6.6).
- Check at start (5 s delay) and every `checkIntervalMinutes`. Download in the background; install = quit + run the
  installer + relaunch, **blocked while an engine operation or the game runs**. Downgrade is refused unless the update
  JSON is marked `rollback:true` and signed (rollback of a bad launcher).
- If a client manifest's `minimumLauncherVersion` > running version → Play shows `Blocked: Launcher update required`
  and the launcher update is offered first (CoA §2.1 parity).

### 2.12 Logs and diagnostics export
- Logs: `%LOCALAPPDATA%\Bronzebeard\Launcher\logs\launcher-YYYYMMDD.jsonl` (structured: ts, level, target, op-id, msg),
  14 days / 50 MB cap. Tokens, passwords and the `Authorization` header are redacted at the logging layer.
- "Export diagnostics" → `Bronzebeard-diagnostics-<ts>.zip` on the Desktop containing: last 3 log files, redacted
  settings, `state.json` and any `transaction.json` of each profile, last verify report, feed/realm reachability test,
  OS build, CPU/RAM, GPU + driver (DXGI), free space per volume, launcher + release versions, newest 3 files of
  `<profile>\Errors\` and `<profile>\Logs\`. A preview lists the contents before saving. Nothing is uploaded.
- "Copy summary" puts a 10-line text summary on the clipboard.

---

## 3. Update pipeline

### 3.1 Data flow
```
release.toml + layer folders ──bb-publish──▶ feed/objects/<sha256>   (new hashes only)
                                         └─▶ feed/releases/<ver>/manifest.json + .sig
                                         └─▶ feed/channels/<channel>.json + .sig   (written LAST)
launcher: fetch channel → verify sig → anti-rollback check → plan → download objects → verify → stage → apply → commit
```

### 3.2 Feed layout (static files)
| Path | Auth | Cache-Control | Content |
|---|---|---|---|
| `channels/stable.json`, `channels/test.json` (+ `.sig`) | token | `no-store` | full copy of the current release manifest for that channel |
| `releases/<version>/manifest.json` (+ `.sig`) | token | `immutable, max-age=31536000` | every release ever published (kept for rollback) |
| `objects/<sha256>` | token | `immutable, max-age=31536000` | raw file bytes, no compression, Range supported |
| `realm/realm.json` (+ `.sig`) | token | `no-store` | §2.4 |
| `news/news.json` (+ `.sig`) | none | `no-store` | §2.5 |
| `launcher/<channel>/update.json`, `launcher/files/*` | none | `no-store` / immutable | Tauri updater feed |
| `keys/feed-keys.json` | none | `no-store` | informational list of key ids (trust comes only from the pins in the binary) |
| `channels/<channel>.scheduled.json` (+ `.sig`) | token | `no-store` | pre-download (§3.13): the channel's next release, signed with a future `goLive`; absent when nothing is scheduled |

### 3.3 Manifest schema (`schema: 1`)
```json
{
  "schema": 1,
  "product": "bronzebeard-client",
  "channel": "stable",
  "version": "1.0.0",
  "sequence": 17,
  "createdAt": "2026-11-20T18:04:11Z",
  "expiresAt": null,
  "minimumLauncherVersion": "0.3.0",
  "previousVersion": "0.9.4",
  "rollbackOf": null,
  "requires": { "dbcSet": "<sha256 of the sorted DBC set>", "serverCore": "<bronzebeard/main commit>" },
  "clearCache": true,
  "notes": "Markdown release notes",
  "components": [
    { "id": "addon.questie", "title": "Questie", "description": "…", "category": "quests",
      "default": false, "dependsOn": [], "profiles": ["pristine", "hd"] },
    { "id": "hd.reshade", "title": "ReShade preset", "default": false, "dependsOn": [], "profiles": ["hd"] }
  ],
  "files": [
    { "path": "Ascension.exe", "size": 7694848, "sha256": "…", "mode": "required", "origin": "own" },
    { "path": "Data/patch-BB.MPQ", "size": 1234567, "sha256": "…", "origin": "own" },
    { "path": "Data/Patch-ZZ20.MPQ", "size": 987654321, "sha256": "…", "origin": "thirdparty", "profile": ["hd"] },
    { "path": "dxvk.conf", "size": 512, "sha256": "…", "mode": "user-editable", "origin": "thirdparty" },
    { "path": "Interface/AddOns/Questie/Questie.toc", "size": 900, "sha256": "…", "optional": true,
      "component": "addon.questie", "origin": "thirdparty" }
  ],
  "deletes": [
    { "path": "Data/patch-OLD.MPQ", "sha256": ["…"], "force": false }
  ]
}
```

Top-level fields:
| Field | Rule |
|---|---|
| `schema` | must be `1`; other values → "launcher too old" |
| `product` | must be `bronzebeard-client` |
| `channel` | must equal the channel requested (stops a test manifest being served as stable) |
| `version` | semver `MAJOR.MINOR.PATCH[-pre]`; unique per feed |
| `sequence` | integer, strictly increasing per channel; anti-rollback (§3.4) |
| `createdAt` / `expiresAt` | RFC 3339 UTC; if `expiresAt` set and passed → refuse ("feed stale") |
| `minimumLauncherVersion` | semver or absent (§2.11) |
| `previousVersion`, `rollbackOf` | informational; `rollbackOf` set when this release re-publishes older content |
| `requires` | `dbcSet` compared with `realm.json` (§2.4); `serverCore` shown in About |
| `clearCache` | delete `Cache\` once after this release is applied (WDB cache goes stale when server data changes) |
| `goLive` | optional RFC 3339 UTC; set on a scheduled release (§3.13): it is not applied before this time. Not serialised when absent |
| `gameExe` | optional `"Ascension.exe"` (default) or `"Atherion.exe"` (native 64-bit client, D-042): the executable Play starts. Recorded in `state.json`; a per-profile `gameExe` setting overrides it. Any other value → reject. Not serialised when absent |
| `notes` | ≤ 64 KiB Markdown |
| `components[]` | ids `^[a-z0-9][a-z0-9._-]{0,63}$`, unique, acyclic `dependsOn` |
| `files[]` | 1 – 200 000 entries, sorted by path (byte order) |
| `deletes[]` | explicit retirements (§3.10) |
Unknown top-level fields are ignored (forward compatibility); unknown **file** fields → reject (safer).

File entry fields:
| Field | Required | Rule / meaning |
|---|---|---|
| `path` | yes | relative, `/`-separated, printable ASCII, ≤ 220 chars; no `\`, `.`/`..` segments, empty segments, `:*?"<>|`, control chars, trailing dot/space, Windows reserved names (CON, PRN, AUX, NUL, COM1–9, LPT1–9, with any extension); unique **case-insensitively**; no path is both file and dir prefix (CoA §2.1 parity) |
| `size` | yes | 0 ≤ size ≤ 2^53−1 |
| `sha256` | yes | 64 lowercase hex |
| `mode` | no | `managed` (default): must match; updated and repaired; player `.DISABLED` toggles honoured for `*.MPQ`/`*.dll`. `required`: like managed, toggles and local DLL replacements **not** honoured (`Ascension.exe`, `Extensions.dll`; CoA's Extensions.dll rule). `user-editable`: installed if missing; updated only if the local file still equals the previously installed hash; otherwise kept + warning. `seed`: installed only if missing, never updated, repaired only if missing. |
| `optional` + `component` | no | file belongs to an optional component; installed only if the component is enabled for the profile |
| `profile` | no | array of profile ids; absent = all profiles |
| `origin` | yes | `own` / `client` / `thirdparty` (§1.3) |
| `linkable` | no | default true; false = never hard-link (file written by the game at runtime) |

Protected paths — a manifest containing any of these is rejected (by the publisher and by the launcher):
`WTF/`, `Cache/`, `Logs/`, `Errors/`, `Screenshots/`, any `SavedVariables/` segment, any `realmlist.wtf`, `.bronzebeard/`,
`.coa-launcher/`, any dot-file or dot-dir. Unlike CoA, `Interface/` is **allowed** (we ship UI fixes and addons), but
`Interface/AddOns/<Folder>/` files must belong to a component **or** the folder must be listed by the publisher as a
core addon (mode `managed`); runtime logs (`MemoryBridge.log`, `Ascension_d3d9.log`, `*.log`) are dropped by the
publisher. `Ascension.exe` and `Extensions.dll` must be present; a release with `gameExe: "Atherion.exe"` needs only `Atherion.exe` (D-042).

Fetch limits (CoA §2.1 parity): `no-store`, no redirects, 30 s timeout, 32 MiB body cap, 404 → "no release published
yet", 401/403 → login, 429/5xx → "feed busy", offline fallback to `state.json`.

### 3.4 Signatures and trust
- Detached signature file `<file>.sig`: `{"schema":1,"alg":"ed25519","keyId":"bb-feed-2026a","sig":"<base64 64 bytes>"}`.
  The signature covers the **exact bytes** of the JSON file as downloaded (no canonicalisation step to get wrong).
- Same scheme signs channel/release manifests, `realm.json` and `news.json`.
- The launcher binary pins 1–2 public keys `{keyId → 32-byte key}` (compiled in from `launcher/keys/feed-keys.pub.json`).
  Unknown keyId or bad signature → refuse, show "release signature invalid", log the keyId. Key rotation = launcher
  release that pins old + new key → publisher switches to the new key → next launcher release drops the old one.
- Anti-rollback / freeze: the launcher stores `highestSequence[channel]` in `%APPDATA%\Bronzebeard\Launcher\trust.json`.
  A manifest with a lower sequence is refused unless the user pinned that exact version (§3.9). A real rollback is
  published as a **new** sequence with old content (`rollbackOf`), so it passes this check.
- Objects need no signature: each is bound by its SHA-256 inside a signed manifest.
- TLS is still required (it protects the feed token). Signature checking does not depend on TLS.

### 3.5 Plan (check)
Input: verified manifest M, profile P (filter by `profile`, enabled `components`), previous `state.json` S, mode
(`update` | `repair` | `verify`), offline flag. Output: `Plan {add[], replace[], delete[], keep[] (with reason), warnings[],
downloadBytes, stageBytes, needsUpdate}`.

1. Recover any unfinished transaction (§3.8); prune `.part` files whose hash is not in the plan.
2. For each target file T in M∩P:
   - **Fast path** (mode `update`, not `required`): S has T with the same sha256 and the local file's size, last-write
     time, change time and NTFS file id all equal S's fingerprint → up to date. (CoA uses size+mtime+ctime; file id
     additionally catches a replaced file with restored times.)
   - **Slow path**: size equal and full SHA-256 equal → up to date; refresh fingerprint.
   - Player keeps (mode `update` only): `X.MPQ` missing and `X.MPQ.DISABLED` present (or the reverse) → keep (toggle);
     `d3d9.dll`/`dxgi.dll` missing with `.DISABLED` present → keep (also in repair when the matching setting is on);
     `d3d11.dll` missing with `.DISABLED` present → keep in update and repair (always disabled, launch step 3);
     any other `*.dll` (not `required`) with a different hash → keep "player customisation"; `user-editable` differing
     from S's hash → keep.
   - Otherwise → `add` (missing) or `replace` (differs).
3. Obsolete: files in S's owned set but not in M∩P → `delete` only if unmodified (hash = S's hash); modified → move to
   `preserved\`. Toggled MPQs and custom DLLs are kept on update.
4. `deletes[]` entries → `delete` if the local hash is in the listed hashes (or `force:true`); else warning.
5. Sources for each needed hash, in order: object already in `downloads\` → an identical file elsewhere in this
   profile or a sibling profile on the same volume (hard link / copy; a renamed file costs no download) → feed.
6. Space: `downloadBytes + stageBytes (0 when hard links work) + 512 MiB margin` ≤ free space on the profile volume;
   otherwise refuse with exact numbers before downloading anything.

### 3.6 Download
| Property | Value |
|---|---|
| Unit | one unique `sha256` (deduplicated); file `.bronzebeard\downloads\<sha256>.part` |
| Concurrency | `maxParallelDownloads` (default 4, 1–8), one tokio semaphore; scheduled largest-first so the long MPQs start early |
| Bandwidth | optional shared token bucket (`bandwidthLimitKbps`) |
| Transport | rustls, HTTP/1.1 or HTTP/2, `Accept-Encoding: identity` (reject any `Content-Encoding`), no redirects, `Authorization: Bearer <feedToken>` |
| Resume | `.part` < size → re-hash the prefix, then `Range: bytes=<len>-`; require 206 with exactly `Content-Range: bytes <len>-<size-1>/<size>`; a 200 restarts at 0; `.part` > size → delete; = size → verify |
| Hashing | streaming SHA-256 while writing (no second read; CoA re-reads every file); fsync; on match rename `.part` → `<sha256>.obj` |
| Timeouts | connect 15 s, first byte 30 s, stall watchdog 30 s reset per chunk |
| Retries | 5 attempts per object, backoff 1, 2, 4, 8, 16 s ± 20 % jitter; hash mismatch deletes the `.part` and retries from 0 |
| Fatal (no retry) | 401/403 (→ login), 404 on an object ("feed incomplete" — publisher ordering bug), disk full, bytes beyond `size` |
| Progress | events every 200 ms: `{phase, bytesDone, bytesTotal, filesDone, filesTotal, rateBps (EWMA 5 s), etaSec, current[]}` |
| Pause | cancels in-flight requests and keeps `.part`; not allowed in `Applying`/`Committing` |

### 3.7 Transactional apply
Directory `.bronzebeard\`: `state.json`, `transaction.json`, `downloads\`, `stage\`, `backup\`, `preserved\`,
`realmlist-backups\`, `config-backups\`. All JSON written atomically (tmp → fsync → rename → fsync dir).

Engine state machine:
```
Idle ─check─▶ Checking ─▶ Planned ──(needsUpdate=false)──▶ Idle
                             │ start
                             ▼
                        Downloading ◀──resume── Paused
                             │ all objects verified        ╲ error → Failed(nothing applied) → Idle
                             ▼
                          Staging  (hard link obj → stage/<n>, copy fallback; verify size)
                             │ beforeApply hook: game not running, no other op
                             ▼
                          Applying (journal phase=applying)
                             │ ok                     ╲ error → RollingBack → RolledBack → Idle (error shown)
                             ▼
                          Committing (state.json.new, journal phase=committed, rename state)
                             ▼
                          Cleanup (delete backup/, stage/, used .obj) → Idle
```

`transaction.json`:
```json
{ "schema": 1, "id": "<uuid>", "phase": "applying", "fromVersion": "0.9.4", "toVersion": "1.0.0",
  "createdDirs": ["Interface/AddOns/Questie"],
  "entries": [ { "n": 0, "path": "Data/patch-BB.MPQ", "op": "replace", "existed": true, "sha256": "…" },
               { "n": 1, "path": "Data/patch-OLD.MPQ", "op": "delete", "existed": true } ] }
```
Apply order: write journal (phase `applying`) → create dirs → for each entry in order: if target exists, rename it to
`backup\<n>`; for add/replace rename `stage\<n>` → target → write `state.json.new` (manifest + fingerprints + owned set
+ components) → journal phase `committed` → rename `state.json.new` → `state.json` → cleanup → delete journal.
Renames use `MoveFileExW` (same volume); a locked target is retried 3× at 500 ms, then the whole transaction rolls back.

### 3.8 Crash recovery (runs at start and before every check)
| Journal found | Action |
|---|---|
| none | nothing |
| `phase: applying` | for entries in reverse: if `backup\<n>` exists → remove any file at target, rename backup back; else if `existed:false` and target exists → delete target. Remove `createdDirs` that are empty. Delete journal. Result: exactly the old release. |
| `phase: committed` | finish: rename `state.json.new` if still present, cleanup, delete journal. Result: exactly the new release. |
| unreadable | stop, show "repair needed", keep everything; Repair rebuilds from a full verify. |
Each step is idempotent so recovery may itself crash and run again.

### 3.9 Channels, versions, rollback
- Channels `stable` and `test`. The publisher publishes to `test`; `promote` copies a test release to `stable` as a new
  `stable` sequence (same `version`, re-signed with `channel:"stable"`).
- Server-side rollback (all launchers): `bb-publish rollback --channel stable --to 0.9.4` publishes the 0.9.4 file list as
  a new sequence with `rollbackOf:"0.9.4"`; objects already exist, so it costs nothing. Every launcher sees it as a normal
  update (only changed files move).
- Client-side pin (one PC): `pinnedVersion` makes the launcher fetch `releases/<version>/manifest.json` instead of the
  channel and stop auto-updating; UI "Version history" lists releases with notes and "Install this version".
- Releases are never deleted by default; `bb-publish gc` removes only objects unreferenced by every kept release and
  needs `--keep N` explicitly.

### 3.10 Keeping player changes, retiring files
| Data | Rule |
|---|---|
| `WTF\` (Config.wtf, account/character SavedVariables, AddOns.txt) | never in a manifest; launcher edits only realmlist lines (§2.6.6) and explicit CVar presets, each with backup |
| `Interface\AddOns\<user folder>` | untouched; listed as "Your addons"; collisions handled per §2.10 |
| files the player added inside a managed addon folder | untouched (not in the owned set) |
| `Cache\` | never in a manifest; cleared only by setting, manual action, or `clearCache` release flag |
| `Screenshots\`, `Logs\`, `Errors\` | untouched; read by diagnostics export only |
| `*.MPQ.DISABLED`, `d3d9/dxgi.dll.DISABLED`, custom DLLs | kept on update, restored by repair (with confirmation) |
| `d3d11.dll.DISABLED` | always kept (update and repair); the launch step renames a fresh `d3d11.dll` to it |
| retired files | removed via `deletes[]` or the obsolete rule, only when unmodified; modified → `preserved\` |
| uninstall of a profile | removes owned files + `.bronzebeard\`; asks separately for WTF/Screenshots/AddOns (default keep) |

### 3.11 Events and commands (UI ↔ core)
Tauri commands (typed, every one in the capability allow-list, inputs validated in Rust): `bootstrap`, `settings_get/
save`, `wizard_probe_folder`, `profile_create/adopt/remove`, `engine_check`, `engine_update`, `engine_pause/resume`,
`engine_verify`, `engine_repair`, `components_set`, `play`, `open_folder(kind)`, `open_external(key)` (https URLs from a
fixed table only), `auth_login/logout/session`, `realm_status`, `news_get`, `launcher_check/install`,
`diagnostics_export`. Events: `engine-progress`, `engine-state`, `game-state`, `realm-status`, `launcher-update`,
`notice`. Errors are typed `{code, message, details?}` (codes listed in `bb-update::Error`).

### 3.12 Improvements over CoA (explicit)
| Area | CoA v0.7.6 | Bronzebeard |
|---|---|---|
| Manifest integrity | HTTPS only, no signature (CoA §2.1) | ed25519 detached signature, pinned keys, rotation, channel binding |
| Rollback / freeze protection | none | monotonic `sequence`, `expiresAt`, explicit pin for downgrades |
| Rollback | not offered | every release kept; server-side rollback in one command; per-PC version pin |
| Channels | one (`latest.json`) | `stable` / `test` + promote |
| Download parallelism | sequential, one file at a time (CoA §2.4) | bounded parallel (default 4), largest-first scheduling, bandwidth limit |
| Hashing | download, then re-read whole file to hash | streaming hash during download; resume re-hashes only the prefix |
| Delta by hash | dedupe within one download only | also reuses identical files already on disk (renames, sibling profiles, adopted source) |
| Adoption | needs empty / own folder | seeds from an existing client read-only via hard links, no 43 GB re-download |
| Profiles | none (HD = one `-hd 0` flag) | pristine + HD profiles sharing data via hard links |
| Addons | separate engine, local catalog shipped in launcher (empty) | components inside the signed manifest, same transactional engine |
| Cache | manual / on every launch | plus automatic one-time clear when a release changes server data |
| Client/server match | none | `requires.dbcSet` vs `realm.json` warning |
| Realm address | fixed in config | signed `realm.json` with LAN/tailnet endpoint auto-selection |
| Game process tracking | `tasklist` + 2 s PID poll | process handle wait + ToolHelp snapshot, exit code, crash prompt |
| Fast-path check | size+mtime+ctime | plus NTFS file id |
| Diagnostics | none | one-click redacted zip, structured logs |
| Foreign data check | none | flags foreign MPQs overriding `DBFilesClient\` |
| Binary size / runtime | Electron (~150+ MB, Chromium bundled) | Tauri (system WebView2), target installer < 15 MB |

### 3.13 Pre-download (scheduled releases, 2026-11-17)
Players download the next patch before release day and it is applied the moment it goes live.
- **Feed.** `bb-publish build <release.toml> --go-live <ISO 8601>` signs the release as usual (next channel `sequence`,
  `goLive` set) and writes only its objects and `channels/<channel>.scheduled.json` (+ `.sig`). The channel pointer,
  `history/` and `releases/<v>/` are untouched until go-live. One scheduled release per channel.
- **Old launchers** fetch only `channels/<channel>.json` (and `releases/<v>/` for a pin), so they never see a scheduled
  release; once the channel pointer carries it, `goLive` is an unknown top-level field to them (ignored, §3.3).
- **Launcher.** After the channel pointer, it fetches the scheduled pointer and accepts it only when the signature is valid,
  it is bound to the channel and product, carries `goLive`, its version is newer (semver) than the channel's release and its
  sequence is not below `highestSequence["<channel>.scheduled"]` (own anti-rollback key; the channel's key is not raised). A
  404 = nothing scheduled; any other failure is logged and ignored (the check still succeeds). Pinned versions and the
  launcher-art sub-feed never use it.
- **Before go-live** the profile plans the scheduled release and downloads the objects it needs into
  `.bronzebeard/downloads/<sha256>.obj` (§3.6: streaming SHA-256, resumable `.part`, shared bandwidth limit incl. "while
  playing", pause/resume), recorded in `.bronzebeard/predownload.json`. Nothing is staged into the game folder and
  `state.json` is untouched, so the game cannot load unreleased content. It runs in its own slot (Play stays available); an
  update/repair pauses it and it resumes afterwards; `prune_parts` keeps its `.part` files. Setting
  `autoPredownload` (default on, with `backgroundDownloads` and the update window) starts it automatically; the game page
  offers it with a button.
- **Go-live.** "Now" = the earlier of the PC clock and the feed's `Date` header (a clock set forward never applies early).
  At or after `goLive` the scheduled release *is* the channel's current release for this launcher; the scheduler wakes at
  `goLive` (+2 s) and the normal update applies it: every object is `Source::Downloaded`, so nothing is downloaded and no
  update window applies. If the owner moves the channel pointer to that version first, the same objects are used.
- **Publisher go-live.** `bb-publish go-live --feed <dir>` (any time, idempotent; e.g. Task Scheduler at `goLive`) copies the
  scheduled bytes + signature to `releases/<v>/`, `history/<ch>/<seq>.json` and `channels/<ch>.json` (last), then removes
  the scheduled pointer — no key needed. If the channel got a newer sequence since (a hotfix), `--key` re-signs it as the next
  sequence. `unschedule --channel <ch>` cancels (pointer kept as `channels/.cancelled/<ch>-<seq>.json`, the sequence is never
  reused); launchers discard the downloaded objects on their next check. A regular release with a higher version makes the
  scheduled one stale (ignored by launchers, reported by `verify`, cancelled by `go-live`). `sync` deletes a scheduled pointer
  on the target that the source no longer has.
- **Limits.** The downloaded objects are raw content on the player's disk before go-live (hash-named, outside the game
  folder); someone who extracts them by hand can read them early. Server-side content must still be enabled at go-live.

---

## 4. Publisher tool (`bb-publish`)

### 4.1 Location
- Rust binary crate `launcher/crates/bb-publish/` (same workspace, shares `bb-manifest`/`bb-sign`, builds for Windows
  and Linux).
- Release definitions and wrappers in `tools/publish/`: `releases/<version>.toml` (or one `release.toml` edited per
  release), `publish.ps1` (Windows), and `server/scripts/90-publish.sh` (Linux/prod, P17) calling the same binary.

### 4.2 Input: release definition
```toml
schema = 1
version = "1.0.0"
channel = "test"
minimumLauncherVersion = "0.3.0"
clearCache = true
notes_file = "notes/1.0.0.md"
requires.dbcSet = "auto"        # computed from server DataDir/dbc listing given below
dbc_dir = "\\\\wsl$\\Ubuntu-24.04\\home\\bronzebeard\\bb-runtime\\run\\data\\dbc"

[[layer]]                        # later layers override earlier ones
source = "E:/Bronzebeard/game/client"           # pristine snapshot, read-only
origin = "client"
exclude = ["WTF/**", "Cache/**", "Logs/**", "Errors/**", "Screenshots/**", "**/realmlist.wtf", ".coa-launcher/**",
           "CLIENT-RELEASE.json", "README.txt"]

[[layer]]
source = "E:/Bronzebeard/build/client-overlay/1.0.0"   # output of repo scripts: patched exe, patch-BB.MPQ, …
origin = "own"

[[layer]]
source = "E:/Bronzebeard/game/hd-pack/2.0"
origin = "thirdparty"
profile = ["hd"]

[modes]                          # glob → mode / linkable
"Ascension.exe" = "required"
"Extensions.dll" = "required"
"dxvk.conf" = "user-editable"

[[component]]
id = "addon.questie"; title = "Questie"; source = "E:/Bronzebeard/addons/Questie"; origin = "thirdparty"
target = "Interface/AddOns/Questie"; default = false

[[delete]]
path = "Data/patch-OLD.MPQ"; sha256 = ["…"]
```
The layered input avoids copying the 43 GB client per release; the "release folder" is the folder holding this file.

### 4.3 Commands
| Command | Does |
|---|---|
| `keygen --key-id bb-feed-2026a --out <secrets dir>` | new ed25519 key pair; private key DPAPI-encrypted (Windows) or passphrase-encrypted (scrypt + XChaCha20-Poly1305, Linux); prints the public key for `launcher/keys/feed-keys.pub.json` |
| `build <release.toml> --feed <dir> [--dry-run] [--public]` | hash layers (cache `.publish-cache.json` keyed by path+size+mtime+file id), merge, validate (§4.4), copy new objects, write release manifest + sig, update channel pointer last |
| `diff <release.toml\|version> [--against <version>\|--channel test]` | table + JSON: added / changed / removed / mode changes / origin counts / new object bytes |
| `promote --from test --to stable --version X` | re-sign X for stable with next stable sequence |
| `rollback --channel stable --to X` | publish X's file list as a new sequence, `rollbackOf: X` |
| `build <release.toml> --feed <dir> --key <k> --go-live <ISO 8601>` | pre-download (§3.13): objects + `channels/<ch>.scheduled.json` only; refuses a past time or a second scheduled release on the channel |
| `go-live --feed <dir> [--channel ch] [--key k]` | move a scheduled release onto its channel once `goLive` has passed (exact signed bytes; `--key` only if the channel moved since); prints "goes live at …" otherwise |
| `unschedule --feed <dir> --channel ch` | cancel a scheduled release |
| `verify --feed <dir> [--deep]` | every manifest signature valid, every referenced object present (deep: re-hash); scheduled pointers: `goLive` present, newer than the channel, version not yet published |
| `list --feed <dir>` | releases per channel with sequence, date, size |
| `gc --feed <dir> --keep N [--dry-run]` | remove unreferenced objects |
| `sign-file <realm.json\|news.json>` | sign the auxiliary files |
| `sync --feed <dir> --to <rsync/ssh target>` | upload objects → releases → aux files → channel pointers (in that order, so no client ever sees a manifest whose objects are missing) |
`--dry-run` writes nothing and prints the same report as a real run, plus "would upload N objects, X GB".
Exit codes: 0 ok, 1 validation error, 2 IO, 3 signing, 4 feed inconsistent.

### 4.4 Validation (publisher refuses on any)
Path rules and protected paths (§3.3); case-insensitive duplicates across layers that are not intended overrides
(override needs the later layer — warn listing each override); unclassified `origin`; `--public` with non-`own`;
missing `Ascension.exe`/`Extensions.dll`; any `profile:["hd"]` or `thirdparty` MPQ with `DBFilesClient\` entries (via
the pinned mpqcli v0.12.0, D-017a — and the listing is recorded in the publish report); `own` MPQ changing DBCs whose set
≠ `dbc_dir` (client/server DBC must match, CLAUDE.md §3.3); component dependency cycles; version not greater than the
channel's current version (unless `rollback`/`promote`).

### 4.5 Key management
- Feed signing key, Tauri updater key and the code-signing certificate live in `E:\Bronzebeard\secrets\signing\`
  (outside the repo, like `secrets\linux-user.txt`, D-016), plus one offline backup (USB) recorded in HUMAN_GATES when
  created. `.gitignore` already excludes secrets; the publisher refuses to read a key from inside a git work tree.
- Signing happens on the owner's main PC. The prod server (P17) receives already-signed files via `sync` and never
  holds the private key.
- Public keys are committed (`launcher/keys/`).

---

## 5. Feed host

| Stage | Host | Reachability | TLS | Auth |
|---|---|---|---|---|
| Now (P16.3–P16.6) | Caddy 2 (Windows binary, run as a service) on the owner's main PC, root `E:\Bronzebeard\feed\` (outside repo) | LAN + Tailscale | Preferred: Tailscale MagicDNS name `https://<host>.<tailnet>.ts.net` with Caddy's built-in Tailscale certificate support (real certificate, same URL on LAN and away). Fallback (implemented + tested 2026-11-14, `docs/evidence/P16-L3-feed-ca-pin.txt`): `tls internal` with `tls { issuer internal { sign_with_root } }` (Caddy's default chain is leaf + a 7-day intermediate and never shows the root; with `sign_with_root` it is leaf + 10-year root), launcher pins that root via `feedCaPin` (`server/feed/ca-pin.ps1`). Tailscale certificate: not tested — Tailscale is not installed on the owner PC and needs the tailnet's "HTTPS certificates" switch (owner); the pinned `tls internal` path covers LAN + tailnet without it. Today's Caddyfile still serves plain http on loopback/LAN (§2.8 http rule); switching the site to https is an owner step (RUNBOOK §9). | static per-device bearer tokens (from `E:\Bronzebeard\secrets\feed-tokens.env`) checked by a Caddy `header` matcher on everything except `/launcher/*`, `/news/*`, `/keys/*`; revoke by removing a line |
| P16.5 | same | same | same | Caddy `forward_auth` to `bb-api` `/v1/feed/authorize`, which validates feed tokens issued at login |
| P17 | production Linux server; Caddy + `bb-api` as systemd units | tailnet only while the feed holds client files (D-011); 443 public only for `own`-only feeds after P17.6 | Let's Encrypt or tailnet cert | forward_auth |

Caddy requirements: `file_server` with Range, **no** `encode` on `objects/*`, the Cache-Control headers of §3.2,
access log without query strings, rate limit on 401s (P17). Windows firewall: allow 443 only on the LAN and Tailscale
interfaces. The worldserver/authserver ports are separate (CLAUDE.md §7).

---

## 6. Architecture and stack

### 6.1 Decision: **Tauri 2** (Rust core + web UI) — to be recorded as a D-entry in P16.2
| Option | For | Against | Verdict |
|---|---|---|---|
| **Tauri 2** | small binary using the system WebView2 (built into Windows 11); Rust core is ideal for a downloader/verifier/applier with exact control of Win32 (DPAPI, `MoveFileExW`, process handles, hard links); engine crates reused by the Linux publisher; capability-based IPC allow-list; signed updater plugin | WebView2 must exist (installer bootstraps it on Windows 10); two languages (Rust + TS) | **chosen** — no concrete blocker found |
| Electron (CoA's stack) | known reference behaviour | 150+ MB, Node in main process, engine not reusable in a Rust/Linux publisher, would look and feel like CoA | rejected |
| .NET 8 WPF / WinUI 3 | native Windows, good DPAPI | custom art-heavy UI is laborious; publisher on Linux needs .NET too; larger runtime | rejected |
| Pure-Rust UI (egui/iced/Slint) | one language | rich themed UI (fonts, motion, Markdown news) much harder | rejected |

Main crates: `tokio`, `reqwest` (rustls), `sha2`, `ed25519-dalek`, `serde`/`serde_json`, `semver`, `windows` (DPAPI,
file id, ToolHelp, CreateProcessW), `zeroize`, `tracing` (+ JSON appender), `thiserror`; Tauri plugins:
`single-instance`, `updater`, `opener` (https only), `window-state`. UI: **Svelte 5 + TypeScript + Vite**, no runtime
CSS framework, fonts and images bundled locally (offline, strict CSP).

### 6.2 Folder layout
```
launcher/
├── Cargo.toml                 workspace
├── README.md
├── keys/feed-keys.pub.json    pinned public keys (committed)
├── crates/
│   ├── bb-manifest/           schema types, path rules, validation, parse limits
│   ├── bb-sign/               ed25519 sign/verify, .sig format, key files (DPAPI / passphrase)
│   ├── bb-update/             planner, downloader, stager, applier, journal, recovery, state.json
│   ├── bb-client/             folder validation, adoption/seeding, realmlist + Config.wtf writer, graphics toggles,
│   │                          cache clear, foreign-MPQ scan, launch + process watch (Windows-only parts cfg-gated)
│   ├── bb-api-client/         HTTPS API client, DPAPI session store
│   ├── bb-testkit/            in-process HTTP feed with fault injection, fixture release builder, fake Ascension.exe
│   └── bb-publish/            publisher CLI (§4)
├── src-tauri/                 app shell: commands, events, settings, tray, updater, capabilities/*.json
├── ui/                        Svelte app (src/, assets/fonts, assets/art, i18n/)
├── assets-src/                original art sources (SVG) + PROVENANCE list
├── installer/                 NSIS template, feed.json template
└── tests/e2e/                 end-to-end scenarios (§6.4)
server/api/                    bb-api (Rust, axum) — P16.5, contract §2.3.1
tools/publish/                 release definitions, notes, publish.ps1
```
Runtime locations: settings/session/trust `%APPDATA%\Bronzebeard\Launcher\`; logs/WebView data
`%LOCALAPPDATA%\Bronzebeard\Launcher\`; app identifier `bronzebeard.reborn.launcher`; single-instance lock; UI served
from Tauri's asset protocol; CSP `default-src 'self'; img-src 'self' data:; connect-src ipc: http://ipc.localhost`.

### 6.3 Security rules for the shell
Every command checks inputs in Rust (paths canonicalised, must be inside a profile or a user-picked folder); no generic
`fs`/`shell` plugin exposed to the UI; external URLs from a fixed table; navigation and new windows denied; no remote
content loaded into the WebView (news is data rendered by our components).

### 6.4 Testing
| Level | What | Tool |
|---|---|---|
| Unit — manifest | every path rule (incl. reserved names, case dupes, file/dir clash), size/hash/field limits, unknown fields, protected paths | `cargo test` + `proptest` fuzzing of path validator and parser |
| Unit — sign | good sig, flipped byte, wrong keyId, wrong channel, lower sequence, expired | `cargo test` |
| Unit — plan | fast/slow path, each player-keep rule, required DLL restore, user-editable/seed, obsolete modified vs unmodified, `deletes`, components on/off, profile filter, sibling-profile reuse, space check | table-driven tests on a temp dir |
| Unit — download | resume, 200-instead-of-206, bad Content-Range, Content-Encoding, oversize, stall, 5xx then ok, 401, 404, hash mismatch then ok, parallel limit respected, bandwidth cap | `bb-testkit` fault-injecting server |
| Unit — apply/recovery | failpoint after **each** step of §3.7 (feature `failpoints`), then recovery → tree equals exactly old or exactly new release (hash compare); locked target → rollback; copy fallback when hard links fail | `cargo test --features failpoints` |
| Unit — client | realmlist rewrite (CRLF/LF, multiple lines, read-only, missing files, locale dirs), Config.wtf fix, toggles, cache clear refuses reparse points, folder validation table | `cargo test` |
| Integration — publisher | build → verify → diff → promote → rollback → gc on fixture layers; `--public` refusal; DBC rule with a fixture MPQ | `cargo test -p bb-publish` |
| E2E (CI, synthetic data only, never client files) | E2E-0: publish fixture v1 → launcher core installs into temp profile → publish v2 → update → corrupt + delete files → repair → rollback to v1 → kill mid-apply → restart recovers; fake `Ascension.exe` records argv/cwd/realmlist | headless engine driver + `tauri-driver` smoke of the UI |
| E2E (owner PC, real client) | E2E-1/2/3 in §8 P16.6 | manual run + evidence |
| UI | component tests with a mocked command bridge; keyboard-only and reduced-motion passes; contrast check of the chosen palette | `vitest`, Playwright on the Vite build |

### 6.5 CI
- Build matrix: Windows (launcher + publisher + tests), Linux (engine crates + publisher + tests). `cargo fmt --check`,
  `clippy -D warnings`, `cargo deny` (licences/advisories), `npm ci && npm run check && npm test`.
- Hosting: the working copy is a git repository (since P16.2) with **no remote**; where it is hosted is owner gate H9
  (HUMAN_GATES.md). Until then `launcher/ci.ps1` runs the CI steps locally (evidence `docs/evidence/P16.2-ci.txt`,
  `P16.6-ci.txt`, `P16.6-ci-completion.txt`); with GitHub: Actions on `windows-latest` / `ubuntu-latest`.
- Release job (manual trigger): build NSIS installer → Authenticode sign → Tauri updater sign → `bb-publish` writes
  `launcher/<channel>/update.json` → sync.

### 6.6 Code signing
- Private use now: a self-signed code-signing certificate (key in `secrets\signing\`), its public cert imported into
  "Trusted Publishers" + "Trusted Root" on each owner PC (human gate). Timestamped signatures (RFC 3161).
- Public later (only after P17.6): an OV certificate or Azure Trusted Signing. Recorded as a D-entry when decided.
- The Tauri updater signature is independent of Authenticode; both are checked.

---

## 7. UI / UX design direction

Shared frame for all directions: frameless window 1280×780 (min 1040×680), custom title bar (drag region, min/max/
close), keyboard reachable everything, visible focus rings, WCAG AA contrast for text, `prefers-reduced-motion` /
`reducedMotion` turns all motion into ≤ 150 ms fades, DPI 100–200 %. Pages: Home, News, Addons, Settings, Account,
(Diagnostics inside Settings). All art is **original** (made for this project, sources in `launcher/assets-src/`,
provenance listed); no Blizzard, Ascension or CoA logos, icons, fonts, screenshots or textures; fonts are SIL OFL and
bundled. The wordmark is "BRONZEBEARD" with the sub-line "Warcraft Reborn" set in our chosen type, not imitating any
game logo.

Main-screen skeleton (directions restyle it, B changes the centre):
```
┌──────────────────────────────────────────────────────────────── _ □ × ┐
│ [crest] BRONZEBEARD            Standard | Ultra-HD          account ▾ │
├────────┬──────────────────────────────────────────────┬───────────────┤
│ Home   │  hero art                                     │ Realm         │
│ News   │                                               │ ● Online 3 pl │
│ Addons │  News card · News card · News card            │ uptime 4 h    │
│        │                                               │───────────────│
│ Settings│                                              │ What's new    │
├────────┴──────────────────────────────────────────────┴───────────────┤
│ status line: v1.0.0 · stable · verified 2 min ago   [progress]  [ PLAY ]│
└───────────────────────────────────────────────────────────────────────┘
```

### Direction A — "Forge & Bronze"
| Aspect | Spec |
|---|---|
| Idea | Clan Bronzebeard as smiths: dark iron, hammered bronze, ember light. |
| Palette | iron-950 `#121416` (bg), iron-800 `#23272B` (panels), bronze-500 `#B0793B` (accent), bronze-300 `#D9A86A` (hover/headings), ember-400 `#F2793A` (progress/Play), ash-100 `#ECE6DC` (text), ash-400 `#9C958B` (muted), ok `#7FB069`, warn `#E3B23C`, err `#D2544B` |
| Type | headings **Cinzel** (OFL), body **Alegreya Sans** (OFL), numbers/logs **JetBrains Mono** (OFL) |
| Layout | skeleton as drawn; left rail is a vertical bronze strap with rivets; Play is a wide bronze ingot bottom-right. |
| Motion | progress bar = a bar of metal heating from dull bronze to ember-orange as bytes arrive; on "Ready" a single 400 ms hammer-strike pulse + spark burst on Play; ember particles drift slowly in the hero (≤ 30 particles, GPU-cheap, off under reduced motion). |
| Risk | warm-dark palette sits closest to CoA's dark brown (`#160e0d`, CoA §1); must keep iron-grey dominant to stay distinct. |

### Direction B — "Runeforged Stone" (recommended)
| Aspect | Spec |
|---|---|
| Idea | A dwarven hall carved in granite: cool stone, bronze trim, runes that glow when the forge-hall "wakes". |
| Palette | granite-950 `#0F1215` (bg), granite-800 `#1E242A` (panels), granite-600 `#38424B` (borders), bronze-400 `#C08A4E` (trim, headings), rune-400 `#4FD1C5` (active/progress/focus), rune-200 `#A7F0E8` (glow), frost-50 `#EEF2F4` (text), slate-400 `#8A96A1` (muted), ok `#6CCB8C`, warn `#E8B44C`, err `#E0625A` |
| Type | headings **Cinzel Decorative** for the wordmark only, **Cinzel** for headings, body **Inter** (OFL), mono **JetBrains Mono** |
| Layout | centre of Home becomes a large circular **rune dial** (vault-door motif) holding the Play control; 24 runes around the ring light one by one with progress (download → verify → apply each tint the ring differently); news as carved stone tablets in a row below; realm status as a "beacon" stone on the right that glows teal when online, dims when offline. |
| Motion | runes ignite with a 220 ms glow ease-out; on Ready the dial's inner ring rotates 30° and locks (500 ms, cubic-bezier(.2,.8,.2,1)) — the signature moment; hover lifts tablets 2 px with a soft shadow; idle: a slow (8 s) light sweep across the bronze trim. Reduced motion: runes fade in, no rotation. |
| Why recommended | most distinct from CoA (cool palette, circular centrepiece vs. CoA's warm dark page layout); the rune dial gives a unique, memorable progress display that also encodes the phase; teal-on-granite has strong contrast (frost-50 on granite-950 ≈ 17:1, rune-400 on granite-950 ≈ 10:1); fits "Bronzebeard" via the bronze trim without imitating Ironforge art. |

### Direction C — "Explorer's Ledger"
| Aspect | Spec |
|---|---|
| Idea | Brann-style expedition journal: parchment, ink, hand-drawn original map of our realm's world. |
| Palette | parchment-100 `#F1E6CF` (bg, light theme native), parchment-300 `#DCC9A3` (panels), ink-900 `#2A2118` (text), ink-600 `#5B4A38` (muted), seal-600 `#8E2F25` (accent/Play), bronze-600 `#8C6332` (trim), route-500 `#2F6F8F` (progress), dark theme = "night camp": `#1B1712` bg with parchment text |
| Type | headings **IM Fell English SC** (OFL), body **EB Garamond** (OFL), mono **JetBrains Mono** |
| Layout | Home is an open book: left page = news as journal entries with dated margins; right page = realm "map pin" + Play as a wax seal; progress drawn as a dotted ink route across a small map at the bottom. |
| Motion | ink route draws with progress; page-turn transition between pages (300 ms); wax seal presses down on click. |
| Risk | light parchment is tiring for long sessions and serif body text is weaker at small sizes; map art is the largest original-asset effort. |

**Recommendation: B "Runeforged Stone"**, taking A's ember colour only as the error/attention accent if the owner wants
warmth. GOAL.md §2 makes the final choice the owner's: P16.2 delivers a clickable static mock of each direction (same
data, three themes) for the owner to pick; the choice is recorded as a D-entry.

---

## 8. Milestones and acceptance tests

| Step | Deliverable | Acceptance (all must pass, evidence in `docs/evidence/P16.x-*`) |
|---|---|---|
| **P16.2** Stack + skeleton | D-entry "Tauri 2 + Svelte 5"; `launcher/` workspace per §6.2 builds; empty Tauri window with title bar, settings load/save (§2.8 sanitiser), single instance, logging; CI (or `ci.ps1`) green; three static design mocks; owner picks a direction (D-entry); feed + updater key pairs generated (human gate for the offline backup) | T-SET: unit tests for every settings key (invalid → default, corrupt file → `.corrupt-<ts>`). T-CI: fmt/clippy/deny/tests pass on Windows + Linux. Owner decision recorded. |
| **P16.3** Update feed + engine + publisher | `bb-manifest`, `bb-sign`, `bb-update`, `bb-publish`, `bb-testkit`; Caddy feed on the main PC; `tools/publish/` wrapper; `server/scripts/90-publish.sh` | T-MAN, T-SIG, T-PLAN, T-DL, T-APPLY (failpoint at every step → exact old or new tree), T-PUB (build/diff/dry-run/promote/rollback/verify/gc), T-ROLL (rollback republish passes anti-rollback; lower sequence refused), E2E-0 green. Live check: a real publish of an `own`-only test release to `test` and install into a scratch folder over LAN, with timing vs. a sequential run (`maxParallelDownloads=1`). |
| **P16.4** Client detection, adoption, profiles, launch, repair | `bb-client`; wizard; adopt/seed; pristine + HD profiles; Play sequence §2.6; graphics toggles; repair/verify; foreign-MPQ DBC check; components/addons; `.bronzebeard-baseline` marker added to `01-snapshot-client.ps1` | T-ADOPT: seeding from `E:\Bronzebeard\game\client` downloads 0 bytes for unchanged files and the source's hashes are unchanged afterwards (compare with `client/manifests/pristine-manifest.csv`). T-RUNTIME-WRITES: hash profile before/after a 10-min session → list of runtime-written files → `linkable:false`. T-REALM: realmlist files after Play equal `set realmlist <host>`, `03-verify-client.ps1 -ClientDir <profile> -RealmAddress <host>` → `CLIENT VERIFY: PASSED`. T-LAUNCH: game starts from the launcher, reaches realm select showing "Bronzebeard - Warcraft Reborn" (screenshot), exit detected. T-REPAIR: delete one MPQ + modify `Extensions.dll` → repair restores both, WTF untouched (hash). T-FOREIGN: a fixture MPQ with `DBFilesClient\` is flagged. |
| **P16.5** Accounts + realm + news | `server/api/` (`bb-api`) per §2.3.1; login/logout/session in UI; DPAPI session; feed tokens + Caddy `forward_auth`; realm status + `realm.json` endpoint selection; signed news | T-AUTH: correct password → session; wrong → 401; 6 fast wrong tries → 429; password absent from logs and disk (grep of logs, `session.bin` is DPAPI blob). T-SESSION: restart keeps login; revoke on server → next call 401 → login screen. T-REALMSTAT: stop worldserver (`61-stop.sh`) → status "Login server only/Offline" within 60 s; start → "Online". T-NEWS: tampered `news.json` → rejected, cached copy shown. SRP6 check proven against an account made by `65-account.sh`. |
| **P16.6** Build, sign, E2E | NSIS installer, Authenticode + updater signatures, launcher self-update via the feed, diagnostics export, final UI in the chosen direction | E2E-1: fresh Windows user profile (or VM) on another owner PC over Tailscale: install launcher → login → full install from feed → Play → in game; time and bytes recorded. E2E-2: on the main PC adopt `E:\Bronzebeard\game\client` → update to a new test release → Play. E2E-3: publish launcher vN+1 → running vN updates itself and relaunches; publish client release needing `minimumLauncherVersion` vN+1 → vN blocks Play until updated. E2E-4: pull the network cable mid-download → resume on reconnect with no re-download of finished objects; kill the launcher mid-apply → next start recovers. E2E-5: `stable` rollback to the previous release reaches the PC as an update. Installer < 15 MB; `signtool verify /pa` passes on the installer and exe. Results feed P15 `docs/COMPARISON.md` rows (integrity, speed, repair, rollback, UX). |

Open items from the milestones, closed 2026-11-14 (audit L7, `docs/evidence/P16-L7-unverified-items.txt`):
runtime-written client files — tested, none (P16.4 T-RUNTIME-WRITES, §2.2); feed TLS — `tls internal` + `feedCaPin`
tested live against Caddy v2.11.7, the Tailscale certificate variant is optional and owner-side (§5); `SET realmList` in
`Config.wtf` vs `realmlist.wtf` — decided without needing the precedence: the launcher never writes `SET realmList`,
writes `set realmlist <host>` into every realmlist.wtf and `fixConfigRealmlist` (default on) only removes a `SET realmList`
whose value differs from the host, so whichever source the client prefers it connects to the host (T-REALM / T-LAUNCH reached
realm select through realmlist.wtf alone; the precedence itself was not measured — the live-client e2e owns the client now);
repo hosting for CI — owner gate H9, local `ci.ps1` meanwhile (§6.5).

---

## Addendum 2026-11-11 — second reference (Esteria/Kalibros launcher) and feature additions
Owner reference: https://github.com/STRHercules/WoWLauncher (Tauri 2 + plain web UI; **no licence → ideas only**).
Layout adopted with D-027: Battle.net-style information architecture (left game rail with realm status, channel picker
Live/PTR and the primary Play button; centre hero carousel + news + development feed; right social panel) on top of
CoA-grade cinematic art.

Features added to scope (beyond §2), each needs the matching API endpoints (P16.5, `server/api`):
| Feature | Notes |
|---|---|
| Welcome / sign-in / register screen | same account API as the website (WEBSITE.md); session kept, password never stored |
| Account page: characters | cards with class/race art, search, filters (online, max level, leveling, in guild, idle), sort, card/list toggle |
| Character services | Rename / Faction / Race / Re-customize via `at_login` flags; soft delete + restore within `CharDelete.KeepDays` |
| Stats page | account totals (played time, gold, max-level count, HK, achievements …), bars by class/race/level band, sortable table |
| Armory + World Database | live search of characters / items / quests / NPCs / spells / zones (read-only API) |
| Screenshots gallery | client `Screenshots/` folder, local tags/notes, optional post to the community feed |
| Friends, presence, chat | social service + optional in-game bridge (addon) — Stage 1 optional, decide in P16.5 |
| Patch notes + development feed | content from the same news/content store as the website |
| Channels | Live / PTR (test) channel picker — maps to our feed channels `stable` / `test` |
| Close/tray behaviour prompt | first Play asks Minimize / Tray / Keep open, remembered |
| Server-side companion | consider an AzerothCore module for live armory/database reads instead of direct DB access from the API (decide in P16.5) |

## Addendum 2026-11-11 (2) — Quality-of-life checklist (owner: "add all quality of life")
Every item is in scope for P16.4–P16.6 and needs a test or a screenshot as proof.
| Area | QoL items |
|---|---|
| Updates | background downloads; pause/resume; bandwidth limit + "limit while playing"; schedule updates (e.g. overnight); delta by hash; one-click **repair** and **verify**; **roll back to previous version**; disk-space check before download with exact need; resume after reboot; clear progress (speed, ETA, file, MB) |
| Launch | Play from tray menu; remember last profile (Standard/Ultra-HD); launch options (windowed/fullscreen, resolution, `-hd 0`); DXVK/graphics toggles; clear WDB cache option; close/minimize/tray on Play (asked once); return to launcher when the game closes; refuse double launch; crash detection with "send logs" |
| Accounts | sign in once, session kept (DPAPI); **multiple saved accounts, quick switch**; optional auto-fill of the account name in the client (`SET accountName`) — never the password; **P21 (2026-11-13): automatic login with a one-time ticket instead, §2.3.2** |
| Addons | catalog install/update/uninstall; enable/disable per profile; addon profiles; update-all; conflict/outdated warnings; keep user-installed addons untouched |
| Settings sync | backup/restore of `WTF\` (keybinds, macros, UI layouts, SavedVariables) to a local archive; optional sync between the owner's PCs via the private feed |
| Status & info | realm online/offline + players + uptime; maintenance banner + restart countdown; notifications (bell) for updates/news/maintenance; patch notes; development feed |
| System | start with Windows (optional, minimised); single instance; tray icon with menu; launcher self-update with release notes; language picker; UI scale / font size; reduced motion; keyboard navigation |
| Support | diagnostics export (logs, versions, file states, no secrets); copy error codes with plain-language fixes; open logs/client/screenshots folders; first-run wizard that detects existing clients automatically |
| Safety | never touch the baseline client copy; clean uninstall (keeps game files unless asked); signed updates only; LAN/Tailscale feed auto-detection |
