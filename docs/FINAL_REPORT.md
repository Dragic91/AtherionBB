# FINAL REPORT (P15.3)

**Status: 2026-11-23.** The realm is restored, live and verified; every feature-inventory row is VERIFIED,
AUTO-VERIFIED or N/A-BB except Z02 (Ultra-HD pack, owner download). Stage 1 is not closed yet: P15.1/P15.2 wait for
the last transmog gate, and production hosting (P17) waits for the owner. Rule used (CLAUDE.md §4): only what has an
evidence file or a log is listed as done; everything else is listed as open.

## 1. Commits

| Repository | Ref | Commit | Note |
|---|---|---|---|
| this repo (`E:\Bronzebeard\repo`, `main`) | HEAD when this file was written | see `git log -1 -- docs/FINAL_REPORT.md` | |
| core `azerothcore-wotlk-coa` | `bronzebeard/main` | `686df38c4` | adds one test-only fix (bazaar-tokens scenario) on top of the live build |
| core, running realm | deployed by gate51, 2026-11-23 | `b1649d094` | release gate PASSED 1098/1099 first pass (the one failure passed alone); live `70-verify.sh` PASSED; startup ERROR 18,952 |
| core, upstream base | `core/SOURCE_PIN` | `4c45493055dc1413915c6e264fcb00a6b322ba27` | CoA commit `bronzebeard/main` is built on |
| client | stable channel, sequence 19 | 0.4.25 | shop addon + Vanity Store fixes, retail 1:1 transmog sets; DataDir DBCs byte-identical to the client tables |
| remotes | — | none | both repositories exist only on the owner PC (H9) |

## 2. Phases

| Phase | Boxes done / open | State | Evidence / note |
|---|---|---|---|
| P0–P8 bootstrap → client connection | 30 / 0 | done | repo layout, `core/SOURCE_PIN`, build/data/configure scripts, `docs/systems/P7-boot-errors.md`, Z01 VERIFIED |
| P9 Research | 2 / 1 | open: P9.3 IDA/Ghidra RE (optional, needs H7) | `refs/bronzebeard-live/*` |
| P10 rows | 42 / 0 | done | `docs/feature-inventory.md`: 23 VERIFIED, 29 AUTO-VERIFIED, 3 N/A-BB, 1 UNTESTED (Z02); the 5 unticked "P10 loop" boxes are the per-row procedure, not deliverables |
| P10.X Verification hygiene | 4 / 0 | done: X1 every scenario classified, 1,099 in scope, gate51 PASSED on the set | `docs/systems/P10-scenario-scope.md` |
| P11 Maps | 3 / 0 | done | `docs/evidence/P11-maps.txt`, `P11.2-pathing.txt` |
| P12 UI parity sweep | 2 / 0 | done: every §4.4 panel fed by the server; three visual checks queued (HUMAN_GATES H5.5) | `docs/systems/UI-parity.md` |
| P13 Ultra-HD profile | 0 / 4 | blocked on H4 (pack download) | |
| P14 Hardening and ops | 3 / 1 | open: P14.2 remote play (optional, owner) | `P14.1-restore-drill.txt`, `P14.4-reproduce.txt`, `OPS-watchdog-health-report.txt` |
| P15 Final acceptance | 0 / 3 | P15.3 this file; P15.1/15.2 after the last transmog gate | |
| P16 Launcher | 6 / 0 | done | `P16.3-live.txt`, `P16.4-tests.txt`, `P16.6-e2e1.txt`, `P16.6-selfupdate.txt` |
| P17 Production | 0 / 6 | waits for the owner (P17.6 decision, server, providers) | P17.3 prepared: `docs/SECURITY-HARDENING.md`, `P17.3-security-prep.txt` |
| P18 Website | 6 / 1 | open: P18.5 deploy with P17 | `P18-W-audit-close-20261114.txt` |
| P19 Content parity | 15 / 6 | 14 rows closed 2026-11-23 (no open row left in their done-files); open: N2/N3 creature identity + modifiers (710 open), N4/N5 missing creatures (2,372 open, mostly without a level/faction source; N5i 67, N5r 39), I1 items (1,231 open), I2 Ascension-item drift (751 + 1,040 open) | `refs/parity/P19-*-done.tsv` |
| P20 Shop | 21 / 0 | done (test mode; real payments wait for the owner) | inventory G08 VERIFIED, `docs/evidence/private/P20-19-*.png` |
| P21 Launcher auto-login | done | `docs/evidence/P21-autologin-live-e2e.txt` (AUTOLOGIN E2E: PASSED) | |

## 3. GOAL criteria

| GOAL | Criterion | State | Evidence |
|---|---|---|---|
| §1 | every inventory row VERIFIED/AUTO-VERIFIED (or N/A-BB with a decision) | yes, except Z02 (owner download) | `docs/feature-inventory.md` |
| §1 | the 9 classes as on Bronzebeard (talents, spells, UI) | yes: A01–A11 proven, Z03 client UI VERIFIED in game | inventory A-rows, Z03 |
| §1 | zero unexplained errors at boot | baseline-controlled: every deploy compares the per-message ERROR counts with the previous start; 18,952 now, below the 18,967 reference; the categories are listed in `docs/systems/P7-boot-errors.md` | `docs/PROGRESS.md` 2026-11-21/23 |
| §1 | crash-free 24 h soak | PASS (read-only soak; RSS growth without players noted, restarts reset it) | `docs/evidence/O6-soak-20261114-24h.txt` |
| §1 | release gate | every core change goes through `95-gate.sh`: 1,099 Bronzebeard scenarios, isolated rerun of first-pass failures, deploy only on PASS, automatic restore on FAIL | gate logs `~/bb-runtime/run/logs/gate*.out` |
| §1 | reproducible from scratch, backups with a proven restore | yes; nightly backup + weekly full, copied off WSL | `P14.4-reproduce.txt`, `P14.1-restore-drill.txt` |
| §1 | survives a PC restart | yes since 2026-11-23: logon autostart starts the realm before the feed (main `d97ddca`), gates clear leases a killed run left (main `dfd6e1d`) | `docs/PROGRESS.md` 2026-11-23 |
| §2 | own launcher with signed manifests, channels, repair, rollback, auto-login | yes | P16/P21 evidence |
| §3 | shop on all surfaces (in game, website, launcher) | yes, test mode | G08 |
| §5 | deployment to a dedicated Linux server | not started (P17, owner) | |
| §6 | website | built and tested locally; not deployed (P18.5) | `P18-W-audit-close-20261114.txt` |

## 4. Open items

**Agent work:**
- Next transmog release from the client session (stricter full sets + helm models): migration review, gate, DBC
  install with the owner's OK, then client publish. The core side carries the test-only bazaar-tokens fix (`686df38c4`).
- P15.1/P15.2 final runs (full `verify_all`, `03-verify-client.ps1` for both profiles) after that gate.
- P19 content-parity remainders: N2–N5 creatures and I1–I2 items (open counts in §2; most open rows have no reliable source).
- P9.3 optional RE; HUMAN_GATES H5.5 three visual checks (LFG window, High-Risk toggle, quest POIs) when the owner is not playing.
- Known flake under observation: zul-gurub Jin'do ward check (diagnostic in the scenario; 53 isolated passes, no gate failure since).

**Owner:**
- Smart App Control: allow `bb-publish.exe` (client releases cannot be published while it is blocked).
- H4 Ultra-HD pack (Z02, P13).
- P17.6 public operation decision → server (P17.1), TLS/domain, real payment, email and captcha providers, code-signing
  certificate, website deploy (P18.5), applying P17.3 security hardening.
- H9 private git remotes; H10 signing-key backup to offline media; LocalDumps (administrator); P14.2 remote play (optional).
- WSL disk compaction (frees ≈ 340 GB, needs `wsl --shutdown`, then `60-start.sh` + `70-verify.sh`).
