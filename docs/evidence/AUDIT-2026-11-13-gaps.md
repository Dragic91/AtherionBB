# Audit 2026-11-13: everything not yet production-ready

Read-only audit at the owner's request ("verify everything in game is done, 0 missing"). Nothing was built, run or changed;
this file is the only one written. Sources: docs/GOAL.md, feature-inventory.md, PLAN.md, BLOCKERS.md, HUMAN_GATES.md,
OWNER-DECISIONS.md, COMPARISON.md, refs/parity/*-done.tsv, docs/systems/LAUNCHER.md, launcher/IMPLEMENTATION-NOTES.md,
docs/systems/WEBSITE.md, website/, docs/RUNBOOK.md, server/scripts, core git log (bronzebeard/main @ 8db44b4e4).

**Answer: no, it is not done.** 55 inventory rows: 3 VERIFIED, 16 AUTO-VERIFIED, 3 N/A-BB, **30 PARTIAL, 1 NEEDS-HUMAN,
2 UNTESTED**. GOAL §1 says "no UNTESTED, no PARTIAL". P15 (final scoring) and P17 (production) have not started.

Who can do it: **A** = the agent can do it alone · **O** = only the owner · **A+O** = the agent prepares it, the owner finishes it.

---

## 1. In game / server (ordered by player impact)

### 1.1 Inventory rows that are not VERIFIED / AUTO-VERIFIED (GOAL §1 blocker)
"Done" for every row = status AUTO-VERIFIED or VERIFIED, with the open sub-items closed or listed with a reason, and the evidence file present.

| # | Row | Status | What is still open (from the row) | Source | Who |
|---|---|---|---|---|---|
| 1 | A03 Reborn class spells/tooltips | PARTIAL | core of every class; fix1 verified, but never brought to AUTO-VERIFIED (no learn-spell-ID proof for all 9) | feature-inventory.md:15 | A |
| 2 | A06 All class skills at trainer, class quests repurposed | PARTIAL | trainer lists at 10/20/40/60 for every class not proven | feature-inventory.md:18 | A |
| 3 | A04 Race/class combos | PARTIAL | Undead Paladin class quests, Tauren paladin mount; mount route INFERRED (OWNER-DECISIONS A04-q) | feature-inventory.md:16 | A+O |
| 4 | A10 Progressive Vanilla→TBC→WotLK | PARTIAL | phase gating only via default A10; no progression switch proven | feature-inventory.md:22 | A |
| 5 | A11 Prestige Mode | PARTIAL | CoA-era mechanics kept (default A11), not proven against live | feature-inventory.md:23 | A |
| 6 | B01 Mystic Enchantments | PARTIAL | slot/unlock model is a guide-based default (B01); proc scenarios, altar UI | feature-inventory.md:29 | A |
| 7 | B02 Scrolls, reforge, extraction | PARTIAL | costs conflict (B02-b), collection after relog | feature-inventory.md:30 | A |
| 8 | E01 Mythic+ | PARTIAL | only keystone start proven | feature-inventory.md:60 | A |
| 9 | E02 Ascended raids / Onyxia / MC / ZG | PARTIAL | lockouts, BWL/AQ difficulties; Onyxia levels/loot INFERRED | feature-inventory.md:61 | A |
| 10 | E03 Vanilla dungeon difficulties | PARTIAL | Heroic/Mythic numbers from CoA data; maps 33/34/36 have no Heroic row | feature-inventory.md:62 | A |
| 11 | E05 Cross-faction group/guild/AH/BG | PARTIAL | **no fix evidence at all**, only the audit | feature-inventory.md:64 | A |
| 12 | E06 BGs, arenas, War Games | PARTIAL | Twin Peaks + Kotmogu scripts not written (PLAN P10.E06a) | feature-inventory.md:65, PLAN.md:156 | A |
| 13 | E04 Hybrid Risk | PARTIAL | not brought to AUTO-VERIFIED | feature-inventory.md:63 | A |
| 14 | C01 Expanded Azeroth POIs/rares/quests | PARTIAL | P19 quest/NPC gaps below | feature-inventory.md:40 | A |
| 15 | C02 Worldforged items | PARTIAL | 126 pins without a spawn, live rune costs | feature-inventory.md:41 | A |
| 16 | C03 Creature RPG overhaul | PARTIAL | **no fix evidence at all**; stat profiles + cache multipliers (C03, P19-N3) | feature-inventory.md:42 | A |
| 17 | C04 Creatures drop worn gear | PARTIAL | not brought to AUTO-VERIFIED | feature-inventory.md:43 | A |
| 18 | C05 World bosses, Kaldros | PARTIAL | Kaldros is a reconstruction (P19-M1a, INFERRED) | feature-inventory.md:44 | A+O |
| 19 | D01 Hardcore Trials | PARTIAL | trial list/stack not AUTO-VERIFIED | feature-inventory.md:50 | A |
| 20 | D03 Adventure Mode | PARTIAL | owner of the code UNVERIFIED | feature-inventory.md:52 | A |
| 21 | D05 Raid Trials | PARTIAL | live numbers (default D05 = client aura spells) | feature-inventory.md:54 | A |
| 22 | E07 Blood Bowl | PARTIAL | schedule and chest contents INFERRED | feature-inventory.md:66 | A+O |
| 23 | F01 Crafting overhaul | PARTIAL | kit 41509/135078 use spell (F01-b default), affix pools unaudited | feature-inventory.md:72 | A |
| 24 | F03 Book of Artisans / Codex | PARTIAL | no Alliance beginner-book spawns | feature-inventory.md:74 | A |
| 25 | F04 Recovery service | NEEDS-HUMAN | no H5 step written for it in HUMAN_GATES H5.2; no evidence file | feature-inventory.md:75 | A+O |
| 26 | F05 Realm bank, account-wide rep/achievements | PARTIAL | not AUTO-VERIFIED | feature-inventory.md:76 | A |
| 27 | G01 Transmog + Vanity | PARTIAL | heirloom caches not sold (G01-h); P20 shop live pending | feature-inventory.md:82 | A |
| 28 | G03 Path to Ascension book | PARTIAL | P19.Q6 52 differing + 7 missing | feature-inventory.md:84 | A |
| 29 | G04 Portable mail/gadgets/scrolls/… (8 items) | PARTIAL | "use each once" not AUTO-VERIFIED | feature-inventory.md:85 | A |
| 30 | M05 Ascension-only maps | PARTIAL | Karazhan Crypts (owner, P19-M1c), Kaldros spawns, Twin Peaks/Kotmogu | feature-inventory.md:98 | A+O |
| 31 | Z03 Client UI = original Bronzebeard | PARTIAL | H5.2 step 1 screenshots → VERIFIED | feature-inventory.md:105 | O |
| 32 | Z01 Pristine profile in world | **UNTESTED** in the Status column, "VERIFIED" written in the Evidence column; no evidence path | feature-inventory.md:104 | A (fix the row, cite the file) |
| 33 | Z02 Ultra-HD profile | UNTESTED | needs H4 pack download, P13 never started | feature-inventory.md:105 | O (H4) then A |
| 34 | NEEDS-HUMAN sub-checks inside AUTO-VERIFIED rows: B03 map markers, B06 creation choice, G02 two-client, G07 mailbox | queued in H5.2 | feature-inventory.md:31,34,83,88 | O |

**Evidence-file check:** every `docs/evidence/...` path cited in feature-inventory.md exists **except**
`docs/evidence/P10-A02-fix-verify.txt` (row A02, feature-inventory.md:14; only `P10-A02-A08-fix-verify.txt` exists).
`docs/evidence/private/Z03-06-character-create.png` is local-only by design. All `audit systems/<ID>.md` files exist.
Done = fix the citation (A).

### 1.2 P19 content parity still open (from refs/parity/*-done.tsv status column)
Done = each open row fixed or reclassified with a reason, `parity.py` re-run clean, PLAN P19 boxes ticked.

| Batch | Open rows | Also | Source | Who |
|---|---|---|---|---|
| N45 missing creatures (elites/rares/bosses + normal + BB-only) | **2,372 open** | 225 out of scope | refs/parity/P19-N45-done.tsv; PLAN.md:198-199 | A |
| I1 items + stock drift | **1,231 open + 212 part-open** | 563 out of scope | P19-I1-done.tsv; PLAN.md:204 | A |
| I2 Ascension-item drift (obtainable) | **750 open + 754 part-open** | 9,293 kept not obtainable | P19-I2-done.tsv; PLAN.md:205 | A |
| N23 creature identity / health-mana | **710 open** | | P19-N23-done.tsv; PLAN.md:196-197 | A |
| N16 spawns + gossip text | 55 open + **286 restored-open** | | P19-N16-done.tsv; PLAN.md:195,200 | A |
| Q23 zone quests 21–60 | 80 open | 146 left to Q7 | P19-Q23-done.tsv; PLAN.md:189-190 | A |
| G13 GO templates + field drift | 72 open | | P19-G13-done.tsv; PLAN.md:201,203 | A |
| q456 call board / LFG / Path to Ascension | 68 open | | P19-q456-done.tsv; PLAN.md:191-193 | A |
| N5i inferred quest NPCs | 67 open | P19-N5b open decision | P19-N5i-done.tsv | A+O |
| q01 start/1–20 quests | 18 open + 8 open-by-design | | P19-q01-done.tsv; PLAN.md:187-188 | A |
| G2P1 doodads + Worldforged pins | 16 open | | P19-G2P1-done.tsv; PLAN.md:202,206 | A |
| ONY | 1 open | | P19-ONY-done.tsv | A |
| M1 maps without spawns (Kaldros, Twin Peaks, Kotmogu, Crypts) | open | | PLAN.md:207 | A+O |
| PLAN drift: P19.Q0–P19.M1 are all `[ ]` although batches ran and were deployed (P19-deploy-*.txt) | | | PLAN.md:187-207 | A |
| `docs/systems/P19-parity*.md` does not exist; the report is `refs/parity/P19-parity.md` | | | — | A |

### 1.3 Unticked PLAN boxes (server side)
| Item | Source | Done means | Who |
|---|---|---|---|
| P10.X1 gameplay catalog: 66 open-triage + 109 unclassified scenarios | PLAN.md:181 | full BB-set gameplay run PASSED with every exclusion reasoned | A |
| P10 per-row boxes for every PARTIAL row (A03…G04) + P10.E06a + P10.Z03 `[~]` | PLAN.md:125-169 | rows AUTO-VERIFIED | A |
| P12.1/P12.2 UI-parity table (every panel's opcodes) — never started, `docs/systems/UI-parity.md` missing | PLAN.md:81-82 | table with every panel ✓ | A |
| P20.2–P20.10, P20.18 shop core (schema, catalog, purchase, worker, addon channel, GM commands, service potions, client patch, deploy) | PLAN.md:212-228 | scenarios PASSED via verify_all, deployed with `Shop.Enable = 1` (note: gate4 merge 8db44b4e4 says 12 bb-P20-* scenarios pass, so several boxes may be done but unticked) | A |
| P20.19 shop in-game acceptance | PLAN.md:229 | screenshots `docs/evidence/private/P20-*` | O |
| P9.3 IDA/Ghidra RE (blocks P20.2) | PLAN.md:63, HUMAN_GATES H7 | refs/re-notes | O (H7) then A |
| P15.1–P15.3 final scoring + FINAL_REPORT.md | PLAN.md:97-99 | every row WIN/EQUAL, report with hashes | A |
| GOAL §1 24 h soak test, crash-free — **no evidence file anywhere** | GOAL.md:27 | soak log in docs/evidence | A |
| GOAL §1 "zero unexplained errors at boot" — only an A03 boot log exists | GOAL.md:27 | full-boot log review evidence | A |
| GOAL §1 every live bug fixed-with-test or listed with reason | GOAL.md:25-26 | a list file in evidence | A |

### 1.4 Human gates and blockers
| Item | Source | Done means | Who |
|---|---|---|---|
| H5.2 in-game session (Z03 login 0.2.1, B03, B06, G02, G07, Onyxia) | HUMAN_GATES.md:58-67 | screenshots saved | O |
| H5.1 first-login smoke answer blank | HUMAN_GATES.md:36-47 | answer line filled (superseded in practice by Z03 screenshots) | O |
| H9 durable GitHub remotes — both repos exist only on this PC | HUMAN_GATES.md:48-52 | private remotes, pushed | O |
| H10 signing secrets offline backup + cert trust on each PC | HUMAN_GATES.md:53-56 | answer line filled | O |
| H3 DB_PASS real value | HUMAN_GATES.md:25 | answer filled | O |
| H4 Ultra-HD pack (blocks Z02, P13) | HUMAN_GATES.md:27 | folder path | O |
| H6 irreversible decisions — box open, list empty | HUMAN_GATES.md:31 | list or close | A+O |
| H7 IDA licence (blocks P9.3/P20.2) | HUMAN_GATES.md:32 | answer | O |
| B-002 no Python on Windows (not a server blocker) | BLOCKERS.md:12-14 | close or keep | A |

### 1.5 Owner decisions open
| ID | Source | Who |
|---|---|---|
| **P17.6 operate publicly?** (blocks P17, P18.5, vote sites, real payments, public feature screenshots) | OWNER-DECISIONS.md:32 | O |
| A04-q Undead Paladin mount quest chain (no data survives) | OWNER-DECISIONS.md:38 | O |
| P19-M1c Karazhan Crypts | OWNER-DECISIONS.md:62 | O |
| P19-I1d / P19-I2b item display ids (`DBC.EnforceItemAttributes`) — 1,169 + 1,466 items | OWNER-DECISIONS.md:54,58 | O |
| P19-G3k 66 door locks + 10 chests (CoA vs live) | OWNER-DECISIONS.md:55 | O |
| P19-I2c Flight Master's Whistle cooldown | OWNER-DECISIONS.md:59 | O |
| P19-N5b 3 NPCs without faction reference | OWNER-DECISIONS.md:53 | O |
| P20-O1 real payment provider | OWNER-DECISIONS.md:69 | O |
| P14.2 remote play enable or not | PLAN.md:92 | O |
| All ~25 "default taken" rows have an empty Owner column (not confirmed) | OWNER-DECISIONS.md:9-31, 46-63, 69-83 | O (confirm) |

### 1.6 COMPARISON.md OPEN rows
| Row | Source | Who |
|---|---|---|
| Full feature parity (inventory) | COMPARISON.md:40 | A |
| Launcher visual quality (owner review; packaged video delivery in progress) | COMPARISON.md:26 | O |
| Website visual quality (owner review) | COMPARISON.md:49 | O |
| Shop payments (mock only) | COMPARISON.md:62 | O |
| Shop live on the realm (P20.18/P20.19) | COMPARISON.md:64 | A then O |

---

## 2. Launcher / patcher

Implemented and evidenced: adoption/seeding, update, verify/repair, foreign-MPQ check, Play + return, sign-in (DPAPI), self-update
(0.3.0→0.3.1, 0.3.2→0.3.3), signed NSIS installer 0.3.4, fresh-profile install 45 GB in 59 s → realm select, uninstall keeps game
files (P16.3-live, P16.4-tests, P16.5-launcher-api-tests, P16.6-e2e1, P16.6-selfupdate, P16.6-ci-completion). Shop tab P20.16.
QoL keywords (bandwidth, pause, schedule, rollback, multi-account, WTF backup, autostart, crash, diagnostics, ui scale, addons,
maintenance, presence) all appear in launcher code.

| # | Gap | Source | Done means | Who |
|---|---|---|---|---|
| L1 | E2E-1 on a **second physical PC over Tailscale** never run; E2E stopped at realm select, not in world | P16.6-e2e1.txt (last lines); PLAN.md:110 | fresh other PC: install → login → update → Play → in world, timed | O (second PC) + A |
| L2 | Code-signing root untrusted on owner PCs; signing/feed keys not backed up offline | HUMAN_GATES.md:53-56; IMPLEMENTATION-NOTES.md:499 | H10 answered | O |
| L3 | `feedCaPin` / feed TLS not wired (Tailscale cert or `tls internal`) | IMPLEMENTATION-NOTES.md:14,72,121; LAUNCHER.md:769 | pinned TLS feed, test | A |
| L4 | Hard-link seeding hazard: a write into a profile file writes into the baseline — open decision | IMPLEMENTATION-NOTES.md:146 | decision recorded + guard + test | A+O |
| L5 | Game-page hero `<video>` does not recover after failure until navigation | IMPLEMENTATION-NOTES.md:495-497 | fix + UI test | A |
| L6 | launcher-art sub-feed with bb-api session token only inferred (tested with static token); `bb-publish sync` does not copy launcher-art | IMPLEMENTATION-NOTES.md:497-499 | live test + sync | A |
| L7 | Spec "open items" still `UNVERIFIED:` (runtime-written files, Caddy+Tailscale cert, `SET realmList` in Config.wtf, repo hosting for CI) | LAUNCHER.md:85,684,769-771 | each tested or closed in the spec | A (+O for hosting, H9) |
| L8 | QoL checklist (Addendum 2) requires "a test or a screenshot" per item; no per-item evidence matrix exists | LAUNCHER.md (Addendum 2) | a table item → test/screenshot | A |
| L9 | Account registration in the launcher depends on P17.2 hosting; feed hosting is the owner PC (Caddy) only | LAUNCHER.md:31,103,610 | P17.2 | A+O |
| L10 | Launcher visual quality = OPEN (owner review) | COMPARISON.md:26 | owner signs off | O |
| L11 | Public signing (OV cert / Azure Trusted Signing) only after P17.6 | LAUNCHER.md:693 | D-entry | O |

---

## 3. Website

48 page routes exist; every route has at least one reference in tests/e2e, tests/shop or tests/a11y **except `/shop/checkout/return`**
(no direct route hit found; "checkout" appears only in shop payments/a11y specs). P18.3: 49 unit + 151 e2e pass. Grep of src/ and
content/ for TODO/FIXME/lorem/coming soon: none. Found:

| # | Gap | Source | Done means | Who |
|---|---|---|---|---|
| W1 | Not deployed: no TLS, no staging URL, no security scan, no public Lighthouse (P18.5 / P17.2) | PLAN.md:176,115 | staging passes scan + Lighthouse ≥ 90 | A after O (P17.6, hosting) |
| W2 | P18.4 content rule broken: feature pages exist for **PARTIAL** rows B01 (mystic-enchantments), D01 (hardcore-trials), E01 (mythic-plus); the build gate only fails N/A-BB/MISSING | website/content/features/*.mdx; P18.3-tests.txt:22; PLAN.md:175 | gate also refuses PARTIAL, or rows reach AUTO-VERIFIED | A |
| W3 | Only 13 feature pages (reference has 45) and 1 news post; timeline/news "from live research" not done | website/content/features, content/news; PLAN.md:175 | every verified row has a page; news + timeline sourced | A |
| W4 | Discord invite is a placeholder `https://discord.example/invite/bronzebeard` | website/content/data/site.yaml:7 | real invite or null | O |
| W5 | Feature pages show "In-game screenshots wait for the owner's decision on public operation" placeholder | website/src/pages/features/[slug].astro:50 | screenshots after P17.6 | O |
| W6 | Shop runs on the mock payment provider only | P20-web-report.txt:19; OWNER-DECISIONS P20-O1 | real provider | O |
| W7 | `/shop/checkout/return` has no direct e2e test | website/src/pages/shop/checkout/return | a Playwright case | A |
| W8 | Email verification / captcha / password reset proven only against the local/mock API (P18.5-api-mock/real), no real mail provider | P18.5-api-real.txt; PLAN.md:115 | real SMTP + captcha keys in staging | A+O |
| W9 | Website visual quality = OPEN (owner review) | COMPARISON.md:49 | owner signs off | O |
| W10 | Lighthouse first run in P18.3 failed READ_FAILED on 6 pages (rerun passed); no Lighthouse on a deployed build | P18.3-tests.txt:224-246 | Lighthouse on staging | A |

---

## 4. Ops

| # | Gap | Source | Done means | Who |
|---|---|---|---|---|
| O1 | **No off-machine backup**: dumps live on the same disk as the DBs; copy is a manual owner task | RUNBOOK.md:117-120; PLAN.md:117 | scheduled off-site copy + restore drill from it | A+O |
| O2 | **Code only on this PC** (no git remote) | HUMAN_GATES.md:48-52 | H9 | O |
| O3 | **No monitoring / alerting** (process, ports, World Initialized, player count) — nothing in scripts or RUNBOOK | PLAN.md:117 | monitor script/unit + alert channel + evidence | A |
| O4 | **No crash auto-restart and no auto-start**: 60-start.sh starts tmux once; cron backups are missed when WSL is down; no Windows task to start WSL/realm at boot | server/scripts/60-start.sh; RUNBOOK.md:280 | restarter (systemd unit or loop) + boot auto-start, tested by kill | A |
| O5 | No log rotation | PLAN.md:117 | logrotate config | A |
| O6 | 24 h soak not done | GOAL.md:27 | soak evidence | A |
| O7 | Release gate tolerates regressions: harness failures in `harness-baseline.txt` and up to 15 gameplay failures that pass on rerun; a known flake (molten-core-magmadar-fierce-blow) | server/scripts/95-gate.sh:8-10; P20-gate4-fix.txt (end) | baseline empty, flakes fixed | A |
| O8 | P17.1 hosting plan, P17.3 security (firewall, fail2ban, least-privilege), P17.5 staged release dev→staging→prod: none started | PLAN.md:114-118 | each exit met | A after O (P17.6, server) |
| O9 | P14.2 remote play not enabled (owner decision) | PLAN.md:92; RUNBOOK.md:143 | D-entry | O |
| O10 | No `docs/FINAL_REPORT.md` with commit hashes of both repos | PLAN.md:99 | written | A |

---

## Counts
- In game / server: 34 inventory items (30 PARTIAL, 1 NEEDS-HUMAN, 2 UNTESTED + NEEDS-HUMAN sub-checks), 1 missing evidence file,
  ~13 P19 batches with ≈ 5,700 open rows (+ ≈ 1,250 part-open/restored-open), 10 PLAN/GOAL items, 9 human gates/blockers,
  10 owner-decision groups, 5 COMPARISON OPEN rows.
- Launcher: 11. Website: 10. Ops: 10.
