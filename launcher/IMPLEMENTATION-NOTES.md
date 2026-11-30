# Implementation notes — P16.2 / P16.3 / P16.4 / P16.5 (launcher side)

Choices made where `docs/systems/LAUNCHER.md` was ambiguous or silent, smallest reasonable option each
time. Each is a candidate for a spec or D-entry update by the lead.

## Dependencies
1. **Pins.** Every Cargo dependency is `=x.y.z`, every npm dependency exact (`.npmrc save-exact`);
   `Cargo.lock` and `ui/package-lock.json` pin the rest. Rule used: newest stable release published
   before 2026-10-28 (two weeks before 2026-11-11), **within the major line the scaffold used** where a
   new major appeared shortly before the cutoff: SvelteKit 2.70.3 (not 3.x), adapter-static 3.0.10
   (not 4.x), TypeScript 6.0.3 (not 7.x), ed25519-dalek 2.2.0 + sha2 0.10.9 (not the July 2026
   3.0.0 / 0.11 majors). Tauri 2.12.5, tauri-build 2.7.4, Svelte 5.57.3, Vite 8.3.5.
2. **TLS.** reqwest 0.13 with `rustls-no-provider` + rustls 0.23 `ring` provider (no aws-lc: avoids
   cmake/NASM on Windows). `feedCaPin` pinning: `bb_update::tlspin` (audit L3, section at the end of this file).
3. **cargo deny**: see the end of this file.

## Feed layout and publisher (§3.2, §4)
4. **History directory added:** `history/<channel>/<sequence:08>.json` (+ `.sig`) archives every channel
   pointer ever published. `releases/<v>/manifest.json` is the first publish of a version;
   `promote` and `rollback` write only a history entry + the channel pointer (same `version`, new
   `channel`/`sequence`). `verify` checks that each pointer equals the newest history entry.
5. **Pinned versions** fetch `releases/<v>/manifest.json`; for a pin, channel binding is replaced by an
   exact version match and a lower sequence is allowed (it does not raise `highestSequence`).
6. **Rollback manifest** keeps `version = <X>` (the content's version), new `sequence`,
   `rollbackOf = X`, `previousVersion` = the version it replaced.
7. **Versions:** `releases/<v>` is unique per feed; `build` refuses a version ≤ the channel's current one.
8. **gc --keep N:** keeps the N newest releases (createdAt, then semver) plus every release a channel
   currently points at; deletes the other release folders and the objects only they referenced.
   History entries of collected releases stay as audit records (`verify` skips their objects).
9. **Hash cache:** `<feed>/.publish-cache.json`, keyed by absolute path + fingerprint (size, mtime,
   change time, file id). Not written by `--dry-run`.
10. **`dbcSet = "auto"`** = SHA-256 over the sorted lines `lowercase-name<TAB>sha256\n` of every `*.dbc`
    in `dbc_dir`.
11. **MPQ checks** go through a `MpqLister` trait: `MpqCli` runs `mpqcli list` / `mpqcli extract -f -o`
    (v0.12.0 syntax, D-017a; **UNVERIFIED** against a real archive — tests use `FakeMpq`). Every
    `own`, `thirdparty` or `profile:["hd"]` MPQ is inspected; without `--mpqcli`/`BB_MPQCLI` such a
    release is refused. `client` MPQs (pristine baseline) are not inspected.
12. **Modes:** `[modes]` maps a glob (case-insensitive, `/` literal) to a mode string or
    `{ mode = "...", linkable = false }`; later patterns win.
13. **Core addons:** release.toml `core_addons = ["Folder"]` lists `Interface/AddOns/<Folder>` shipped
    without a component; the launcher-side rule is "AddOns file without component must be
    `managed`/`required`".
14. **Layer rules added:** a profile-restricted layer may not override a file of an unrestricted layer
    (schema 1 has no per-profile variants of one path; it would vanish from the other profile);
    component files may not collide with layer files; symlinks/junctions in a layer are refused.
15. **Manifest rules made explicit:** `optional` and `component` must be set together; `profile` /
    `profiles` values are `pristine` / `hd`; channel is `stable` / `test`; timestamps must end in `Z`;
    build metadata (`+x`) is not allowed in versions (it does not order).
16. **P16.3 completed later** (sync, 90-publish.sh, Caddy feed host, live LAN check): see notes 36-44.
## Engine (§3.5–§3.8)
17. **Download errors:** `Content-Encoding` other than identity and any 3xx are fatal
    (`feed_misconfigured`), not retried; 416 deletes the `.part` and retries; a bad `Content-Range`
    deletes the `.part` and retries from 0; a truncated body or stall keeps the `.part` and resumes.
18. **Bandwidth:** KiB = 1024 bytes; one shared token bucket with a ¼-second burst.
19. **Progress:** EWMA with α = interval / 5 s. `bytesDone` can double-count a resumed prefix after an
    in-run retry (cosmetic); to be tidied when the UI consumes it (P16.4).
20. **Fingerprint refresh:** deleting the `.obj` hard link during cleanup changes the NTFS change time of
    the placed file, so cleanup refreshes the fingerprints and rewrites `state.json` once more. A
    crash in between costs only a re-hash.
21. **Player changes:** repair of a toggled MPQ deletes the `.DISABLED` twin and restores the file
    (reusing the twin's bytes when identical). Obsolete **modified DLLs** stay in place ("custom DLLs
    are kept"); other modified obsolete files move to `preserved/<fromVersion>/`. For kept player
    files `state.json` records the installed/manifest hash, never the player's, so a later obsolete
    pass still sees them as modified.
22. **Failpoints:** cargo feature `failpoints` on `bb-update`. A hook returning true makes the step
    return `Error::Failpoint` with no in-process cleanup (a simulated crash). Apply steps: `staged`,
    `journal-written`, `dir-created:i`, `backed-up:n`, `placed:n`, `state-new-written`,
    `journal-committed`, `state-renamed`, `preserved`, `cleaned`, `journal-deleted`; recovery adds
    `rb-restored:n`, `rb-removed:n`, `rb-cleaned`, `rb-journal-deleted`.
23. **Verify/plan hashing** runs `min(4, cores)` readers (`fsx::sha256_files_parallel`), P16.4.
24. **P16.4 added** the foreign-MPQ scan, unknown files in `Data\`, adoption/seeding and the stand-in game exe test
    (notes 45-60); `feedCaPin` was wired later (audit L3, end of this file).

## Shell and settings (§2.8, §2.12, §6)
25. **Settings sanitiser:** invalid → default **per key** (an invalid entry inside `profiles` resets the
    whole `profiles` object); `extraLaunchArgs` allow-list is exactly the spec's
    `-console`, `-windowed`, `-d3d9`; `feedUrl` `""` = not configured; `libraryRoot` default
    `%SystemDrive%\Games\Bronzebeard`; profile paths must be normalised `X:\…` (no UNC, no `..`,
    ≤ 120 chars); `window.x/y` null = centred, min 1040×680; `schemaVersion` ≠ 1 → 1 (no migrations
    yet). The installer's `feed.json` goes through the same sanitiser.
26. **Logs:** UTC date in the file name and `ts`; keys are emitted alphabetically; redaction covers
    field names containing token/password/authorization/secret/passphrase/session/cookie and
    `Bearer …` / `key=…` / `key: …` patterns in messages.
27. **Window:** created in code (not `tauri.conf.json`) so the WebView2 data dir is
    `%LOCALAPPDATA%\Bronzebeard\Launcher\WebView2`; navigation limited to our own assets (plus the dev
    server in debug builds); the opener plugin is called from Rust only (the UI has no opener
    permission); the four app commands are gated by an app manifest + capability. Geometry is saved
    on close.
28. **Debug builds load `devUrl`.** The embedded-asset smoke run used
    `cargo build -p bronzebeard-launcher --features tauri/custom-protocol`.
29. **CSP** is the spec's string; components avoid inline `style` attributes (Svelte `style:` uses CSSOM).
30. **Theme:** only Direction B's dark palette exists; `theme = light/system` render it until a light
    variant is designed after the owner picks a direction.
31. **Mocks** are plain HTML/CSS/JS (open from `file://`; Chromium blocks `file://` fonts, so
    `npm run mocks` serves them with the bundled fonts). `#progress=NN` opens a paused mid-update state.
32. **Keys:** generated in P16.3 (note 36).
33. **CI:** no GitHub repo yet, so `ci.ps1` (Windows) is the CI. The Linux run of the engine crates is not
    done here (the code has `cfg(unix)` paths for fingerprints/fsync but they were not compiled).
34. **Not done in P16.2:** tray, updater plugin, `vitest`/Playwright UI tests, `tauri-driver` smoke, the
    owner's direction choice and its D-entry, the "Tauri 2 + Svelte 5" D-entry (docs/ is the lead's).

## cargo deny
35. `cargo-deny 0.20.2` (2026-07-09) installed with `cargo install --locked`; `deny.toml` checks the
    shipped target `x86_64-pc-windows-msvc`. The first run found RUSTSEC-2026-0194 / -0195 (quick-xml
    0.38.4 via plist 1.8.0 ← tauri-utils; the MSRV-aware resolver had held plist back for
    rust-version 1.85). Fixed with `cargo update -p plist --precise 1.10.3` (2026-10-21), which brings
    quick-xml 0.42.0 (2026-08-22), and the workspace `rust-version` raised to 1.88 (also the MSRV of
    the let-chains the code uses). Now: advisories ok, bans ok, licenses ok, sources ok.

## P16.3 completion: keys, feed host, sync (2026-11-11)
36. **Keys generated** with `bb-publish keygen` (DPAPI, CurrentUser): `bb-feed-2026a` (pinned in
    `keys/feed-keys.pub.json`, compiled into `bb-client::keys`) and `bb-updater-2026a` (in
    `keys/updater-keys.pub.json`; the Tauri updater needs minisign format, so P16.6 converts this raw ed25519 key or
    replaces it). Private files: `E:\Bronzebeard\secrets\signing\`. **Offline backup = owner task**:
    `bb-publish key-export` (new command) writes a passphrase-protected copy (scrypt + XChaCha20-Poly1305) and re-opens
    it before reporting success; a DPAPI blob alone cannot be restored on another PC or Windows account.
37. **Caddy v2.11.7** (newest release at least 2 weeks old; 2.11.8/2.11.9 are from November). Zip SHA-512 checked
    against the release checksums file; the cosign signature was not checked (no cosign here). The exe SHA-256 is
    pinned in `server/feed/start-feed.ps1`.
38. **Plain http on the LAN for now.** `server/feed/Caddyfile` serves `http://` on 127.0.0.1 + the private LAN address
    only; the launcher side of TLS (`tls internal` + `feedCaPin`) exists since audit L3, the Caddyfile is still http. So the shell's `feedUrl` sanitiser
    now accepts `http://` only for loopback, RFC 1918 and 100.64/10 (tailnet) addresses
    (`bb_client::service::feed_url_ok`); https stays allowed everywhere.
39. **Token check in Caddy:** `start-feed.ps1` turns `secrets\feed-tokens.env` into a generated `@needs_token` matcher
    (one `header Authorization "Bearer …"` line per device inside a `not {}` block, which Caddy ORs). Public prefixes:
    `/launcher/`, `/news/`, `/keys/`. Dot-files, `*.tmp`, `*.part` → 404; non-GET/HEAD → 405; no directory listing;
    the access log drops query strings and the Authorization/Cookie headers.
40. **`bb-publish sync`:** target = directory (local/UNC, copied by the binary: tmp + fsync + rename; objects skipped
    when present with the right size, other files when byte-identical) or an rsync destination (`user@host:/path`,
    `rsync://`; `--ignore-existing` for objects, `--checksum` otherwise). Runs `verify` against the pinned keys
    first; never deletes on the target; never sends dot-files. Order: objects, releases, history, realm, news, keys,
    launcher, channels.
41. **`server/scripts/90-publish.sh`** forwards to `bb-publish` (`BB_PUBLISH_BIN` or a cargo build) and refuses the
    signing commands (`build/promote/rollback/sign-file/keygen/key-export`) unless `BB_PUBLISH_ALLOW_SIGNING=1`
    (§4.5: the production server never holds the private key). Rust 1.99.0 is now installed in WSL; the engine
    crates + publisher build and test on Linux (note 33's open point is closed for those crates).
42. **Feed objects are copies**, not hard links to `game\client` (46.96 GB in `E:\Bronzebeard\feed\objects`): a link
    would tie the served object to the baseline file's data. Publishing the baseline took 2 min 27 s.
43. **Baseline release definition** `tools/publish/releases/0.1.0-baseline.toml` keeps `CLIENT-RELEASE.json`,
    `README.txt` and the `.URL` file so `03-verify-client.ps1` (which checks every pristine-manifest row) passes on a
    launcher profile; it excludes `.bronzebeard-baseline` (a dot-file would be refused) and `**/*.log`.
44. **Downloader:** `DownloadOptions.bandwidth_live` (shared `AtomicU32`) makes the token bucket read the limit per
    chunk, so "limit while playing" and a UI slider change a running download.

## P16.4: bb-client, adoption, Play, UI wiring (2026-11-11)
45. **Hard-link hazard (open decision).** Seeding by hard link (spec §2.2) makes profile files share data with the
    baseline. The engine only renames, but any tool that writes *into* a profile file writes into the baseline: during
    T-FOREIGN a test `Copy-Item` over `Data\patch-Q.MPQ` did exactly that (restored from the verified feed object,
    baseline re-verified 199/199, see `docs/evidence/P16.4-tests.txt`). Options for the lead/owner: (a) keep links but
    set the read-only attribute on linked files (shared with the baseline file; the engine then has to clear it before
    deleting backups), (b) copy instead of link when the seed is a baseline (+43 GB per profile, ~55 s on this NVMe),
    (c) keep as is and warn in the UI. `allowHardLinks=false` already gives (b) per user.
46. **Seeding** = `PlanInput.seeds`: for an add/replace not available locally, in a sibling or in `downloads\`, a file
    at the same relative path in a seed with equal size is hashed (parallel) and, if equal, used as `Source::Local`
    (hard link or copy through the normal stage). Seeds are only read; T-ADOPT shows no change to the source (hash,
    size, LastWriteTime). Seed files the release does not contain are reported (`seed_extras`), never copied.
47. **Folder rules** (`bb_client::folder`): drive root, `%USERPROFILE%` itself, Documents/Desktop, `%WINDIR%`, Program
    Files (three env vars), OneDrive (three env vars), launcher folder nested either way, UNC + mapped network drives
    (`GetDriveTypeW`), any junction/symlink component, > 120 chars, not normalised. Baseline = the marker
    `.bronzebeard-baseline` **or** a known path `<drive>:\Bronzebeard\game\client` (the existing snapshot has no
    marker yet; `01-snapshot-client.ps1` writes it on its next run). The probe (write/rename/hard-link/delete) runs in
    the folder or its nearest existing parent and does not create the folder.
48. **Realmlist writer:** rewrites every `set realmlist` line in root + every `Data\<xxXX>\realmlist.wtf` and **always
    ensures** the root file and each locale file exist (spec: only "if none exist"); needed so
    `03-verify-client.ps1` passes. Files it created are remembered (`<name>.created` in `realmlist-backups\`) so "back
    up the original once" never backs up our own file. Every write is tmp + rename (safe for hard-linked targets).
49. **Config.wtf:** `fixConfigRealmlist` removes only `SET realmList` lines whose value differs from the host
    (02-configure also removed realmName/portal; the spec says realmList only). `launchWindowMode` /
    `launchResolution` map to `gxWindow`/`gxMaximize`/`gxResolution`; one backup `config-backups\Config.wtf.orig`.
50. **Process:** std `Command` with `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`, stdio null (std still sets
    bInheritHandles for those null handles; nothing else is inheritable). Exit watch = blocking `Child::wait` on a
    thread (WaitForSingleObject), crash = exit code ≠ 0 or a new file in `Errors\`. Double launch = ToolHelp snapshot
    + `QueryFullProcessImageNameW` inside the profile.
51. **Runtime writes (T-RUNTIME-WRITES):** two sessions (94 s and 474 s, login to the realm/character screen) wrote no
    manifest file, so no `linkable:false` entry is needed now. Runtime-only paths the publisher should exclude if they
    ever appear in a layer: `DLL_Logs/**`, `Interface/AddOns/Blizzard_*/*.pub` (plus `*.log`, already dropped).
    In-world sessions: UNVERIFIED.
52. **Offline:** the last verified manifest per channel is cached in `%APPDATA%\Bronzebeard\Launcher\manifests\`
    (signature re-checked, sequence not raised); each profile stores the release it installed
    (`.bronzebeard\release.json` + `.sig`) for verify / foreign scan without a feed.
53. **Uninstall** removes owned files + `.bronzebeard\` and prunes empty dirs; keeps WTF/Screenshots/Interface/Cache/
    Logs/Errors unless asked; refuses a baseline folder and a running game.
54. **Diagnostics zip** is written by our own store-only ZIP writer (`bb_client::zip`, CRC-32, no ZIP64) to avoid a
    new dependency; Windows `tar` reads it (test). GPU/driver come from the display class registry key (no DXGI/COM).
55. **Shell commands** (all in the capability allow-list, inputs checked in Rust): see `ui/src/lib/engine/README.md`.
    One engine op at a time; `engine_pause` sets the download cancel flag (only while checking/downloading);
    `engine_resume` re-runs the last paused/failed op. One-PC rollback = pin `previousVersion` (there is no release
    index on the feed yet; a signed `releases/index.json` for "Version history" is P16.6).
56. **Scheduler:** every `checkIntervalMinutes` (first after 5 s) the active profile is checked; an update emits
    `notice:update-available` and downloads in the background only when idle, no game running and the local hour is
    inside `updateWindow` (otherwise `notice:update-scheduled`).
57. **Tray** (Tauri `tray-icon` feature; its crates were already in the lockfile, cargo deny ok): Play / Show launcher /
    Check for updates / Quit; left click shows the window. `launchBehavior = tray` also makes the close button hide
    to the tray. `--minimized` (used by start with Windows) starts hidden.
58. **Device token** (owner bootstrap before login): `%APPDATA%\Bronzebeard\Launcher\feed-token.bin`, DPAPI with entropy
    `bronzebeard-feed-token-v1`, 32-256 chars of `A-Za-z0-9-_.~`. For the T-LAUNCH run it was written with
    `ProtectedData.Protect` (same API); the UI path (`feed_token_set`) is the normal way.
59. **D-028a:** the only Discord item is an invite link read from the installer's `feed.json` (`discordInvite`,
    `https://discord.gg/<code>` or `https://discord.com/invite/<code>`), exposed as `bootstrap().links.discordInvite`
    (null = hide) and opened via `open_external("discord-invite")`. No Rich Presence, no Discord setting.
60. **UI:** per the lead's instruction the engine bindings live in `ui/src/lib/engine/` (types, api, stores, Play
    state machine, P16.5 stubs, README) for ui-v2; `launcher/ui` only got two functional pages (Game folders = wizard,
    Maintenance) and its dial now follows the real engine. `launchBehaviorAsked` (ask once on first Play) is a
    settings key; asking is the UI's job (ui-v2).

## P16.4b: D-030, ui-v2 on the real engine, shared engine-ts (2026-11-11)
61. **D-030 implemented in the planner** (`bb-update::plan`): a file whose source is a *seed* (adoption folder, e.g. the
    `.bronzebeard-baseline` snapshot) gets `linkable = false`, so staging copies it (tmp + fsync + rename); this is
    stricter than "marked folders only": no seed is a launcher-managed profile, so none is ever linked. Siblings
    (other profiles) still link. Regression test `bb-update/tests/plan.rs::adopted_baseline_files_are_copies_not_links`
    (synthetic baseline fixture with the marker): writes *in place* into every adopted file and asserts the baseline
    hashes are unchanged; with the one line reverted it fails on exactly that assertion. Engine writes were already
    replace-by-rename (apply, realmlist, Config.wtf, WTF restore, settings, tokens); the plan's space check now counts
    the copied bytes (stage_bytes). UI warns that profiles share unchanged files (wizard step 5, Settings switch).
62. **`launcher/engine-ts`** = the old `ui/src/lib/engine` (moved unchanged) + `facade/` (the UI surface; first written
    as ui-v2's mock interface). Consumers use a kit alias `$engine` + Vite `resolve.dedupe` (engine-ts has its own
    node_modules for tsc). `ui` keeps `$lib/engine` as a re-export. ui-v2: `src/lib/engine/impl.ts` → `$engine/facade`;
    `vite --mode mock` aliases `./engine/impl` to the mock (the real bundle contains no mock data; checked by grep).
63. **New shell commands:** `tray_menu`, `releases_list` (channel release + `previousVersion` chain, each fetched as
    a pinned, signature-checked manifest; the feed has no signed index yet), `rollback_to` (pin any version + install;
    pin restored if the op cannot start), `wizard_plan` (plan for a not-yet-created profile: `allow_hardlinks=false` so
    the target folder is not created by the link probe), `logs_tail`. New settings keys `closeBehavior` (default `ask`;
    the UI asks, Rust honours minimize/tray), `fontScale`, `backgroundDownloads` (scheduler notifies only when off).
    Tray menu: Play Bronzebeard, Profile ▸ Standard / Ultra-HD (idle only; emits `settings-changed`), Pause / resume
    updates, Check for updates, Open launcher, Quit.
64. **Settings mapping** (facade): UI keys `limitWhilePlayingKbps`, `updateSchedule {from,to "HH:MM"}`, `windowMode`
    (`borderless` = `windowed-fullscreen`, new `default` = leave Config.wtf), `resolution`, `returnToLauncherOnExit` map to
    the shell keys; only changed keys are sent; `syncWtfBetweenPcs`, `autoUpdateAddons`, `feedAutoDetect` are not
    available yet (always false, never stored). Changing start-with-Windows calls `autostart_set`; a bandwidth change
    during a download is applied live.
65. **Wizard (real):** feed step stores the URL + DPAPI device token and shows the signed release; target folder =
    the shell's suggestion (`<libraryRoot>\Standard`); review = `wizard_plan` (hashes the source: ~1 min for 43 GB);
    Standard + Ultra-HD: the second profile is created (mode `full`, linked from Standard) when the first install ends.
66. **ui-v2 embedded** (`tauri.conf.json`, `build.rs UI_DIST`, `lib.rs DEV_PORT = 1421`); CSP = the build's meta CSP
    (`style-src-attr 'unsafe-hashes'` + the route-announcer hash, `media-src 'self'`). ui and ui-v2 both stay; ui-v3
    (another agent) replaces ui-v2 by changing those three places.

## P16.5 (launcher side): account API client, session, facade, Caddy forward_auth (2026-11-11)
67. **`crates/bb-api-client`** (no Tauri dependency; depends on bb-sign for DPAPI and bb-update for `atomic_write`; no new
    crates: reqwest 0.13 without its `json` feature, bodies via serde_json). One typed call per endpoint the launcher uses
    (login/session/refresh/logout, feed token rotation + channels, realm status + history, characters / deleted /
    services / delete / restore, stats, friends, armory search/character/guild, world DB search/detail, content,
    health, captcha + register for the live proof). Typed: auth, session, feed token/channels, realm status, health,
    characters, deleted characters. `serde_json::Value` passthrough (shapes documented on each call, copied from the
    route handlers): stats, friends, armory, world DB, content, service/delete/restore results, realm history.
68. **Errors** `{code, message, status?, retryAfter?, field?}`: the API's `error.code`; `unauthorized` for a 401 without
    one; `rate_limited` + `retryAfter` from `Retry-After` (else body `retryAfter`, else 60 s) for 429; `api_unreachable`
    for connect/timeout/transport; `bad_response` for an undecodable 2xx. 10 s whole-request timeout, no redirects, no
    proxy env, rustls ring. Base URL rule `base_url_ok` = a copy of `bb_client::service::feed_url_ok` (https anywhere,
    http only loopback / RFC 1918 / 100.64/10; no credentials, query or fragment) so neither crate depends on the other.
    The shell's account commands return this type directly (Tauri serialises it), not `CmdError` (`&'static` code).
69. **Password**: `Password(String)` zeroed on drop, Debug prints `Password(<redacted>)`; `login` serialises the body into
    a pre-sized buffer (no reallocation copies) and drops the password before sending. The body bytes inside reqwest are
    not zeroed (no API for it). Token types (`SessionToken`, `FeedToken`, `StoredSession`, the `ApiClient` bearer) have
    redacting Debug impls; unit test `password_never_in_debug` + the 429 wire test check errors too.
70. **Session store**: `session.bin` = DPAPI (CurrentUser, entropy `bronzebeard-session-v1`) of JSON `{schema:1,
    sessionToken, expiresAt, account{id,name}, feedToken{token,expiresAt,channels}, deviceId, deviceName, lastUsed}`,
    tmp + fsync + rename. DPAPI failure on save → memory only + `warning` (the facade shows it as a notice); an
    unreadable or tampered file at start is deleted and logged, never used. `device-id` = 32 random hex characters in a
    plain file beside it (not secret; one launcher session per device on the API; survives logout).
71. **Saved accounts / quick switch**: each remembered sign-in also writes `sessions\<ACCOUNT>.bin` (same format; account
    names `[A-Za-z0-9]{1,17}` only, so the file name is safe). `account_switch` makes that copy active and checks it with
    `/v1/auth/session` (401 → forgotten, `login_required`); `account_forget` revokes it on the API when reachable (logout
    with its bearer) and deletes the file. `remember=false` keeps the session in memory only and removes an old
    `session.bin`. `lastAccountName` is saved on a remembered login and on switch.
72. **401 rule**: every authenticated shell command maps a 401 to `login_required` after clearing the active session and
    its saved copy; `auth_login` keeps `invalid_credentials` (the facade says "Wrong account name or password").
    `auth_session` with the API unreachable returns the stored session with `offline: true` (update and Play keep working
    on its feed token). Refresh / rotation are serialised by an async mutex (two concurrent refreshes would revoke each
    other's new token).
73. **Feed token source**: `engine::feed_cfg` uses the active session's feed token while it is unexpired, else the DPAPI
    device token (`feed-token.bin`, owner bootstrap). `auth_session` rotates the feed token (`POST /v1/feed/token`) and
    refreshes the session (`POST /v1/auth/refresh`) when either expires within 3 days; no background timer (the UI calls
    `authSession()` at start). The TCP-probe `realm_status` command is unchanged; the facade tries `realm_status_api`
    first and falls back to it.
74. **Setting `apiUrl`** (default `http://127.0.0.1:8095`, `""` = no account server; same http-on-LAN rule; T-SET row).
    Not in the installer's `feed.json` defaults yet: another PC sets it in settings (or P16.6 adds it to `feed.json`).
75. **Facade, real now**: `authSession` (null = not signed in → the UI's sign-in screen; "Play offline" stays a UI-local
    session), `authLogin`, `authLogout`, `accountsSaved`, `accountSwitch`, `accountForget`, `charactersGet`,
    `deletedCharactersGet`, `characterService`, `characterDelete` (confirm name taken from the fetched list; the UI asks
    first), `characterRestore`, `statsGet`, `armorySearch` (the first 8 hits completed with their armory page),
    `dbSearch` (`all` = item + quest + npc: the API allows 30 searches/min), `newsGet`, `carouselGet` (≤ 4 news items,
    local art keys by category, never remote URLs), `devFeedGet`, `patchNotesGet` (API patch notes merged with the feed's
    release notes, newest first), `realmStatus` (API, probe fallback), `friendsGet` (in-game friend lists + online flag).
    Approximations, marked in code: population bands (UNVERIFIED against the client's labels), armory `lastSeen` from
    today/week/earlier, unknown class names show warrior art, per-character achievements / honor / arena / item level are
    0 (not in the API). Still stubs: `authRegister` / `accountChangePassword` (website flows with captcha + email; codes
    `register_on_website` / `password_on_website`), screenshots, chat, `presenceSet`, launcher self-update, maintenance
    schedule (no endpoint), Discord counts. `connected`: accounts, realmApi, news, armory = true; social stays false
    (friend lists work but were only verified empty; there is no chat).
76. **`engine-ts/src/stubs.ts` deleted**: nothing imported it except `index.ts`'s re-export (whose `account` name would
    also collide with the new `api.ts` group). `launcher/ui`'s Account page uses its own fake data.
77. **Caddy forward_auth** (`server/feed/Caddyfile`): requests matching `@needs_token` (not public AND no static device
    token) go through `route { forward_auth 127.0.0.1:8095 { uri /v1/feed/authorize; copy_headers X-Bb-Account } }`;
    2xx → file_server, otherwise bb-api's answer (401 / 403) is returned as is. Static device tokens skip the API (owner
    bootstrap, and the fallback while bb-api is down: session feed tokens then fail; UNVERIFIED: Caddy answers 502, not tested with bb-api stopped). `start-feed.ps1` accepts a
    missing or empty token file (warning) and `-Api` (loopback only). Proof in `docs/evidence/P16.5-launcher-api-tests.txt`.
78. **Live test** `launcher/tests/p165-live.ps1`: makes `BBLTEST<6 digits>` (gmlevel 1 → PTR/test channel, because the feed
    only has `channels/test.json`) via `65-account.sh` with the password passed through WSLENV, runs
    `cargo test -p bb-api-client --test live` (exactly 2 logins, 1 failed), one register call for a second BBLTEST name
    (ALTCHA solved in the test, Origin `http://127.0.0.1:4321` = the `web.origins` default), and always cleans up inside
    WSL (bb_web rows via the `bb_api` user from `api/api.env`, bb_auth rows via `bb` from `bronzebeard.env`, account
    delete guarded by `LIKE 'BBLTEST%'`). The registration cannot be completed over HTTP (dev endpoints off, mail mode
    outbox): only the 202 `pending` answer is shown. Without `BB_API_LIVE=1` the test prints `SKIP` (CI).
79. **Not verified here**: the Tauri commands inside the running app (the lead builds it; they are thin wrappers over the
    live-tested client), the DPAPI-failure fallback (not provokable on this PC), friend presence with real friend data,
    character services / delete / restore on a real character (only the 404 / 400 paths ran: the test account has none).

## P16.6 (part): ui-v3 embedded on the real engine, runtime client art, D-030 re-seed (2026-11-11)
80. **ui-v3 is the app UI** (`tauri.conf.json` frontendDist/devUrl/before*Command, `build.rs UI_DIST`, `lib.rs DEV_PORT = 1422`).
    Engine swap as in ui-v2 (`engine.ts` → `engine/impl.ts` → `$engine/facade`; `--mode mock` aliases the mock). ui-v3 had been
    forked from pre-real-engine ui-v2, so ui-v2's real-engine changes were ported (wizard feed test + suggestions + plan errors,
    D-030 wording, realm "tcp-probe" honesty, "default" window mode) plus honest "not connected yet" states for every stub
    (self-update, WTF sync, chat, maintenance schedule, screenshots, Discord counts). `ago(0)` = "never" (a character that never
    logged out showed "20769 days ago"). The facade's ui-v2 art keys (hall, forge, …) map onto client-art names in `art.ts`.
81. **Client art at runtime (D-032).** `bb_client::clientart` = Rust port of `tools/extract-client-art.py` (list compiled in via
    `include_str!`, same load order, crop/trim/sm); `bb_client::blp` decodes BLP2 palette / DXT1/3/5 / raw BGRA (BLP1 refused;
    the list uses only BLP2 DXT). Output is PNG (`png =0.18.1`, already in the lockfile via Tauri; no new crate), not WebP: no
    WebP encoder in the tree. Same sizes/archives as the Python run for all 46 entries (checked against its manifest).
    Folder `%LOCALAPPDATA%\Bronzebeard\Launcher\client-art`, built as `client-art.new` and swapped in by rename. The shell
    (`src-tauri/src/art.rs`) extracts on start when the cache is missing and a profile exists (Standard first), serves it through
    the `bbart` URI scheme (`http://bbart.localhost/<[a-z0-9-]+>.png` + `manifest.json` only; CSP `img-src` allows exactly that
    origin; `connect-src` still blocks fetch), commands `client_art_status` / `client_art_extract`, event `client-art`. mpqcli via
    `find_mpqcli` (BB_MPQCLI, `<exe dir>\tools\mpqcli.exe`, owner PC path): **the installer must ship `tools\mpqcli.exe`** (P16.6).
    Timing on this PC: 178 s in the debug app (before `[profile.dev.package.bb-client] opt-level = 2`), 192 s for the release CLI
    (`bb-launch client-art`): the time is mpqcli listing ~80 archives, not decoding.
82. **No client art in the bundle:** `ui-v3` `npm run build` = `vite build && scripts/strip-client-art.mjs` (deletes
    `build/client-art`, fails on any raster/`client-art` path). Test `src-tauri lib.rs bundle_contains_no_client_art` checks the
    dist folder (names + PNG/WebP/JPEG/BLP/MPQ magic) and, with `--features tauri/custom-protocol` (ci.ps1 step), the embedded
    asset table itself; verified to fail with a planted `build/client-art/icon-unknown.webp`.
83. **Contrast (D-033):** components use tokens only; `--on-primary` = dark ink because white on the orange primary is 3.04:1
    (2.35:1 hover). Report `docs/evidence/P16.6-ui-v3-palette-contrast.txt`; axe 0 violations.
84. **D-030 re-seed:** `profiles\ultra-hd` had 199 files hard-linked to `game\client` (+ `standard.linked-old`); each was replaced by a
    hard link to the identical `profiles\standard` file (temp link + rename; nothing opened for writing). fsutil: 0 links to
    `game\client`; baseline 199/199 vs pristine-manifest; `bb-launch verify` ultra-hd OK. `standard.linked-old` untouched (owner).
85. **In-app live test** (`tests/p166-live-account.ps1` setup/cleanup + `ui-v3/scripts/app-drive.mjs` over WebView2 CDP +
    `tests/game-window.ps1` PrintWindow): a raw `characters` row is the only way to get an offline test character (no console
    command creates one); armory hides it by design (gmlevel 1 account, `armory.rs` filter), so the armory search proves the
    live endpoint with an honest empty result. UNEXPLAINED: during the run the `channel` setting changed once from `test` to
    `stable` (one `settings saved` log line, 8 s after a restart); not reproduced by restart or navigation afterwards.

## P16.6 (completion): installer, code signing, self-update, channel bugs, E2E-1 (2026-11-12)
86. **Updater key in Tauri's format, same key.** `bb-updater-2026a` (raw ed25519, DPAPI key file) is not replaced: `bb_sign::minisign`
    expresses it as a minisign key (key id = first 8 bytes of the public key, `untrusted comment: minisign public key FA37B931445D7ED8`)
    and signs with minisign's legacy `Ed` algorithm (ed25519 over the raw bytes; `tauri-plugin-updater` verifies with
    `allow_legacy = true`). The trusted comment is `timestamp:…\tfile:…\tversion:<v>[\trollback:true]`; the app sets
    `requireSignedVersion` (an old signed installer cannot be replayed under a newer version number). `bb-publish updater-pubkey`
    prints the Tauri pubkey (it is in `tauri.conf.json`; test `selfupdate::tauri_conf_pubkey_is_the_pinned_updater_key` ties it to
    `keys/updater-keys.pub.json`); unit test verifies our signatures with `minisign-verify` 0.3.0, the plugin's verifier. No Tauri-format
    *secret* key file is written (the private key never leaves the DPAPI file); `tauri signer` is not used.
87. **Self-update feed**: `bb-publish launcher-publish --feed --channel --installer --version --base-url --key [--rollback] [--notes]` writes
    `launcher/files/<installer>` (immutable; same name with other bytes is refused) + `.sig`, re-verifies the landed bytes, then
    `launcher/<channel>/update.json` last (Tauri static format, `platforms.windows-x86_64`, extra field `rollback`). A version ≤ the
    channel's current one is refused unless `--rollback`. The app rewrites the download host to its own `feedUrl` when the URL points
    into `launcher/files/` (one feed for LAN and Tailscale). Caddy also answers `/downloads/launcher/*` (D-011's wording) as `/launcher/*`.
88. **Shell self-update** (`src-tauri/src/selfupdate.rs`, Rust only, the UI has no updater permission): endpoint
    `<feedUrl>launcher/<settings.channel>/update.json`; check 5 s after start and every `checkIntervalMinutes` when
    `autoUpdateLauncher`; with `backgroundDownloads` the installer is downloaded + verified ahead; commands `launcher_update_check`
    / `_status` / `_install`, events `launcher-update`, `launcher-update-progress`. Install is refused while an engine op or the game
    runs (`busy` / `game_running`), then the plugin starts the NSIS installer in passive `/UPDATE` mode and exits; the installer
    relaunches the app. Downgrades only when update.json says `rollback: true` **and** the signed comment says `rollback:true`.
    404 on update.json = "nothing published" (not an error). `dangerousInsecureTransportProtocol` is on because the feed is plain http
    on the LAN for now (note 38; the `feedUrl` sanitiser still limits http to loopback / RFC 1918 / tailnet; the signature is what
    protects the installer).
89. **Version**: `src-tauri/Cargo.toml` `version` is the app version (0.3.x; tauri.conf.json has none, so Tauri uses it). The other
    crates stay on the workspace version.
90. **Installer** (Tauri bundler NSIS, pinned CLI `@tauri-apps/cli 2.12.4` in `launcher/installer/package.json`, bundler 2.10.4):
    per-user (`%LOCALAPPDATA%\Bronzebeard Launcher\`, productName "Bronzebeard Launcher", exe `BronzebeardLauncher.exe`), Start-menu
    shortcut always, desktop shortcut on the finish page (and in silent/passive mode unless `/NS`), WebView2 bootstrapper when missing.
    `tools/publish/build-launcher.ps1` checks mpqcli v0.12.0 against its checksums.txt, stages `tools\mpqcli.exe` + `feed.json` in
    `target\bundle-res\` and passes them (and the sign command) as a `--config` overlay, so the committed config bundles nothing and
    CI never needs mpqcli or the certificate. Hooks (`installer/nsis-hooks.nsh`): uninstall asks "Also delete the Bronzebeard game
    files?" (default and silent answer **No**; Yes runs `BronzebeardLauncher.exe --uninstall-game-files` = `bb_client::service::uninstall`
    per profile, user data kept, baseline refused); "Delete the application data" removes `%APPDATA%\Bronzebeard\Launcher` and
    `%LOCALAPPDATA%\Bronzebeard\Launcher` (the bundler's own checkbox only knows `%APPDATA%\<identifier>`); nothing runs in `/UPDATE`.
    Content proof: test `installer_contains_no_client_art` (config has no resources; the generated `installer.nsi` packs only the main
    binary, `tools/mpqcli.exe`, `feed.json`) and `tools/publish/check-installer.ps1` (silent `/NS` install into %TEMP%, every installed file
    against the allow-list + PNG/JPEG/WebP/BLP/MPQ/DBC magic, mpqcli hash = D-017a, signatures, silent uninstall leaves no folder and no
    Add/Remove entry, forgets the install location).
91. **Code signing (private)**: `tools/publish/new-codesign-cert.ps1` made `CN=Bronzebeard Code Signing 2026a` (RSA 3072, 5 years) without
    admin; the private key exists only in `E:\Bronzebeard\secrets\signing\bb-codesign-2026a.pfx` (AES256 PFX, password = 32 random
    characters kept DPAPI-protected in `.pfx.pass`; `-RevealPassword` prints it once for the offline backup); the public
    `launcher/keys/bb-codesign-2026a.cer` is committed. `sign-authenticode.ps1` (signtool from the Windows 10 SDK 10.0.26100, SHA-256,
    RFC 3161 timestamp from DigiCert, Sectigo as fallback) is the bundler's `signCommand`, so the app exe, `uninstall.exe` and the
    installer are signed. `trust-codesign-cert.ps1` (admin) imports the .cer into LocalMachine Root + TrustedPublisher; until the owner
    runs it, Windows reports the signature as valid but "not trusted" (`UnknownError` / chain to an untrusted root).
92. **Portable / scratch mode**: `portable.json` next to the exe (`dataDir`, default `data`) or `BB_LAUNCHER_HOME` moves settings,
    session, tokens, logs, WebView2 data and the client-art cache under one folder; such an instance skips the per-user single-instance
    plugin and locks `<data>\Local\…\instance.lock` instead (so it runs next to the owner's installed/preview launcher). The marker survives
    self-updates (the installer only replaces its own files) and is removed by the uninstaller. Test hook, portable only:
    `"remoteDebuggingPort"` opens WebView2's DevTools on 127.0.0.1 (the updater's relaunch does not inherit environment variables).
93. **Channel bug 1 (PTR → Live without asking).** Only two UI paths write `channel`: `channelSwitch` (favourites icons, game-version
    menu) and a settings save that carries a whole settings object. Reproduced in a portable debug instance: one click on the favourites
    icon whose accessible name was just "Bronzebeard" (the Live icon; the same name as the game tab, so it reads as "open the game")
    switched PTR → Live with exactly one `settings saved` line and no feedback — the same signature as the P16.6 live run (note 85;
    the drive script's/owner's click target cannot be recovered from that run). It happened again on its own in the self-update run
    (P16.6-selfupdate.txt: idle scratch window on the owner's desktop). Latent second cause, fixed and unit-tested
    (`engine-ts/test/settings-map.test.ts`, `npm test`, ci.ps1): `patchSettings` / the Settings page sent `{...uiCopy, ...patch}` diffed
    against the store, so any stale key in the UI copy (channel, profiles created by the wizard, pin) was written back. Now
    `settingsPatch(p)` merges into the *current* stored settings and `settingsSave(next, base)` sends only keys changed since the editor's
    `base`; the facade emits `settings-changed` for every store change and the UI copy follows it. The favourites icon is labelled
    "Bronzebeard Live" / "Bronzebeard PTR" and a switch shows a toast. The shell logs every save as
    `settings saved changed=[keys] reason=<control>` (`release channel changed from/to` for the channel; reasons `favourites-icon`,
    `version-menu`, `settings-page`, `patch`, `profile-switch`), so a repeat is attributable from the log alone.
94. **Channel bug 2 (card "Live" over a PTR build).** The game-version card showed the *selected* channel only, and the Play state could
    still come from the other channel's last check (a check that finished after a switch). `EngineState.installedChannel` (from the
    profile's `state.json`) is new; the card adds "PTR build installed" / "Live build installed" when it differs from the selection, and a
    check result for another channel is ignored (Play shows "Checking…" until the selected channel's check arrives). Evidence screenshot
    P16.6-ui-v3-11 shows the old behaviour (Live card, Play ready, PTR 0.1.0 installed).
95. **Version bump rule**: a launcher version on the feed is immutable; 0.3.0 and 0.3.1 were the self-update proof, 0.3.2 carries the
    fixes made after that run (reason logging, `/D=` on update), 0.3.3 the zero-byte fix (note 96), 0.3.4 the fixes of note 97; 0.3.4 is the build placed in
    `tools\launcher-preview\`.
96. **Zero-byte objects (found by E2E-1).** A full install with no seed failed at staging: "IO error at …\downloads\e3b0c442….obj: The
    system cannot find the file specified". `download::try_once` handed a zero-byte object straight to `finish`, which renames the
    `.part` — never created, because no body bytes arrive. Every earlier install seeded the empty files from a local client, so this
    path never ran. Fix: create the empty `.part` first. Test `bb-update/tests/download.rs::zero_byte_object_is_downloaded` fails with
    the line disabled and passes with it.
97. **Two more E2E-1 findings, fixed in 0.3.4**: (a) shell-side settings writes (`engine::save_patch`: profile create/remove, pins,
    components, …) did not reach the UI's settings store, so after the wizard created a profile the game page still said "Install /
    point the launcher at your game folder" until a restart; `save_patch` now emits `settings-changed`. (b) The client-art extraction
    (D-032) ran only at app start when an installed profile existed; on a fresh PC the first install finishes later, so the art never
    came until the next start. It now also starts after any engine op finishes (no-op when the cache is ready), and the log line names
    the mpqcli it used (E2E-1 showed the installed `tools\mpqcli.exe` being used: 46 images in 293 s).
98. **ci.ps1 and a running UI dev server**: `npm ci` deletes `node_modules`; while another agent's `vite dev` holds ui-v3's rolldown
    binding the step fails with EPERM and leaves ui-v3's node_modules half-deleted (happened once in this run; restored with
    `npm install`, lockfile unchanged). Run `ci.ps1 -SkipUi` plus the UI checks without `npm ci` while a dev server runs.

## ui-v3 premium pass: runtime art set (2026-11-12, for the packaging agent)

The ui-v3 premium pass (D-032/D-034: real client art, cinematic heroes, official WoW web fonts) needs these from the shell.
Nothing below is required for the app to work: every slot already degrades (hero loop → poster → still key art → ember
surface; zone painting → loading screen; title → Montserrat wordmark; title "B" → vector tile), as the portable real-app
run showed. Evidence: `launcher/ui-v3/screenshots/realapp-*.png` (gitignored), shell built from this tree with a separate
`CARGO_TARGET_DIR` (debug, `bronzebeard-launcher` 0.3.4), `BB_LAUNCHER_HOME` portable home, real engine on `dev:tauri`.

1. **`tools/client-art.list` grew (already active, no code change).** New single-BLP entries the Rust extractor
   (`bb_client::clientart`, `include_str!`) and the Python tool now produce: `realm-title-mark` (crop of the title "B",
   `crop=14,60,102,181` on `RealmTitles\Bronzebeard.blp`, listed a second time beside `realm-title-bronzebeard`),
   `spec-<class>` ×9 (`CAOverhaul\2\BG\bg-<class>-<spec>.blp`, `crop=0,0,512,360`), `crest-<class>` ×9
   (`Interface\Icons\crest_<class>.blp`). `cargo test -p bb-client --lib clientart` passes on the new list (4/4). Existing
   caches need one re-extract (Tools & Diagnostics) to gain them; until then those slots show their fallbacks.
   → **Done (P16.7)**: the 0.3.5 list also has the three stitched zone paintings (item 3); a real extract from the baseline
   client wrote 68/68 entries, 0 missing (docs/evidence/P16.7-art-packaging.txt).
2. **Hero loops (not in any MPQ).** `http://bbart.localhost/hero-<id>.webm` and `hero-<id>-poster.png`, ids
   `dwarf-hunter`, `dunmorogh-ironforge`, `frostwyrm-icecrown`, `lichking-throne`, `horde-fire` (the 1280 encodes from
   `tools/assets/make_hero_loops.py` / `hero-loops.list`, 2.1–3.4 MB each, ≈ 15 MB total). Shell work: (a) put them in the
   runtime art set (private feed object or a post-extract ffmpeg step; the source AVIs are loose `Data\enUS\Interface\Cinematics`
   files in the player's own client), (b) `src-tauri/src/art.rs` must also serve `[a-z0-9-]+\.webm` as `video/webm` **with
   HTTP Range support** (WebView2 seeks/loops with range requests), (c) `tauri.conf.json` CSP: `media-src 'self'
   http://bbart.localhost` (svelte.config.js already has it; the shell CSP still says `media-src 'self'`).
   → **Done (P16.7, D-036)**: (a) a signed **launcher-art sub-feed**, not a game component and not ffmpeg on the player's PC:
   `tools/publish/stage-launcher-art.ps1` (hero-loop lines of `client-art-pack.list` → flat folder outside the repo, posters
   re-encoded JPG → PNG because the shell serves only .png images) → `bb-publish build releases/launcher-art-1.0.0.toml --feed
   E:Bronzebeardeedlauncher-art` (product `bronzebeard-launcher-art`, origin client, 10 files, 20.8 MB, stable seq 1);
   `bb_client::artlayer` installs it with the normal engine into `%LOCALAPPDATA%BronzebeardLauncherlauncher-art` (own trust
   store, product check, `.webm`/`.png` only, `minimumLauncherVersion` 0.3.5), at start-up, after every engine op and on
   re-extract; `bb-launch launcher-art` drives the same code. (b) `art.rs` serves `[a-z0-9-]+.webm` as `video/webm` from
   `client-art` then `launcher-art`, with `Accept-Ranges`, 206 + `Content-Range` (one range; `a-b`, `a-`, `-n`; at most 4 MiB
   per answer, read with seek, never the whole file), 416 + `bytes */len` for unsatisfiable/malformed/multi ranges; tests
   `art::tests::{ranges, respond_serves_ranges_from_both_folders, only_png_webm_names_and_the_manifest_are_served}`.
   (c) CSP `media-src 'self' http://bbart.localhost`, asserted by `tests::csp_allows_art_images_and_media_from_bbart_only`
   (also checks svelte.config.js agrees). E2E: `tests/e2e/tests/launcher_art.rs` (bb-testkit HTTP feed) and the live Caddy
   feed run in the evidence file.
3. **Zone paintings (stitched, 12 tiles).** `map-ironforge`, `map-dunmorogh`, `map-dunkazad` (`Interface\WorldMap\<Zone>\<Zone>1..12.blp`,
   4×3 tiles of 256 → crop 1002×668) need a stitch option in the extractor (or ship them with the hero loops). Fallbacks:
   `ls-deeprun-tram`, `ls-snowgrave`, `ls-uldaman`.
   → **Done (P16.7)**: list option `stitch=CxR [tile=N]` (MPQ path with one `*` = tile number 1..C·R, row by row, larger
   square tiles box-downscaled, opaque canvas, then `crop`) in `bb_client::clientart` and `extract-client-art.py`; entries
   `InterfaceWorldMap<Zone><Zone>*.blp | map-… | stitch=4x3 crop=0,0,1002,668`. Tests `stitch_lays_tiles_out_row_by_row`,
   `stitch_options_are_checked`, `the_shipped_list_stitches_the_three_zone_paintings`, `extract_stitches_a_zone_painting`;
   real client: all three 1002×668 (Ironforge/DunMorogh from locale-enUS, DunKazad from patch-A), visually identical to the
   asset pack's stitched copies.
4. **App icon / tray.** The vector fallback mark is `launcher/ui-v3/static/favicon.svg` (orange `#e8731c` tile, white geometric
   "B", r=7/32). The tray/installer icons (`src-tauri/icons/*`, still the older bronze anvil hexagon) should be regenerated from it so app, tray and favicon match; the
   in-app top-left mark is the client "B" (`realm-title-mark`) in private builds.
   → **Done (P16.7)**: all 17 `src-tauri/icons/*` regenerated from `ui-v3/static/favicon.svg` with the pinned Tauri CLI
   (`installer
ode_modules.bin	auri icon`, android/ios outputs discarded); `icon.ico` = 6 sizes 16–256. The tray uses
   the default window icon, the NSIS installer the bundle icon, so app, tray, installer and favicon now match.
5. **Public builds** keep zero client art: `npm run build` strips `static/client-art` and now also refuses `.webm/.mp4` in
   `build/` (`scripts/strip-client-art.mjs`); the src-tauri `bundle_contains_no_client_art` test is unchanged.
   → Still true in 0.3.5: the loops come from the feed at runtime; `bundle_contains_no_client_art` (and its release-config
   variant in ci.ps1) and `installer_contains_no_client_art` pass; check-installer.ps1 scans the installed files.
6. Dev copies: `node launcher/ui-v3/scripts/pack-art.mjs` (list: `launcher/tools/client-art-pack.list`, source: the private
   asset pack) next to the existing `extract-client-art.py` step.

### P16.7 result (2026-11-12): launcher 0.3.5
- Built like P16.6 (`tools/publish/build-launcher.ps1`): signed NSIS installer `target\installer\Bronzebeard-Launcher_0.3.5_x64-setup.exe`
  (3.11 MB, CHECK INSTALLER: PASSED), release exe copied to `E:\Bronzebeard\tools\launcher-preview\BronzebeardLauncher-new.exe`
  (the owner's running `BronzebeardLauncher.exe` there was left alone; swap it when that launcher is closed).
- Packaged-app smoke (portable scratch home, CDP): the art layer installed from the live Caddy feed (10 files, 20.8 MB, 115 ms),
  all five loops play and seek inside WebView2, WebView2 asks `Range: bytes=0-` and gets 206, posters + stitched maps load,
  the Home hero shows the dwarf-hunter loop. Evidence: `docs/evidence/P16.7-art-packaging.txt`.
- Version 0.3.5 because the art release says `minimumLauncherVersion = 0.3.5` (older launchers do not know the sub-feed anyway).
- Open: (1) ~~hero `<video>` recovery~~ closed (audit L5, end of this file). (2) Reading `launcher-art/` with a bb-api session
  feed token: `channel_of` returns no channel for every `/launcher-art/…` path, now a bb-api unit test
  (`launcher_art_paths_need_a_token_but_no_channel_grant`); still no live run with a real session token. (3) ~~`bb-publish sync`
  copies the game feed only~~ closed (audit L6). (4) The code-signing root is still untrusted on this PC until the owner runs
  `trust-codesign-cert.ps1` (unchanged from P16.6, H10).

## P20.16: launcher Shop page, badge, toasts (2026-11-12)

Contract: `docs/systems/P20-shop-spec.md` §11 / §13.4 / §13.5; three "CHANGED (launcher)" notes were added there (the
`/v1/shop` JSON shapes incl. a `min`/`max` price filter, the public-build switch for the mock checkout, tray badge /
toast / preview details). bb-api's shop is built in parallel (P20.11/P20.12): everything here is tested against mocks.

- **Client crate** `crates/bb-api-client/src/shop.rs`: one call per route, `Value` pass-through (the UI gets the API shape),
  typed only `Notices` and `Checkout`. Input is checked before a request leaves the PC: SKU (`[A-Za-z0-9._:-]{1,48}`), slug,
  sort/origin lists, text without control characters, page clamp, UUIDv4 idempotency key, gift (letters-only character
  name, ≤ 140-char message, no own target with a gift), ≤ 20 lines, no duplicate lines. Public reads (catalog, offer)
  send the bearer when there is one. `checkout_url_ok`: https, or the API's own origin (the mock page is bb-api-served);
  `allow_mock = false` refuses the mock page. Tests: pure (`shop::tests`) + `shop_api_tests.rs`, an in-process multi-request
  mock of `/v1/shop` (wallet, idempotent orders, wishlist, notices) checking path, query, bearer and body on the wire.
- **Shell** `src-tauri/src/shop.rs`: 22 commands (`build.rs` + capability `allow-shop-*`), bearer calls through
  `account::authed` (401 → `login_required`, session cleared), public reads retry anonymously when a stale bearer is
  refused. Catalog cache per query (`%LOCALAPPDATA%\…\shop-cache\catalog-<fnv64>.json`, newest 40) answers with
  `offline: true` when the API is unreachable. Background notices poll (start + 8 s, then 60 s while the window is visible,
  15 min hidden; `shop_notices_poll` / orders / payments wake it early; sign-in, sign-out and account switch reset it) emits
  `shop-notices`, sets the tray icon (window icon + an orange dot drawn in Rust, `badge_icon`) and tooltip "Bronzebeard: N new
  in the Shop", and shows one Windows notification per new delivered / gift / refund / sale notice (line names from the
  order), at most 3 per poll + a summary; toasted ids are kept per account in `%APPDATA%\…\shop-notices.json` (300 newest),
  so a restart never repeats one. Product art: `shop_art_ensure` builds `clientart::Entry`s for the shown offers'
  `Interface\Icons\<icon>.blp` / collection-art path and extracts them (union with what is there; the extractor swaps whole
  folders) into `%LOCALAPPDATA%\…\shop-art\` (`shopicon-*.png`, `shopart-*.png`), served by `art.rs` as the third folder.
- **Dependency:** `tauri-plugin-notification =2.7.0` (2026-10-14; Apache-2.0/MIT; `cargo deny check` ok). It pulls
  `notify-rust`, `tauri-winrt-notification`, `mac-notification-sys` and (Linux-only) `zbus`; only the WinRT path runs on
  Windows. Called from Rust only (no JS permission). Windows shows the toasts under the app's AppUserModelID (set by the
  NSIS installer); a debug build run from `target\` shows them under PowerShell's id.
- **Public builds:** Cargo feature `public-build` (shell refuses a mock checkout URL; `shop_config.mockCheckoutAllowed =
  false`) + `VITE_PUBLIC_BUILD=1` (UI shows "Payments are not available" for a mock provider). Private builds (all current
  releases) open the mock checkout in the system browser, labelled TEST PAYMENT everywhere.
- **engine-ts:** `api.ts` `shop` group, `facade/shop-types.ts`, `facade/shop-logic.ts` (pure rules shared by the real facade and
  ui-v3's mock; 7 node tests), facade functions `shop*`, event `shop-notices`, `connected.shop`.
- **ui-v3:** see `ui-v3/README.md` "Shop". Tests: `scripts/shop-test.mjs` (14 flows) + `scripts/axe.mjs` (15 shop states)
  in `ci.ps1` on the mock build; then the real build is made again for embedding.
- **Art:** `tools/client-art.list` += `shop-dp` + 23 `shop-cat-*` (all 24 extracted from the owner's client, 0 missing);
  `tools/client-art-pack.list` += 14 web-store `shop-*` lines (banner, category tiles, mount renders) that reach the app only
  through the launcher-art sub-feed: `tools/publish/stage-launcher-art.ps1` now stages them as PNG (`ui-v3/scripts/
  webp-to-png.mjs`; tried into the scratchpad only: 24 files, nothing published). `bb-launch client-art --list <file>`
  extracts any list (used for the mock catalog's dev icons).
- **Not done here (needs bb-api):** the real-API contract run (`85-api.sh contract`) and an in-app run against the live
  shop; "Preview in game" (no endpoint in §11).
- **Adapting to the real bb-api (same day):** bb-api landed (`f9e6aac`) with partly different JSON than the launcher's spec note
  (offer `priceDp` = list price + `finalPriceDp`, `flags` object, `category` slug, notices `at`/`seen`, `notices/seen`
  needing `{all:true}`, query `owned=owned|unowned` + `minDp`/`maxDp`, mock checkout on the website origin) and then also added
  the launcher's names (spec §11 "CHANGED (api): what bb-api actually serves"). The launcher accepts both: `engine-ts/src/
  facade/shop-normalize.ts` (UI shapes from either form; tests with the f9e6aac shapes), `bb-api-client` sends bb-api's query
  names and `{all:true}`, decodes notices with `at`/`seen`/`name` (`Notices::normalized`), and `checkout_url_ok` also allows
  plain http on loopback / LAN / tailnet (the `base_url_ok` rule; still https anywhere else, never mock in `public-build`).
  bb-api's extra routes are used: `POST /offers/{sku}/preview` ("Preview in game") and `POST /orders/{id}/resend`; error codes
  follow spec §10.3 (`owned`, `not_sold`, `not_eligible`, `not_cancellable`, `invalid_input` on `toCharacter`); gifts to one of
  your own characters are refused in the UI before sending. Error texts: spec §10.3 codes only (+ `not_cancellable`,
  `payments_unavailable`); UI-side checks have their own texts (`SHOP_UI_TEXT`).
- **Real bb-api run** (`crates/bb-api-client/tests/shop_live.rs`, gated `BB_SHOP_LIVE=1`): a private bb-api (bb-api main
  dd5cf28 built into its own target dir, port 8798, `[server] environment = "dev"`, schema `bb_shop_test` via `bb-api seed-test` +
  `POST /__mock/reset`, `[shop.payments] provider = "mock"`, `mock_ack = "NO-REAL-MONEY"`; never the live API on 8095): public
  config + catalog, login with the seeded BBPLAYER, owned/price/min-max filters, detail + suggest, idempotent order charged once,
  Undo refund, unknown gift recipient (`invalid_input` on `toCharacter`), wishlist + sale alert + notices seen, preview in game,
  mock checkout → pay → +15+3 DP, URL rule. It found one real bug: bb-api dd5cf28 sends both `at` and `createdAt` on notices, and
  a serde alias rejects the duplicate → `at` is now its own field (`notices_decode_both_names`). The raw answers
  (`BB_SHOP_LIVE_SAMPLES`) also run through the TS normalizer (`engine-ts/test/shop-live-samples.test.ts`, gated by
  `BB_SHOP_SAMPLES`): found that bb-api repeats `listPriceDp` = `priceDp` without a reduction (no strikethrough now) and sends
  `item` instead of `tooltip` on details (tooltip built from it). Not done: the shell commands + UI inside the real app against
  the real shop (needs the live API with the shop, P20.18).
- **Art pass after the owner's web-shop review (2026-11-13):** `ProductArt.svelte` (render → captured mount render → store
  category render on a category tint → client key art + large icon; icon chip + rarity bar) on cards, detail (440 px), banner
  (with sale event art) and checkout thumbnails. Pack/stage: `client-art-pack.list` += 4 store promo tiles + 3 event captures;
  `pack-art.mjs` and `stage-launcher-art.ps1` take every `assets-private/shop-renders/<sku>/{card,hero}.webp` as
  `shoprender-<sku slug>-<kind>` (none exist yet: the slot falls back). Found on the way: the global `.chip` class (filter chips)
  styled the art's icon chip → renamed `pa-chip` / `pa-big`.

## Audit 2026-11-13 launcher gaps L2/L3/L5/L6/L7/L8 (2026-11-14)
- **L3 `feedCaPin`** (`crates/bb-update/src/tlspin.rs`): pin = SHA-256 of one certificate's DER (64 hex; upper case and
  `:`/space separators accepted; malformed = refused, never "no pin"). With a pin the rustls client uses `PinnedVerifier`: some
  certificate of the chain the server **presents** (leaf, intermediates, a root if sent) must match, then the leaf is validated by
  rustls-webpki (`WebPkiServerVerifier`) with that certificate as the only trust anchor (name/IP, validity, EKU, signatures); the
  system roots are not used. No pin = the old client (rustls-platform-verifier). Threaded through `FeedConfig.ca_pin` (from
  `Settings.feed_ca_pin`; `bb-launch --ca-pin`) into `Engine::fetch` (`FeedClient::with_ca_pin`), `DownloadOptions.ca_pin`, the
  launcher-art sub-feed (`artlayer::feed` copies it) and the self-updater (`selfupdate.rs` `configure_client` with the same rustls
  config, check + download). bb-api account calls are not pinned (other host/port). reqwest's error text now carries its source
  chain (`tlspin::error_chain`), so a pin mismatch reads "…does not contain the pinned certificate (feedCaPin)". Caddy finding:
  `tls internal` sends leaf + intermediate (intermediate valid 7 days, root never sent) → the pin is the Caddy root and the site
  needs `tls { issuer internal { sign_with_root } }` (chain leaf + root). `server/feed/ca-pin.ps1` prints the pin. Fixtures:
  `crates/bb-update/tests/fixtures/tls/gen.sh` (openssl, throwaway test keys). Evidence `docs/evidence/P16-L3-feed-ca-pin.txt`.
- **L5 hero video**: `HeroVideo.svelte` already retried once on a `client-art` ready event (c1b6bcf); it now also retries when
  the window becomes visible again, on `online`, and on a 4 s / 15 s / 60 s backoff (reset when a loop plays). `data-epoch` on
  the `<video>` and `window.__bbMockEmit` (mock builds only) exist for `scripts/video-check.mjs` (`npm run videotest`).
- **L6 sync**: `bb_publish::sync::SUB_FEEDS = ["launcher-art"]`: every present sub-feed is verified (same feed keys) and sent
  first, in the same order, its own `channels` last (`sync_carries_the_launcher_art_sub_feed`).
- **L2 key backup**: `tools/publish/backup-signing-keys.ps1` (+ `-Drill`), new `bb-publish verify-file` (checks `<file>.sig`
  against a `*.pub.json`, used by the drill). RUNBOOK §9a, HUMAN_GATES H10.
- **L8**: QoL evidence matrix `docs/evidence/P16-L8-qol-matrix.txt`.

## Atherion rebrand (2026-11-15, D-039)

- **Names**: `tauri.conf.json` productName "Atherion Launcher", mainBinaryName `AtherionLauncher`, publisher "Atherion",
  version 0.5.0 (`src-tauri/Cargo.toml` + `Cargo.lock`). Window title, tray tooltip/menu ("Play Atherion"), shop toasts,
  diagnostics (`Atherion-diagnostics-<ts>.zip`), default device label, UI strings: Atherion. Default library root for new
  installs `<SystemDrive>\Games\Atherion` (existing profiles keep their stored paths; `detect_clients` also looks there).
- **Kept** (no data migration needed): identifier `bronzebeard.reborn.launcher`, `%APPDATA%`/`%LOCALAPPDATA%\Bronzebeard\Launcher`,
  autostart value `Bronzebeard`, DPAPI entropies, crate names, feed product ids, signing certificate, API user agent.
- **Installer migration** (`installer/nsis-hooks.nsh`): PREINSTALL finds a previous "Bronzebeard Launcher" via
  `HKCU\Software\Bronzebeard\Bronzebeard Launcher` (default value = its folder), stops `BronzebeardLauncher.exe` there with the
  bundler's `CheckIfAppIsRunning`; POSTINSTALL deletes its exe/uninstaller/feed.json/tools, its Start-menu and desktop
  shortcuts, its uninstall entry and product key, and re-points `HKCU\…\Run\Bronzebeard` at the new exe. Portable old installs
  and `/NOMIGRATE` (used by `tools/publish/check-installer.ps1`) skip it.
- **Logos**: `src-tauri/icons/*` regenerated from `brand/atherion/atherion-crest-1024.png` (pinned Tauri CLI), `icon.ico` =
  `brand/atherion/launcher/atherion.ico` (9 sizes). `ui-v3/static/brand/*.webp` = byte-identical copies of `brand/atherion/web/`;
  `scripts/strip-client-art.mjs` and `bundle_contains_no_client_art` allow exactly those (name pattern + byte equality, also on
  the embedded asset table) and still fail on any other raster file. Letter avatars and initial fallbacks show the crest.
  `realm-title-*` entries left `tools/client-art.list` / `client-art-pack.list`; `assets-src/crest.svg`/`hero-hall.svg` deleted.
- **Build**: `tools/publish/build-launcher.ps1` honours `CARGO_TARGET_DIR` (bundle + `installer/` output under it) so a
  release build can run while `target\release\BronzebeardLauncher.exe` is in use; output `Atherion-Launcher_<v>_x64-setup.exe`.
- **No placeholders (follow-up)**: avatars = `components/Avatar.svelte` (class icon from game-icons.net by Lorc, CC BY 3.0,
  `src/lib/class-icons.ts`, in the class colour when the class is known, e.g. friends from the API (`Friend.cls`); otherwise
  Lucide `user`); character rows without client art show the class icon; empty friends list = an empty-state message; the
  hard-coded "Chats and Groups 1" badge is gone; art frames whose client art is missing get `data-art-missing` (tinted
  surface + faded crest, `app.css`) instead of a blank box (frames ≥ 64×48 px only). Mock `?fresh=1` (`FRESH=1` for
  `scripts/shots.mjs`) = a new real account (no friends/Discord/notices/saved accounts, 0 players); the demo people exist only
  in the mock build (`docs/evidence/brand-atherion/launcher-no-demo-data.txt`: 0 hits in the real `build/`).

## atherion:// deep links (2026-11-17)
1. **Plugin.** `tauri-plugin-deep-link =2.6.2` (newest 2.x before 2026-10-28; 2.6.3 is from 2026-10-28, 3.0 is alpha) and
   `tauri-plugin-single-instance` gets its `deep-link` feature (same pinned 2.5.4). New lockfile crates (rust-ini,
   windows-registry 0.6.1, const-random, …) are all older releases; `cargo deny` bans/sources ok (its licenses/advisories
   failures are the pre-existing wow-mpq → bzip2 / rsa ones).
2. **Scheme** `atherion` in `tauri.conf.json` `plugins.deep-link.desktop.schemes`. The Tauri NSIS template (CLI 2.12.4) then writes
   `HKCU\Software\Classes\atherion` (`URL Protocol`, `shell\open\command` = `"<INSTDIR>\AtherionLauncher.exe" "%1"`) and its
   uninstaller deletes the key when it still points at that exe. No runtime `register()` (a dev or portable build would steal
   the installed registration); portable/dev builds therefore do not receive links. `tools/publish/check-installer.ps1` checks
   the key after install and its removal after uninstall (saving/restoring a real installation's key).
3. **Flow** (`src-tauri/src/deeplink.rs`): cold start = the plugin reads argv (single URL argument) → `get_current()` in setup;
   second launch = single-instance forwards argv → `on_open_url`. Both call `deeplink::handle`: strict `parse` (armory name =
   2-12 ASCII letters, normalised `Thorgrim`; sku / news id = `[a-z0-9-]{1,64}`; `play` without argument; one trailing `/`
   allowed; query/fragment/user/port/extra segments rejected; > 128 chars rejected), rejected links are logged (bounded) and
   dropped. An accepted link is stored as pending, the window is shown/focused and the typed event `deep-link`
   (`{kind:"armory",name} | {kind:"shop",sku} | {kind:"news",id} | {kind:"play"}`) is emitted. New command `deep_link_take`
   returns + clears the pending link (UI calls it in `app.init`, and after each event so a reload does not replay it).
4. **UI** (`ui-v3/src/lib/app.svelte.ts` `openDeepLink`): armory → `app.armoryQuery` (Armory searches the name and selects the
   exact hit; the sheet shows the 3D viewer), shop → `shop.openOffer(sku)`, news → `go("news", id)`, play → game page. The TS
   mirror of the parser is `engine-ts/src/facade/deeplink.ts` (tests `engine-ts/test/deeplink.test.ts`); the mock takes
   `?deeplink=atherion://…` as the pending link. `npm run deeplinktest` (mock build) checks cold start, running-window events
   and an invalid link; shots `deeplink-armory`, `deeplink-shop`, `deeplink-invalid`.

## Pre-download of scheduled releases (2026-11-17, LAUNCHER.md §3.13)
1. **Format choice.** A separate signed pointer `channels/<channel>.scheduled.json` (+ `.sig`) holding a full schema-1 manifest
   with the new optional top-level field `goLive`, instead of a field in the channel pointer: old launchers read only the
   channel pointer, so they cannot see (or pin by accident: no `releases/<v>/` yet) a release before go-live, and no schema
   bump is needed. `goLive` is `skip_serializing_if = None`, so every manifest published before keeps its exact bytes. The
   path sits under `channels/`, so Caddy's `no-store` rule, the token check and bb-api's `channel_of()` (it splits
   `channels/<c>.…` at the first `.`) already gate it per channel.
2. **Sequence.** A scheduled release takes the next channel sequence at build time; `next_sequence` also counts the scheduled
   pointer and cancelled ones (`channels/.cancelled/`, hidden: never synced or served), so a sequence is never reused. The
   launcher keeps its own anti-rollback key `"<ch>.scheduled"`; the channel's `highestSequence` is raised only by the channel
   pointer, so applying a live scheduled release never makes the (older) channel pointer look like a rollback.
3. **Validity rule** = version newer than the channel's release (not sequence): a hotfix 1.0.1 published while 1.1.0 is
   scheduled keeps 1.1.0 scheduled; a regular 1.2.0 makes it stale. A rollback (old version) keeps it scheduled too
   (`unschedule` if that is not wanted).
4. **Clock.** `effective_now = min(local, feed Date header)` (`predownload::parse_http_date`, IMF-fixdate). A wrong-behind PC
   clock only delays; the channel pointer move or the next check fixes it. Offline: no scheduled release is used.
5. **Where it lives.** Objects in `downloads/` (the plan's `Source::Downloaded` already reuses them; no new staging format).
   `predownload.json` records the objects (feed + already-downloaded ones) so `prune_parts` keeps their `.part` files;
   `after_apply` / `reconcile` delete leftovers once applied, cancelled or superseded (only after an online answer for the
   scheduled pointer: `Fetched::scheduled_checked`).
6. **Shell.** Separate slot `Shell::predl` (+ cancel flag, progress, `Stopped` reason) so Play stays enabled; events
   `predownload-progress` / `predownload-state`; commands `predownload_start` / `predownload_pause`; `engine_check` returns
   `scheduled` (version, goLive, bytesTotal/bytesPresent, complete, running, stopped); `engine_state.predownload`. Any
   update/repair/install stops it with reason `update`, waits ≤ 30 s, and resumes it afterwards. Tray "Pause / resume"
   pauses it too; quit cancels it (resumes on the next scheduler round). Scheduler: pre-download when `autoPredownload` +
   `backgroundDownloads` + window allow (also while the game runs: bandwidth "while playing" applies); wakes at `goLive` + 2 s;
   applies a fully pre-downloaded release (`downloadBytes == 0`) outside the update window too.
7. **`Engine::fetch` returns the live release** (scheduled once live), so update, Play, verify and version history agree.
8. **Publisher go-live without the key**: the scheduled bytes and signature are copied verbatim (release, history, channel
   pointer, in that order), so the signing key can stay offline on release day. Re-signing is needed only when the channel
   moved to or past the scheduled sequence.
9. **Tests.** `bb-manifest` (goLive validation, liveness, old-struct parse), `bb-update/tests/predownload.rs` (8: old path
   ignores it, binding/replay/signature, clock, never touches the game, go-live from staged objects with 0 requests,
   pointer move, pause/resume/Range/bandwidth, hotfix keeps `.part`, cancel discards), `bb-publish` T-SCHED (7 incl. CLI),
   `bb-client/tests/predownload_service.rs` (3: façade selection, feed clock, pinned/broken pointer), `tests/e2e/predownload.rs`
   (publisher → HTTP feed → engine), `src-tauri` `scheduler_wakes_at_go_live` + settings table + command registration,
   `engine-ts/test/predownload-logic.test.ts` (5). Mock shots `game-predl-{available,downloading,paused,ready}`, `settings-predl`.

## Game executable choice: Ascension.exe or Atherion.exe (2026-11-30, D-042)
1. **Where the setting lives.** It lives in the signed release manifest, as the optional top-level `gameExe`
   (`bb_manifest::GameExe`: `"Ascension.exe"` default, `"Atherion.exe"`). It does not live in the channel pointer or a
   new feed file.
   - That makes "flip the `test` channel" an ordinary versioned release, and rollback = the next release without it.
   - Like `goLive`, the field is `skip_serializing_if = None`, so every existing manifest keeps its exact signed bytes.
   - Launchers older than D-042 ignore the unknown field and start Ascension.exe. Ascension.exe and Extensions.dll
     therefore stay in the release during the transition.
   - An unknown value is a parse error ("manifest invalid"): the launcher never starts an exe it does not know.
   - The launcher-art layer refuses the field.
2. **Required files follow the exe** (`GameExe::required_files`).
   - Ascension releases keep `REQUIRED_FILES` = Ascension.exe + Extensions.dll, unchanged.
   - An Atherion release needs only Atherion.exe.
3. **Installed choice.** `state.json` records the installed release's `gameExe` (`bb_update::state::State::game_exe`,
   absent = default). The planner rewrites the state when only the exe choice changed (same files), so a flip with
   unchanged bytes still takes effect.
4. **Per-profile override.** `settings.json` `profiles.<id>.gameExe` (sanitised to the canonical name; `null`/absent =
   follow the release) and `bb-launch play --game-exe`. It is not written when absent, so older launchers keep accepting
   the settings file.
   - UI: Settings → Game & launch → "Game executable (<profile>)" offers Follow release (default) / Ascension.exe
     (32-bit) / Atherion.exe (64-bit). A "Play starts …" line previews the unsaved choice. "Follow release" removes the
     key.
   - Logic: `engine-ts/src/facade/game-exe-logic.ts` (unit tests in engine-ts/test).
   - Browser test: `ui-v3/scripts/gameexe-test.mjs` (in ci.ps1); axe state `settings-game`.
   - `engine_state` profiles carry `gameExe` (resolved), `gameExeOverride` and `releaseGameExe` (`state.json`, override
     ignored). Release info carries `gameExe`.
5. **Resolution.** `process::resolve_game_exe(root, override)` = override > `state.json` > Ascension.exe. An unreadable
   state falls back to the default; preflight then reports what is missing.
6. **Running check.** `GAME_EXES` = ascension.exe, atherion.exe, wow.exe. Both the Windows ToolHelp scan and the Linux
   `/proc` scan use it, so a running Atherion.exe blocks Play, Repair and uninstall exactly like Ascension.exe.
7. **Preflight** is now `service::preflight(root, meta, exe)`:
   - It checks: not running, no journal, and the selected exe is present.
   - It never checks `Extensions.dll`, for either exe. That was already true for Ascension.exe; the DLL is the
     release's and Repair's job.
   - The spawn step detail starts with the exe name (`Atherion.exe pid … args …`) in `last-play.json`.
8. **Arguments, realmlist, Config.wtf and autologin are unchanged.** Atherion.exe honours `-hd 0`, so the
   `ascensionHdPatches` setting keeps its name and meaning. The 32-bit DXVK toggles (`toggles.rs`) stay as they are:
   Atherion.exe loads only `x64\d3d9.dll` and falls back to System32.
9. **Folder detection.** `folder::has_game_exe` (either exe) drives `Contents::Client`, `detect_clients` and
   `default_baselines`.
10. **Feed side.** `client/atherion64/` (README, `build.ps1`, `SOURCE_PIN`). It stages into
    `build\client-overlay\<ver>\` for a normal release layer with `origin = "client"`. See that README for flipping a
    channel.
11. **Tests.**
    - bb-manifest: 3 (field round trip/values, required files per exe, old-launcher parse)
    - bb-publish: `game_exe_reaches_the_manifest_and_is_checked`
    - bb-update: `game_exe_is_recorded_in_state`
    - bb-client: selection order, both exes count as the game, preflight per exe, Play end to end with Atherion.exe +
      the autologin line (Windows), Atherion.exe spawn + running check (Windows), folder detection
    - src-tauri: settings table rows + `profile_game_exe_override`
12. **CLI autologin for headless e2e.** `bb-launch play --auto-login [--api URL] [--enter-world]` runs the app's
    ticket flow. Credentials come from `BBL_ACCOUNT`/`BBL_PW` in the environment only.
    - Sequence: bb-api login, then `POST /v1/launch/ticket`, then Play writes the BBLT1 line + `accountName`, then
      `autologin::wait_and_scrub`, then logout.
    - Live run with Atherion.exe: `docs/evidence/D-042-atherion64-autologin-e2e.txt`. The character list was reached
      without input, the line was scrubbed 2 s after the glue loaded, and the test account was cleaned up.
    - `tests/p166-live-account.ps1 cleanup` now also deletes `bb_web.launch_ticket` rows. Before this they were left
      behind.
