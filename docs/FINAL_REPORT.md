# FINAL REPORT — DRAFT (P15.3)

**Status: DRAFT, 2026-11-14.** Stage 1 (GOAL §0) is **not finished**: P15 final acceptance has not run, and GOAL §1 still
has 30 PARTIAL inventory rows. This draft lists every phase, the commits of both repositories, what is proven (with the
evidence file) and everything that is still open, so the final version only has to fill in the remaining rows.
Rule used (CLAUDE.md §4): only what has an evidence file or a log is listed as done; everything else is listed as open.

## 1. Commits

| Repository | Ref | Commit | Note |
|---|---|---|---|
| this repo (`E:\Bronzebeard\repo`, branch `main`) | HEAD when this draft was written | see `git log -1 -- docs/FINAL_REPORT.md` | this file's own commit; the commit before it was `f4ad3db` |
| core `azerothcore-wotlk-coa` | `bronzebeard/main` | `4183cfb9c` (merge P19-REST, 2026-11-14) | built into `~/bb-runtime/install` by the release gate running now (maintenance HOLD by 95-gate.sh) |
| core, running realm | worldserver/authserver processes started 2026-11-13 | `8db44b4e4` (gate 20261113-065130, deploy `docs/evidence/P20-deploy-20261113-1053.txt`) | the live realm; the soak below measures it |
| core, upstream base | `core/SOURCE_PIN` | `4c45493055dc1413915c6e264fcb00a6b322ba27` | CoA commit the `bronzebeard/main` branch is built on |
| remotes | — | none | both repositories exist only on the owner PC (human gate H9) |

## 2. Phases

| Phase | Boxes (done / open) | State | Evidence / note |
|---|---|---|---|
| P0 Bootstrap | 4 / 0 | done | repo layout, CLAUDE.md |
| P1 Environment | 4 / 0 | done | WSL2 Ubuntu 24.04, MySQL 8 |
| P2 Client | 4 / 0 | done | `client/manifests/pristine-manifest.csv`, `client/scripts/03-verify-client.ps1` |
| P3 Core | 3 / 0 | done | `core/SOURCE_PIN` |
| P4 Build | 2 / 0 | done | `server/scripts/20-build.sh`, `25-build-verify.sh` |
| P5 Server data | 3 / 0 | done | `docs/evidence/P5.3-*.tsv` |
| P6 Configure + DBs | 3 / 0 | done | `40-configure.sh`, `50-databases.sh` |
| P7 First boot | 5 / 0 | done | `docs/systems/P7-boot-errors.md` |
| P8 Client connection | 2 / 0 | done | `docs/evidence/P16.4-launch.png` (realm select), Z01 VERIFIED |
| P9 Research | 2 / 1 | open: P9.3 IDA/Ghidra RE (needs H7) | `refs/bronzebeard-live/*` |
| P10 System restoration | 13 / 29 (+1 partial) of the row boxes | **open** | `docs/feature-inventory.md`: 4 VERIFIED, 16 AUTO-VERIFIED, 3 N/A-BB, **30 PARTIAL, 1 NEEDS-HUMAN, 1 UNTESTED** |
| P10.X Verification hygiene | 3 / 1 | open: X1 gameplay catalog triage | |
| P11 Maps | 3 / 0 | done | `docs/evidence/P11-maps.txt`, `P11.2-pathing.txt` |
| P12 UI parity | 0 / 2 | **not started** | `docs/systems/UI-parity.md` missing |
| P13 Ultra-HD profile | 0 / 4 | **not started** | needs H4 (pack download) |
| P14 Hardening and ops | 3 / 1 | open: P14.2 remote play (owner decision) | `P14.1-restore-drill.txt`, `P14.4-reproduce.txt`, `OPS-watchdog-health-report.txt` |
| P15 Final acceptance | 0 / 3 | **not started** (this draft prepares P15.3) | |
| P16 Launcher | 6 / 0 | done (audit §2 follow-ups below) | `P16.3-live.txt`, `P16.4-tests.txt`, `P16.5-*`, `P16.6-e2e1.txt`, `P16.6-selfupdate.txt`, `P16.7-art-packaging.txt` |
| P17 Production | 0 / 6 | **not started**, except P17.3 prepared (see §4) | waits for P17.6 (owner) and a server (P17.1) |
| P18 Website | 5 / 2 → P18.4 done 2026-11-14 | open: P18.5 deploy (P17) | `P18.3-tests.txt`, `P18-W-audit-close-20261114.txt` |
| P19 Content parity | 1 / 20 | **open** (batches deployed, rows still open) | `refs/parity/P19-*-done.tsv`, `docs/evidence/P19-*-report.txt` |
| P20 Shop | 11 / 10 | open: P20.2 (H7), P20.19 in-game acceptance (owner), real payments (owner) | `P20-deploy-20261113-1053.txt`, `P20-web-report.txt` |
| P21 Launcher auto-login | in progress (other agent) | open: live client e2e to the world | `P21-autologin-report.txt` |

## 3. GOAL criteria

| GOAL | Criterion | State | Evidence |
|---|---|---|---|
| §1 | every inventory row VERIFIED/AUTO-VERIFIED | **no**: 30 PARTIAL, 1 NEEDS-HUMAN (F04), 1 UNTESTED (Z02) | feature-inventory.md |
| §1 | the 9 classes identical to original Bronzebeard (talents, spells, UI) | partly: A01/A02/A05/A07/A08 proven; A03/A04/A06 PARTIAL; Z03 PARTIAL | inventory |
| §1 | live bugs fixed with a test or listed with a reason | **no list file yet** | — |
| §1 | zero unexplained errors at boot | partly: `docs/systems/P7-boot-errors.md`; deploys log ~18,300 ERROR lines compared against the previous run, no full review file | `P20-deploy-20261113-1053.txt` |
| §1 | crash-free over a 24 h soak with the gameplay harness | **running**: read-only 24 h soak started 2026-11-14 10:04 CET, ends 2026-11-15 10:04 (see §4); the harness part is not in it | `docs/evidence/O6-soak-20261114-24h.txt` |
| §1 | reproducible from scratch, backups with a proven restore | yes | `P14.4-reproduce.txt`, `P14.1-restore-drill.txt`, second-disk backup copy (audit O1) |
| §2 | own launcher: signed manifests, SHA-256, resume, transactional apply, repair, rollback, channels | yes | P16.3/P16.4/P16.6 evidence |
| §2 | fresh PC → in game with only our launcher | partly: fresh profile → realm select in 59 s (`P16.6-e2e1.txt`); in-world and second physical PC open (L1) | |
| §2 | unit tests + E2E on a clean profile | yes (to realm select) | `P16.6-ci-completion.txt` |
| §3 | COMPARISON.md every row ≥ CoA | open rows: feature parity, launcher/website visual sign-off (owner), payments, shop in game | `docs/COMPARISON.md` |
| §5 | deployment to a dedicated Linux server | not started (P17) | |
| §6 | website | built and tested locally; not deployed | `P18-W-audit-close-20261114.txt` |

## 4. Audit 2026-11-13 follow-up (§2 launcher, §3 website, §4 ops)

Closed or prepared on 2026-11-14:
- **O3/O4/O5** watchdog, health, logrotate, Windows logon autostart: `OPS-watchdog-health-report.txt` (before this draft).
- **O1** second backup copy on another physical disk (before this draft).
- **O6 soak**: `server/scripts/72-soak.sh` (systemd --user timer `bb-soak.timer`, read-only, one `71-health.sh` JSON +
  /proc sample a minute, verdict rules tested by `72-soak.sh selftest`, 10 cases). Started 10:04 CET; first 26 samples:
  same authserver/worldserver pids, 0 players, worldserver RSS ≈ 2.25 GB, **worldserver CPU ≈ 94 % of one core with 0
  players** (worth a look in P15), MemAvailable ≈ 10.5 GB. Final report: `docs/evidence/O6-soak-20261114-24h.txt` at
  2026-11-15 10:04. A release-gate HOLD (95-gate.sh) is active; a deploy during the soak would show as a planned restart.
- **O8 / P17.3** security hardening prepared, not applied: `docs/SECURITY-HARDENING.md`, `server/scripts/76-security.sh`,
  `server/conf/security/*`, evidence `docs/evidence/P17.3-security-prep.txt` (audit HIGH 0, MED 1: WrongPass.MaxCount = 0).
- **O10** this draft.
- **W2/W3/W4/W5/W7** website: 17 feature pages published (7 new), 4 news posts, OWNER-ONLY placeholders marked, screenshot
  placeholder removed, direct `/shop/checkout/return` tests; vitest 76/76, e2e+axe 238 passed (1 skipped by design),
  Lighthouse all ≥ 90, shop suite 29/30 (the failure is `vote.spec` axe target-size in shop CSS, owned by the shop agent).
  Staging build `npm run build:staging` → `website/dist-staging` ready. Evidence `P18-W-audit-close-20261114.txt`.
- **Launcher L2/L3/L5/L6/L7/L8** (launcher commit `6ae628f`; workspace clippy -D warnings, 236 tests incl. failpoints,
  cargo deny, svelte-check, engine-ts all pass):
  - L3 `feedCaPin` wired (`crates/bb-update/src/tlspin.rs`): the presented chain must contain the pinned certificate;
    the leaf is validated against it only. Feed, downloads, launcher-art, self-updater, `bb-launch --ca-pin`. 13 tests.
    Live check against a scratch Caddy: default `tls internal` never sends the root, so the feed needs
    `issuer internal { sign_with_root }`; with that, a root pin works. Helper `server/feed/ca-pin.ps1`.
    Evidence `P16-L3-feed-ca-pin.txt`.
  - L5 hero video retries when the window becomes visible again, when the network comes back, and after 4/15/60 s.
    `npm run videotest`; evidence `P16-L5-hero-video-recovery.txt`.
  - L6 `bb-publish sync` carries the signed `launcher-art/` sub-feed; bb-api test proves any valid session token can read it.
    Evidence `P16-L6-launcher-art-sync.txt`.
  - L7 the spec's UNVERIFIED items were closed or reasoned; only the two P21 auto-login items remain (live e2e).
    Evidence `P16-L7-unverified-items.txt`.
  - L8 QoL evidence matrix: 61 items (38 proven, 11 partial, 7 untested, 5 missing). 7 new tests. A false Settings
    claim about automatic WTF backups was removed. Evidence `P16-L8-qol-matrix.txt`.
  - L2 `tools/publish/backup-signing-keys.ps1` (export, re-open, test signature, SHA-256 list, `-Drill` restore);
    `bb-publish verify-file`. Scratch run: backup PASSED, drill PASSED, wrong passphrase refused.
    Evidence `P16-L2-signing-key-backup.txt`.

## 5. Open items

**Agent work (A):**
- P10: the 30 PARTIAL rows (audit §1.1 #1-#30), F04 recovery service, Z01/Z02 status cleanup; P10.X1 gameplay catalog triage.
- P19: ≈ 5,700 open + ≈ 1,250 part-open content rows (audit §1.2); P19-PVP batch built (`bb/p19-pvp` 6c40d7bd9), verify
  not passed yet; P19-M1 Kaldros built, not verified; P19-I2 in verification.
- P12 UI-parity table; GOAL §1 live-bug list file; boot error review file; O7 release-gate baseline (harness baseline and
  rerun-tolerated gameplay failures, known flake molten-core-magmadar-fierce-blow).
- 24 h soak with the gameplay harness driving load (the read-only soak covers stability of the idle/real-player realm only).
- P15.1/P15.2 final verification runs, then the final version of this file.
- L1 in-world proof of the launcher E2E: owned by the P21 autologin agent (live client e2e).
- Launcher QoL gaps from the L8 matrix:
  - missing: LAN/Tailscale feed auto-detect (its Settings switch currently does nothing), WTF sync, maintenance
    banner, restart countdown, outdated-addon warning
  - not cheap to test yet: account switch, addon profiles, single instance, open-folder buttons, realm-offline check,
    resume after reboot
- Shop CSS: `vote.spec` axe target-size on `.pack--best` (shop agent's paths).

**Owner (O):**
- P17.6 public operation decision → unblocks P17, P18.5 (staging hosting, TLS, security scan), real payments (P20-O1),
  vote sites, public screenshots (W5), public code signing (L11), applying P17.3 (`76-security.sh apply`).
- H9 private git remotes for both repos (O2). H10: run `backup-signing-keys.ps1` to a USB stick with your own
  passphrase, run `-Drill`, store the stick offline, and trust the code-signing root on each PC (L2).
- Feed https (L3): add the `sign_with_root` https site to the feed Caddy, run `ca-pin.ps1`, and set the pin plus the
  https URL in `feed.json`.
- H4 Ultra-HD pack (Z02, P13). H7 IDA licence (P9.3, P20.2). H5.2 in-game session (Z03, B03, B06, G02, G07, Onyxia, shop).
- L1 second physical PC over Tailscale. Discord invite, domain, realm host, security mailbox, bug tracker (W4, site.yaml
  OWNER-ONLY lines). Real SMTP + captcha keys (W8). Visual sign-off of launcher and website (L10, W9).
- Open owner decisions in `docs/OWNER-DECISIONS.md` (A04-q, P19-M1c, P19-I1d/I2b, P19-G3k, P19-I2c, P19-N5b, P19-PVP-*,
  P14.2 remote play), WrongPass ban policy (SECURITY-HARDENING §4).
