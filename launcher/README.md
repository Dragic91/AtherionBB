# launcher/ — our own Bronzebeard launcher + patcher (plan P16)

Status: **P16.2 skeleton + P16.3 engine and publisher built** (spec: `docs/systems/LAUNCHER.md`).
Choices the spec left open: `IMPLEMENTATION-NOTES.md`.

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
| `crates/bb-publish` | publisher CLI: keygen, build (--dry-run, --public), diff, promote, rollback, verify, list, gc, sign-file |
| `src-tauri/` | Tauri 2 shell: frameless window, settings sanitiser, single instance, JSON logs |
| `ui/` | Svelte 5 app (Direction B "Runeforged Stone" as working theme); `ui/mocks/` = the three design mocks |
| `assets-src/` | original art sources + `PROVENANCE.md` (fonts are SIL OFL, bundled) |
| `installer/` | `feed.json` template (NSIS in P16.6) |
| `keys/` | pinned public feed keys (empty until the owner generates them) |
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
Publisher: `tools\publish\publish.ps1 <command> …` (builds `bb-publish` in release mode on first use);
release definitions in `tools/publish/releases/` (see `TEMPLATE.toml`).
