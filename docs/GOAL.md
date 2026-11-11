# GOAL — what "finished" means for Bronzebeard

Set by the owner on 2026-11-11. Every criterion must be **proven** (test, log, evidence file), not claimed.
Decisions behind it: D-009 (Bronzebeard-only core), D-010 (own launcher), D-011 (CoA-style private update pipeline).

## 1. Server: full Bronzebeard, beyond live
- Every row of `docs/feature-inventory.md` is `AUTO-VERIFIED` or `VERIFIED`, with evidence. No `UNTESTED`, no `PARTIAL`.
- Only the 9 original classes with Warcraft Reborn. No CoA class picker, realm types or CoA-only content (D-009).
- "Better than Ascension" = every system matches the documented live behaviour **and** each known live bug or annoyance
  (researched in `refs/bronzebeard-live/`) is either fixed with a test or listed with a reason it was left alone.
- Zero unexplained errors at boot. Crash-free over a 24 h soak test with the gameplay harness.
- Reproducible from scratch with one script chain (P14.4); backups with a proven restore.

## 2. Patcher / launcher: ours, unique, production grade
- New Bronzebeard design (not a CoA copy), chosen by the owner from proposals.
- One publish command ships any change: client files, our DLLs (e.g. DXVK), patches/MPQs, addons, configs,
  launcher self-updates. Channels `stable` / `test`; one-command rollback.
- A fresh PC of the owner goes from nothing to in-game with only our launcher (private feed, D-011).
- Signed manifests, SHA-256 on every file, resume, transactional apply with rollback, repair, keeps player changes.
- Unit tests for plan/download/verify/apply; end-to-end test on a clean Windows user profile.

## 3. "Beat CoA in all aspects" — scored, not asserted
`docs/COMPARISON.md` (written in P15) compares us with CoA, row by row, and every row must be ours ≥ theirs, with evidence:
update integrity (signing; CoA has none) · install/update speed · repair · rollback · launcher UX · realm stability ·
Bronzebeard feature parity · test coverage · operations (backups, monitoring, release pipeline).

## 4. Rules that still apply
- Proven before ticked (CLAUDE.md §4). "Loads" ≠ "works".
- The private feed is never public while it carries client files (D-011).
- Client binaries (`Ascension.exe`, `Extensions.dll`, any DLL) **are modified by us** when it serves Bronzebeard (D-012).
  Patches are made from the pristine originals, which are kept unmodified, and ship as versioned releases through the
  pipeline (D-011), so every binary change can be rolled back.
