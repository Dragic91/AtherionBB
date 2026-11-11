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
