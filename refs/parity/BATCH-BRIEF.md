# P19 fix-batch brief (shared by every P19 batch agent)

Project: Bronzebeard — the owner's own restoration of Ascension's Bronzebeard / Warcraft Reborn realm on an AzerothCore/CoA
fork (GPL-2.0). Goal of P19: every quest, NPC, object, item, spawn and map that existed on live Bronzebeard, restored 1:1.

Read first: `CLAUDE.md`, `refs/parity/P19-parity.md`, your domain's `refs/parity/P19-*.tsv`, `refs/external-data-sources.md`,
`docs/DECISIONS.md` (D-020, D-022, D-024 stage 5, D-025, D-037), `docs/OWNER-DECISIONS.md` (P19 defaults).

Rules
- Ground truth = the Bronzebeard caches (`E:\Bronzebeard\refs-data\hertigservices__ascension-data\cachedata\by-mode\warcraft-reborn\`)
  and Questie-X `Bronzebeard/`. Use a value only with its source row. Where the cache has no value for a field, keep ours.
  Never invent text, positions or numbers; list such gaps as open items.
- Respect release stage 5, the Classic gate and N/A-BB: phase-gated / TBC-WotLK / CoA-only findings are out of scope.
- SQL only in `data/sql/updates/pending_db_*/` of the core, one file per logical change, idempotent (DELETE+INSERT or guarded
  UPDATE), with a header comment naming the parity TSV rows it fixes. Never edit DBC files or immutable SQL.
- Spawn GUIDs: use ONLY your batch's range from `refs/parity/GUID-RANGES.md` (all < 16,777,215).
- Spawn positions: Questie coordinates are zone-percent; convert with the client's WorldMapArea.dbc bounds (server DataDir dbc),
  take Z from the map height (vmaps/maps; the harness or a `.gps`-style height query), and prove each spawn stands on ground.
- Environment: WSL2 Ubuntu-24.04, user bronzebeard; run via script files (`wsl.exe -d Ubuntu-24.04 -u bronzebeard --exec bash
  /mnt/c/...script.sh`). `git -C ~/bb-runtime/core/azerothcore-wotlk-coa fetch bb`, then
  `git worktree add ~/bb-runtime/wt/<name> -b bb/<name> bb/bronzebeard/main`. Copy the build/verify setup of `~/bb-runtime/wt/fix9`
  (build dir, run/verify-etc-*, run/modules-*) under your own names, CONF_DIR pointing at your own verify-etc. Never touch the live
  install, the bb-* tmux sessions, the live DBs or build-verify. Other agents run in other worktrees — stay in your domain.
- Proof: `python -B tools/verify_all.py ... --gameplay-jobs 1 --gameplay-db-workers 4`; only VERIFY ALL: PASSED counts. Add
  bb-P19-* scenarios that prove representative fixes in game (quest can be taken + completed + rewarded; NPC spawned and
  interactable; object usable; item stats). Also add a data check (scenario metric or harness) that re-compares your domain
  against the cache so drift can't come back. Final run = all bb-* scenarios + your new ones + touched upstream ones.
- Re-run `refs/parity/tools/parity.py` (or the domain part) after the fix against a DB with your SQL applied (the verify DB),
  and report before/after counts.
- Outputs: evidence `docs/evidence/P19-<batch>-*.txt`; update the TSV status columns or add `refs/parity/P19-<batch>-done.tsv`.
  Do not edit feature-inventory.md, PLAN.md, PROGRESS.md or server/conf. Commit in the worktree, don't push. Commit repo docs on
  main only for your own files (never `git add -A`), message ending "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>".
- Report: before/after counts, what stayed open and why, commits, report path, config changes needed.

Isolation (added 2026-11-12 after two cross-agent clobbers)
- Scripts go in your OWN subfolder of the session scratchpad (`scratchpad\<worktree-name>\`), never loose in the scratchpad root:
  other agents overwrite same-named files there.
- Repo commits: `git commit -m … -- <your exact paths>` (path-limited), never a bare `git commit` — the index is shared and may
  hold another agent's staged files. Never `git reset`/`git restore --staged` other agents' files; never rewrite history.
