# Bronzebeard vs. CoA — scorecard (GOAL.md §3)

Every row: what CoA does (source: `refs/coa-launcher-analysis.md` for the launcher v0.7.6, the CoA core at `4c45493`,
coa-development.org), what we do, and the evidence. A row counts as **WIN** only with evidence; **EQUAL** / **OPEN** rows are
the work list. Last updated 2026-11-12.

## Update pipeline & launcher

| Aspect | CoA | Bronzebeard | Result | Evidence |
|---|---|---|---|---|
| Manifest integrity | unsigned `latest.json` | ed25519-signed manifest, pinned keys, anti-rollback `sequence` | **WIN** | docs/evidence/P16.3-tests.txt (T-SIG, T-ROLL) |
| Download speed | one file at a time | parallel (default 4), bandwidth limit + schedule | **WIN** | P16.3-live.txt: 0.57 s vs 1.74 s sequential (LAN) |
| Resume / verify | `.part` resume, SHA-256 per file | same + verify while downloading | EQUAL+ | P16.3-tests.txt (T-DL) |
| Apply safety | stage → backup → swap, rollback on crash | journaled apply, failpoint test at every step → exact old or new tree | **WIN** (tested) | T-APPLY |
| Rollback to older version | no | yes (any listed release, channel or per PC) | **WIN** | T-ROLL, ui-v3 rollback dialog |
| Channels | one feed | stable (Live) / test (PTR) per account | **WIN** | bb-api /v1/feed/channels |
| Feed access control | public CDN | token / account-gated private feed (Caddy forward_auth) | **WIN** | server/feed/Caddyfile, P16.5 |
| Publisher | not public | `bb-publish` CLI: build/dry-run/diff/promote/rollback/verify/gc/sync, layered releases (no 43 GB copies) | **WIN** | P16.3-live.txt (46.4 GB release in 2 min 27 s) |
| Client adoption | choose folder | adopt existing client with 0 bytes downloaded, profiles Standard/Ultra-HD, baseline protection (D-030) | **WIN** | P16.4-tests.txt, P16.6-d030-reseed.txt |
| Repair | full re-hash | full re-hash + restores only managed files, keeps player WTF/addons | EQUAL+ | T-REPAIR |
| Foreign DBC overrides | not checked | detects any MPQ overriding `DBFilesClient\` | **WIN** | T-FOREIGN |
| Account in launcher | login, account page | login + saved accounts, characters with services (rename/faction/race), stats, armory, world DB, friends, news | **WIN** | P16.5-launcher-api-tests.txt |
| Footprint | Electron, ~250 MB exe | Tauri, small exe | **WIN** | ui-v2 perf report; release exe size (P16.6) |
| Tests | none visible | 173 workspace tests + CI script (fmt, clippy -D warnings, cargo deny) | **WIN** | P16.6-ci.txt |
| Installer / signing / self-update | NSIS + electron-updater | NSIS + code signing + ed25519-signed self-update (0.3.0→0.3.1 proven), portable mode, fresh-install E2E | **WIN** | P16.6-selfupdate.txt, P16.6-e2e1.txt |
| Visual quality | cinematic painted art | Battle.net layout, real client art + Bronzebeard title lettering, 5 cinematic loops, official fonts, axe 0 violations; packaged-app video delivery in progress | OPEN (owner review) | P16.6-ui-v3-shots.txt |

## Server & content

| Aspect | CoA | Bronzebeard | Result | Evidence |
|---|---|---|---|---|
| Realm identity | CoA realm (21 classes) | Bronzebeard: only the 9 original classes, enforced at creation **and** login incl. GMs | **WIN** (for Bronzebeard) | A02/A08 VERIFIED in game |
| Release safety | — | verify-then-deploy gate: build → all Bronzebeard scenarios → backup → deploy → 70-verify; blocked a bad deploy on 2026-11-11 | **WIN** | PROGRESS 2026-11-11 (batch 3 gate) |
| Boot health | 22,187 ERROR lines at our first boot | 18,165 after fixes (−18 %), every pattern triaged | IMPROVING | P7-boot-errors.md, deploy logs |
| Live-parity research | CoA reconstruction | every system researched against live Bronzebeard (53 notes) + real Bronzebeard caches | **WIN** | refs/bronzebeard-live/, refs/external-data-sources.md |
| Missing live systems | Blood Bowl, Raid Trials absent | implemented (modules, scenarios) | **WIN** | P10-E07/D05-fix-verify.txt |
| Player protection | High Risk loses gear on disconnect | disconnect protection | **WIN** | bb-E04-high-risk-disconnect-protection |
| Client UI | CoA "Descension" branding + edits | original Ascension UI restored, Bronzebeard login | **WIN** | Z03-restore-plan.md, in-game shots |
| Ops | — | scheduled backups + restore drill, runbook, reproducible from scratch, guards between installs | **WIN** | P14.1-restore-drill.txt, P14.4-reproduce.txt, RUNBOOK.md |
| Full feature parity | — | 45 rows: see feature-inventory.md | OPEN | inventory |

## Website

| Aspect | CoA (coa-development.org) | Bronzebeard | Result | Evidence |
|---|---|---|---|---|
| Account security | — | SRP6 computed server-side, proven byte-equal with the core + live authserver; CSRF, rate limits, ALTCHA | **WIN** | P16.5-api-tests.txt |
| Honest features | — | feature pages publish only for VERIFIED/AUTO-VERIFIED rows | **WIN** | website gate tests |
| Quality / tests | — | 52 unit + 151 e2e, Lighthouse 98–100 | **WIN** | P18.3-tests.txt |
| Visual quality | — | grimfallwow.com layout at official-WoW quality: real client art + realm-title logo, video hero, 9 class pages, database search, official WoW fonts; Lighthouse 94–100 | OPEN (owner review) | website/screenshots/SHOTS.txt |

## Shop (P20: the live Ascension store vs ours; the live column is spec §1, evidence in docs/systems/P20-shop-spec.md)

| Aspect | Ascension (live) | Bronzebeard | Result | Evidence |
|---|---|---|---|---|
| Surfaces | web shop + Store tab of the Vanity Collection; `/shop` opened the browser | web `/shop/*` + launcher Shop tab + Vanity Store tab + new in-game Shop window, one wallet and one purchase path | **WIN** (built) | P20-web-report, P20-launcher-report, P20-core-report |
| Catalog | per-realm web catalog | 943 offers from the client's VanityCollection.dbc + evidenced store items + bundles; 0 power items (fail-closed) | EQUAL+ | P20-core-report (catalog counts) |
| Product art | 48 px icons + in-game model preview | real product renders from the client's own models (822 renders + 121 composites), female variants, 3D viewer (1,094 GLBs pass glTF validation) | **WIN** | P20-renders-report, P20-redesign-report |
| Purchase safety | popup → "Purchasing Item..." | one idempotent transaction, append-only ledger, double-submit/concurrency/forged-webhook tests | **WIN** | P20-web-report (19 integration tests), P20-gate4-fix (concurrency scenario) |
| Delivery | collection unlock; PayPal DP "within 3 hours" | worker: unlock / bags / mail when offline, gifts by mail, services at login, retries + auto refund | **WIN** (scenarios) | bb-P20-* scenarios (P20-core-report) |
| Gifts, wishlist + sale alerts, compare, undo, spending limit | wishlist heart only | all of them (spec §13.5 QoL 1–20) | **WIN** | spec §13.5, website shop suite 21/21, launcher UI tests 15/15 |
| Honest shop | x4 DP events, $50/$100 spend-gated mounts | no fake scarcity, real sale prices, promos exist but default off, TEST labels | **WIN** | spec §13.6, shop-promos.tsv (all disabled) |
| Payments | real money (PayPal etc.) | mock provider only (owner P20-O1), refused in production config | OPEN (owner adds a real provider) | P20-web-report §mock guards |
| Accessibility | — | axe 0 violations (web + 34 launcher states), Lighthouse ≥ 90, keyboard-only tests | **WIN** | P20-web-report, P20-launcher-report |
| Live on the realm | — | release gate pending (P20.18), in-game acceptance pending (P20.19, owner) | OPEN → P20.18/P20.19 | PLAN.md § P20 |

Final scoring in P15: every OPEN row must become WIN or EQUAL with evidence.
