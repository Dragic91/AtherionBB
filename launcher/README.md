# launcher/ — our own Bronzebeard launcher + patcher (plan P16)

Status: **P16.2 skeleton, P16.3 engine + publisher + private feed, P16.4 client side (adopt, Play, repair, profiles)
built and tested on the owner PC** (spec: `docs/systems/LAUNCHER.md`; evidence `docs/evidence/P16.3-live.txt`,
`docs/evidence/P16.4-tests.txt`). Choices the spec left open: `IMPLEMENTATION-NOTES.md`.
The visual layer is being redone in `ui-v2/`; it uses the engine bindings in `ui/src/lib/engine/` (see its README).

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
| `ui/` | Svelte 5 app (Direction B working theme); `ui/src/lib/engine/` = framework-light engine bindings shared with `ui-v2/`; `ui/mocks/` = the three design mocks |
| `assets-src/` | original art sources + `PROVENANCE.md` (fonts are SIL OFL, bundled) |
| `installer/` | `feed.json` template (NSIS in P16.6) |
| `keys/` | pinned public keys: `feed-keys.pub.json` (bb-feed-2026a), `updater-keys.pub.json` (bb-updater-2026a); private keys in `E:\Bronzebeard\secrets\signing\` (offline backup = owner task) |
| `tests/e2e/` | E2E-0: publish → install → update → repair → rollback → crash → recover |

The engine crates have no Tauri dependency, so the publisher builds on Linux too (P17).

## Build and test (Windows)
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File launcher\ci.ps1   # UI check/build, fmt, clippy -D warnings, tests, cargo deny
cd launcher\ui; npm ci; npm run build                                 # UI only
cd launcher; cargo test --workspace --features bb-update/failpoints   # all Rust tests incl. crash injection
cd launcher\ui; npm run tauri dev                                     # run the app against the Vite dev server
cd launcher\ui; npm run mocks                                         # the three design mocks with bundled fonts
```
Publisher: `tools\publish\publish.ps1 <command> …` (builds `bb-publish` in release mode on first use; set
`BB_PUBLISH_REBUILD=1` after code changes); release definitions in `tools/publish/releases/` (see `TEMPLATE.toml`;
`0.1.0-baseline.toml` = the pristine client, `0.0.1-live.toml` = synthetic own-only test). Linux/P17:
`server/scripts/90-publish.sh`. Feed host: `server/feed/` (Caddy, `start-feed.ps1`, README).

## Owner PC quick reference
```powershell
server\feed\start-feed.ps1 -Background                                   # feed on http://127.0.0.1:8380/ + LAN
tools\publish\publish.ps1 build tools\publish\releases\<v>.toml --feed E:\Bronzebeard\feed --key E:\Bronzebeard\secrets\signing\bb-feed-2026a.key.json
$env:BB_FEED_TOKEN = '<device token>'                                    # bb-launch reads the token from the environment only
launcher\target\release\bb-launch.exe install --feed http://127.0.0.1:8380/ --channel test --root E:\Bronzebeard\game\profiles\standard --seed E:\Bronzebeard\game\client
launcher\target\release\bb-launch.exe verify --root E:\Bronzebeard\game\profiles\standard
launcher\target\release\bb-launch.exe play --root E:\Bronzebeard\game\profiles\standard
cargo build --release -p bronzebeard-launcher --features tauri/custom-protocol   # the app with the embedded UI
```
Never point `--root` at `E:\Bronzebeard\game\client` (the baseline; the launcher refuses to manage it in place) and
never write into a profile file by hand: adopted files are hard links to the baseline (IMPLEMENTATION-NOTES 45).
