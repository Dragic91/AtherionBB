# Decisions (ADR-lite)

Format per entry: `## D-NNN title` · date · Context · Decision · Consequences · Revisit when.

## D-001 Standalone single realm, RealmID 1
2026-11-11 · Context: the rig ran four realms on shared DBs; the goal is Bronzebeard only. · Decision: one realm (id 1),
own DBs `bb_*`, `Updates.EnableDatabases = 7`, card id 100. · Consequences: can't run alongside the old rig (port 3724).
· Revisit: if other realm types are ever wanted.

## D-002 Core is the CoA fork, pinned, not vendored
2026-11-11 · Context: CoA already implements Warcraft Reborn and most Bronzebeard systems. · Decision: clone into `core/`,
pin in `core/SOURCE_PIN`, and work on `bb/*` branches. · Consequences: upstream fixes come in through pin bumps.

## D-003 Server data from the pristine Ascension client (or the rig's DataDir)
2026-11-11 · Context: Bronzebeard's expanded world is in Ascension's archives; the HD pack adds archives that
map_extractor would read. · Decision: DBCs via `client_dbc.py --original`; maps/vmaps/mmaps from the pristine chain;
prefer the rig's known-good DataDir. · Consequences: the HD profile is a separate client folder.

## D-004 Graceful stop through the tmux console, SOAP off
2026-11-11 · Decision: no network admin surface; `61-stop.sh` sends `server shutdown 1`.

## D-005 Workspace layout on E:\Bronzebeard
2026-11-11 · Context: the user's machine is native Windows 11 (no WSL yet); the CoA launcher installs the client into
`E:\Bronzebeard\Client`, which on a case-insensitive filesystem collides with this repo's `client/` folder if the repo sat at
`E:\Bronzebeard`. · Decision: one workspace root, four separate trees:
`E:\Bronzebeard\Client\` = the CoA launcher's own install (theirs, never modified by us) ·
`E:\Bronzebeard\repo\` = this git repo (the master prompt's `bronzebeard/`) ·
`E:\Bronzebeard\game\client\` = pristine snapshot (P2.2) · `E:\Bronzebeard\game\client-hd\` = Ultra-HD profile (P13).
All `D:\Bronzebeard\client*` defaults in the starter files were changed to `E:\Bronzebeard\game\client*` (WSL: `/mnt/e/...`).
· Consequences: deviates from the master prompt's "repo in WSL `~/bronzebeard`"; see D-006. · Revisit: never, unless drives change.

## D-006 Repo on Windows, server build/runtime on WSL ext4
2026-11-11 · Context: the repo must be visible/editable from Windows (client scripts, launcher, docs), but `common.sh`
refuses builds on `/mnt/*` (5-20x slower, broken permissions). · Decision: the repo stays at `E:\Bronzebeard\repo`; in
`server/bronzebeard.env` set `SRC_DIR`, `BUILD_DIR`, `INSTALL_DIR`, `RUN_DIR` under `$HOME/bb-runtime/` inside WSL
(the env file already supports this). The Windows clone at `repo/core/azerothcore-wotlk-coa` is the reading/research copy;
the WSL build uses its own clone at the same pin. · Consequences: two clones of the core; `bb/*` branches are pushed between
them via a local remote. UNVERIFIED: scripts have not run yet against this split (proved in P1–P4).
· Revisit: if WSL is not installed (B-001), choose a native Windows/MSVC build instead.

## D-007 Hold the core pin until the newer commits are reviewed
2026-11-11 · Context: `SOURCE_PIN` = `fc1340ee`; CoA `main` is `4c45493` (7 commits newer, same day). The facts in
refs/coa-repo-facts.md were verified at `fc1340ee`. · Decision: keep the pin for now; P3.1 reviews the 7 commits and decides.
· Revisit: P3.1.

## D-008 Line endings enforced by .gitattributes
2026-11-11 · Context: git on Windows has no `core.autocrlf` set and the repo is edited from both Windows and WSL.
· Decision: added `.gitattributes` (LF everywhere, CRLF for .bat/.cmd). Not in Appendix A; this is an addition.

## D-009 Bronzebeard-only core: our own codebase, CoA-only code removed (supersedes D-002)
2026-11-11 · Context: the owner wants a Bronzebeard-only server with no CoA realm or CoA-specific systems. Warcraft Reborn
and most Bronzebeard systems are implemented inside the CoA fork, so it stays the starting point. · Decision: the clone in
`core/azerothcore-wotlk-coa` becomes our codebase; trunk branch `bronzebeard/main`; the CoA repo is a read-only remote
(`coa`) we may cherry-pick from; nothing is sent upstream. CoA-only code is removed in steps, never blindly:
(1) P3.3 classifies every module/source area as BB-needed / CoA-only / shared → `docs/systems/A00-core-classification.md`;
(2) each removal is its own commit on `bb/strip-<area>`; build + `verify_all.py` must pass before merging into `bronzebeard/main`.
GPL-2.0 licence notices are kept. · Consequences: CoA pin bumps become optional cherry-picks; `core/SOURCE_PIN` records the
CoA commit we branched from. · Revisit: never for direction; per area for what counts as CoA-only.

## D-010 Our own launcher + patcher, local scope
2026-11-11 · Context: after the one-time CoA download, the owner wants every update and patch to come from our launcher,
with a new design that is unique to Bronzebeard. · Decision: our launcher (P16) adopts the client the CoA launcher
installed on this PC (copied into `E:\Bronzebeard\game\client`), applies our own patches/addons/configs, manages the
pristine and HD profiles, writes our realmlist and launches the game. The update feed runs locally. The CoA launcher is not
used again after the first download. · Boundary: client and Blizzard/Ascension files are never put on a public server; if
the project ever goes public, revisit this entry before publishing anything (P17.6). · Revisit: before any public release.

## D-011 Update pipeline = CoA's model, on a private feed (extends D-010)
2026-11-11 · Context: the owner wants CoA's update pipeline (refs/coa-launcher-analysis.md §2, §6): make an update,
publish it, and every launcher picks it up, including a full client install on any of the owner's PCs.
· Decision: same model as CoA:
- **Manifest** `latest.json` = `{schema, version, minimumLauncherVersion?, files[{path,size,sha256}]}`, plus an ed25519
  signature that our launcher checks (CoA has none).
- **Object store** `objects/<sha256>`, content-addressed. Publishing uploads only new hashes.
- **Launcher** plan → download (resume via .part, retries, SHA-256) → transactional apply with rollback; keeps player
  changes; realmlist written at launch.
- **Launcher self-update** from the same host (`/downloads/launcher/`).
- **Publish tool** in this repo (P16.3): input = a release folder (game files + our patches); output = new objects + a
  signed manifest; channels `stable` / `test`; every release is kept so we can roll back.
- **Feed host is private**: LAN on the owner's main PC, and a private network (e.g. Tailscale) + launcher login for the
  owner's other PCs away from home. No public URL, because the feed holds client files (D-010 boundary).
· Consequences: the full client can be installed from our feed onto the owner's own machines; the CoA launcher is only
needed for the first download. · Revisit: before any public release (P17.6); a public feed may carry only our own files.

## D-012 Client binaries are ours to modify (supersedes master prompt §4.5 "read-only")
2026-11-11 · Context: the owner decided that `Ascension.exe`, `Extensions.dll` and other client binaries are modified as
needed for Bronzebeard (opcodes, UI, features, fixes), not only analysed. · Decision: binary changes are allowed.
Process: analyse (IDA/Ghidra, `refs/re-notes/`) → patch a copy made from the pristine snapshot (`game\client` stays
unmodified as the baseline) → the patch is a scripted, repeatable step in this repo (byte patches or our own DLL, with
the original hash recorded) → test → ship as a versioned release on the private feed (D-011) → rollback = previous
release. · Consequences: master prompt §1 "No cracking, no patching" and §4.5 "Forbidden: patching binaries" no longer
apply to this project. Binaries still are never committed to git (they ship via the feed only) and the feed stays private.

## D-013 Base moved to CoA main 4c45493 (closes D-007)
2026-11-11 · Context: the 7 commits after fc1340ee touch no Warcraft Reborn code (`git diff --name-only fc1340ee5 coa/main |
grep -iE 'reborn|wcr|freepick|bronze'` is empty). They are mostly CoA/Manastorm content plus general fixes (shapeshift
abilities, RAF). `bronzebeard/main` had no own commits yet. · Decision: `bronzebeard/main` starts at `4c45493`;
`core/SOURCE_PIN` = that commit. The client's server prerequisite `a2e92d509` (CLIENT-RELEASE.json) is an ancestor.
· Consequences: refs/coa-repo-facts.md (verified at fc1340ee) gets re-verified in P3.2 against the new base.
