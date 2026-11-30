# launcher/ — our own Bronzebeard launcher + patcher (plan P16)

Status: **P16.2 skeleton, P16.3 engine + publisher + private feed, P16.4 client side (adopt, Play, repair, profiles)
built and tested on the owner PC** (spec: `docs/systems/LAUNCHER.md`; evidence `docs/evidence/P16.3-live.txt`,
`docs/evidence/P16.4-tests.txt`). Choices the spec left open: `IMPLEMENTATION-NOTES.md`.
The app embeds **`ui-v3/`** (Battle.net-style, owner-approved; real engine through `engine-ts/`; `tauri.conf.json` + `build.rs` `UI_DIST` + `lib.rs` `DEV_PORT = 1422` name the UI). Every UI imports the shared bindings in `engine-ts/` (README there: real vs stubbed).
The game executable is `Ascension.exe` by default; a release (`gameExe`) or a profile setting can select the native 64-bit `Atherion.exe` instead (D-042, `client/atherion64/README.md`, IMPLEMENTATION-NOTES "Game executable choice").
Client art (D-032) is **never bundled**: on first run the app extracts it from the player's own Standard profile into `%LOCALAPPDATA%\Bronzebeard\Launcher\client-art\` (`bb_client::clientart`, mpqcli + our BLP decoder) and serves it as `http://bbart.localhost/` (`src-tauri/src/art.rs`); `ui-v3`'s `npm run build` strips `static/client-art` and a test checks the embedded assets.

- Behaviour reference: `refs/coa-launcher-analysis.md` (study of the CoA launcher v0.7.6). Ours is an independent,
  unique Bronzebeard design and better than CoA's on every row of the spec's comparison table.
- Boundary (D-010, D-011): the launcher can install and update the **full client on the owner's own PCs** from the
  **private** feed (LAN / Tailscale + token). Every release file carries an `origin` tag (`own` / `client` /
  `thirdparty`); a public feed may only carry `own` files, and the publisher refuses anything else in `--public` mode.
- Client binaries may be patched by us (D-012); patches ship as signed, versioned releases with rollback.
- Nothing from the client, no key and no secret is ever committed here; tests use synthetic data only.

## Layout (§6.2)
| Path | What |
|---|---|
| `crates/bb-manifest` | manifest schema 1, path rules, validation, parse limits |
| `crates/bb-sign` | ed25519 detached `.sig`, pinned keys, DPAPI / passphrase key files |
| `crates/bb-update` | trust (anti-rollback), planner, parallel resumable downloader, stager, journaled applier, recovery, `state.json` |
| `crates/bb-testkit` | in-process HTTP feed with fault injection, fixture release builder, tree hashing |
| `crates/bb-publish` | publisher CLI: keygen, key-export, build (--dry-run, --public), diff, promote, rollback, verify, list, gc, sign-file, sync |
| `crates/bb-client` | client side: folder validation, adoption (seed by hash, hard links), realmlist + Config.wtf, graphics toggles, cache clear, foreign-MPQ scan (mpqcli), launch + process watch, WTF backup/restore, diagnostics zip, autostart, engine façade (`service`); `bb-launch` CLI driver |
| `src-tauri/` | Tauri 2 shell: frameless window, settings sanitiser, single instance, JSON logs, engine commands + events (`engine.rs`), tray, update scheduler |
| `engine-ts/` | UI-agnostic TypeScript engine bindings: raw commands + stores + Play state machine (`$engine`) and the UI facade (`$engine/facade`) |
| `ui-v3/` | Svelte 5 UI "Battle.net style" (embedded; `npm run dev` = in-browser mock on :1422, `dev:tauri` / `build` = real engine, `build:mock` = mock for shots/axe) |
| `brand/atherion/` (repo root) | the Atherion logo sources the app ships (see its README; fonts are SIL OFL, bundled) |
| `installer/` | NSIS hooks (`nsis-hooks.nsh`: clean uninstall, game files kept unless asked), pinned Tauri CLI (`package.json`), `feed.json` template; build = `tools/publish/build-launcher.ps1` |
| `keys/` | pinned public keys: `feed-keys.pub.json` (bb-feed-2026a), `updater-keys.pub.json` (bb-updater-2026a, as Tauri minisign pubkey in `tauri.conf.json`), `atherion-codesign-2026b.cer` (public Authenticode cert; `bb-codesign-2026a.cer` signed 0.5.0 and older); private keys in `E:\Bronzebeard\secrets\signing\` (offline backup = owner task) |
| `tests/e2e/` | E2E-0: publish → install → update → repair → rollback → crash → recover |

The engine crates have no Tauri dependency, so the publisher builds on Linux too (P17).

## Build and test (Windows)
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File launcher\ci.ps1   # UI check/build, fmt, clippy -D warnings, tests, cargo deny
cd launcher\engine-ts; npm ci; cd ..\ui-v3; npm ci; npm run build      # UI only (real engine, client art stripped; build:mock = mock)
cd launcher; cargo test --workspace --features bb-update/failpoints   # all Rust tests incl. crash injection
cargo build -p bronzebeard-launcher --features tauri/custom-protocol   # debug app with the embedded ui-v3 build
target\release\bb-launch.exe client-art --client <profile> --out <dir>  # the app's client-art extraction as a CLI
cd launcher\ui; npm run mocks                                         # the three design mocks with bundled fonts
```
Publisher: `tools\publish\publish.ps1 <command> …` (builds `bb-publish` in release mode on first use; set
`BB_PUBLISH_REBUILD=1` after code changes); release definitions in `tools/publish/releases/` (see `TEMPLATE.toml`;
`0.1.0-baseline.toml` = the pristine client, `0.0.1-live.toml` = synthetic own-only test). Linux/P17:
`server/scripts/90-publish.sh`. Feed host: `server/feed/` (Caddy, `start-feed.ps1`, README).

## Build on Linux (deb / AppImage)
The launcher also runs natively on Linux and starts the Windows client through Wine / Proton (umu-run, wine, Steam
Proton or a custom command). Deps, build commands, runner detection order and what is still unverified:
`docs/systems/LINUX.md`. Short form (Ubuntu 24.04 / WSL, UI built first):
```bash
cd launcher/src-tauri && cargo tauri build --ci --config '{"build":{"beforeBuildCommand":""}}'   # tauri.linux.conf.json: deb + appimage
```

## Owner PC quick reference
```powershell
server\feed\start-feed.ps1 -Background                                   # feed on http://127.0.0.1:8380/ + LAN
tools\publish\publish.ps1 build tools\publish\releases\<v>.toml --feed E:\Bronzebeard\feed --key E:\Bronzebeard\secrets\signing\bb-feed-2026a.key.json
tools\publish\publish.ps1 build tools\publish\releases\<v>.toml --feed E:\Bronzebeard\feed --key E:\Bronzebeard\secrets\signing\bb-feed-2026a.key.json --go-live 2026-11-20T19:00:00+01:00   # pre-download: players download now, it applies at go-live (LAUNCHER.md §3.13)
tools\publish\publish.ps1 go-live --feed E:\Bronzebeard\feed           # at/after go-live: the channel pointer takes the scheduled release (no key; safe to repeat)
tools\publish\publish.ps1 unschedule --feed E:\Bronzebeard\feed --channel test   # cancel a scheduled release
$env:BB_FEED_TOKEN = '<device token>'                                    # bb-launch reads the token from the environment only
launcher\target\release\bb-launch.exe install --feed http://127.0.0.1:8380/ --channel test --root E:\Bronzebeard\game\profiles\standard --seed E:\Bronzebeard\game\client
launcher\target\release\bb-launch.exe verify --root E:\Bronzebeard\game\profiles\standard
launcher\target\release\bb-launch.exe play --root E:\Bronzebeard\game\profiles\standard
cargo build --release -p bronzebeard-launcher --features tauri/custom-protocol   # the app with the embedded UI
tools\publish\build-launcher.ps1                                       # signed NSIS installer -> launcher\target\installer\ (+ check-installer.ps1)
tools\publish\publish.ps1 launcher-publish --feed E:\Bronzebeard\feed --channel test --installer <setup.exe> --version <v> --base-url http://127.0.0.1:8380/ --key E:\Bronzebeard\secrets\signing\bb-updater-2026a.key.json
tools\publish\trust-codesign-cert.ps1                                  # (admin, once per PC) trust the private code-signing certificate
```
Self-update, signing, installer and portable mode: IMPLEMENTATION-NOTES 86-98.
Never point `--root` at `E:\Bronzebeard\game\client` (the baseline; the launcher refuses to manage it in place);
adoption copies from the baseline, never hard-links (D-030, IMPLEMENTATION-NOTES 61). Profiles may share files with each other by hard link (Ultra-HD ← Standard), so a tool that writes into such a file changes both profiles; Repair restores it.

### Trusting the private code-signing certificate (owner, once per PC)
The installer, `AtherionLauncher.exe` and `uninstall.exe` are Authenticode-signed by `CN=Atherion Code Signing 2026b`
(self-signed, private use; thumbprint `323BC1DDE5FDB4D8809FE237CBE1D00643138C78`, valid to 2031-11-16; since 0.5.1), timestamped by DigiCert.
Launchers up to 0.5.0 were signed by `CN=Bronzebeard Code Signing 2026a` (thumbprint `503DF7C57F07FB3FEC8A956EB9914845A27AEB0C`).
Until a PC trusts it, Windows shows the signature as "not trusted" and SmartScreen may warn. To trust it: copy the repo (or just
`launcher\keys\atherion-codesign-2026b.cer` + `tools\publish\trust-codesign-cert.ps1`) to the PC, check the thumbprint above, then in an
elevated PowerShell run `tools\publish\trust-codesign-cert.ps1` (imports the public .cer into LocalMachine Trusted Root + Trusted
Publishers; `-Remove` undoes it). Afterwards `signtool verify /pa <file>` passes. Never import any other .cer this way.
