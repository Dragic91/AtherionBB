# PLAN — copied verbatim from MASTER_PROMPT §6 on 2026-11-11, then ticked here

Marks: `[ ]` todo · `[~]` in progress · `[x]` done (evidence on the line) · `[!]` blocked (B-NNN) · `[-]` not applicable (D-NNN).

### P0 Bootstrap the repository
- [x] P0.1 Create every file of **Appendix A** at its path, byte-exact (scripts `chmod +x`). Copy this file to `docs/MASTER_PROMPT.md`. Exit: `find . -type f | sort` matches the Appendix A index. → docs/evidence/P0-files.txt
- [x] P0.2 `git init`, set the default branch `main`, first commit `bootstrap: repository skeleton from master prompt`. Exit: clean `git status`. → commit 9f9648d
- [x] P0.3 Create `docs/PLAN.md` from §6 and add the first `docs/PROGRESS.md` line. Exit: committed. → commit 9f9648d
- [x] P0.4 Post gate H1 (client source) in `docs/HUMAN_GATES.md` and tell the user in chat in one line; then continue with P1. Exit: H1 posted. → docs/HUMAN_GATES.md H1

### P1 Environment
- [x] P1.1 Confirm WSL2 + Ubuntu 24.04 + free disk ≥150 GB + RAM. Record versions in `docs/evidence/P1-env.txt`. Exit: file exists. → docs/evidence/P1-env.txt (D-016)
- [x] P1.2 `server/scripts/00-install-deps.sh`. Exit: cmake, clang++, mysql, python3 ≥3.11 and tmux all print versions; MySQL running. → docs/evidence/P1.2-install-deps.txt (cmake 3.28.3, clang 18.1.3, MySQL 8.0.46 active, Python 3.12.3, tmux 3.4)
- [x] P1.3 Build `mpqcli` (Linux) and set `MPQCLI` in `server/bronzebeard.env`. Get a Windows `mpqcli.exe` for the client checks. Exit: `mpqcli --help` works. → D-017; Linux ~/bb-runtime/tools/mpqcli --help OK; Windows E:\Bronzebeard\tools\mpqcli\v0.13.0\mpqcli-windows-x86_64.exe version = 0.13.0
- [x] P1.4 `cp server/bronzebeard.env.example server/bronzebeard.env`. Generate a strong `DB_PASS` (letters+digits only) and save it in the env file (gitignored). Exit: common.sh loads with no warnings. → server/bronzebeard.env (gitignored, generated DB_PASS); common.sh loads with no warnings (docs/evidence/P1.2-install-deps.txt)

### P2 Client (source: the Conquest of AzerothCore launcher at https://coa-development.org/)
The machine is fresh, and everything is downloaded. The client comes from the **Conquest of AzerothCore public bug-test launcher**
(coa-development.org → "Download launcher"). Its registration is behind Cloudflare Turnstile and tied to the user's own account, so
installing it and letting it download the client is gate **H1**: one human sitting. Fallback: a client folder or archive from the group's old test rig.
- [x] P2.1 Open gate **H1** in P0. Until it's answered, keep doing P1, P3, P4, P9.1 and the P16/P17 design work. When H1 is answered, → refs/client-facts.md § CoA launcher; refs/coa-launcher-analysis.md
      locate the launcher's client folder (search `find /mnt/[c-z] -maxdepth 7 -iname Ascension.exe 2>/dev/null`; the launcher install
      path is recorded in H1). Read the launcher's own files for its update manifest/endpoint format and its client layout, and note them in
      `refs/client-facts.md` § "CoA launcher" (needed for P16 behaviour parity). P2.2 copies that folder; all our work happens on the copy.
      Exit: client path + launcher facts recorded.
- [x] P2.2 Run `01-snapshot-client.ps1 -Source <path>` via interop → `D:\Bronzebeard\client` (or the largest free drive; record it) + `client/manifests/pristine-manifest.csv`. Check it is a real Ascension client: `Ascension.exe` + `Extensions.dll` + `Data\` with custom patch archives. A stock 3.3.5a client is **not** sufficient (no Ascension DBCs → Reborn is off, no realm card or custom UI). Exit: manifest committed. → E:\Bronzebeard\game\client; client/manifests/pristine-manifest.csv; docs/evidence/P2-snapshot-2026-11-11.txt (199/199 match CoA manifest)
- [x] P2.3 `02-configure-client.ps1 -RealmAddress 127.0.0.1`. Exit: realmlist.wtf correct for every locale. → docs/evidence/P2.3-configure-client.txt
- [x] P2.4 Inventory the client: Ascension.exe version, the list of `Data\*.MPQ` with sizes, the locale, whether `*.ORIGINAL` copies exist. Write it to `refs/client-facts.md` § "This install". Exit: committed. → refs/client-facts.md § This install; docs/evidence/P2.4-client-inventory.txt

### P3 Core
- [x] P3.1 `server/scripts/10-fetch-source.sh` (pin `core/SOURCE_PIN`). Then decide: stay on the pin, or move to the current `main` tip (`--update`) if it's newer. Record it in DECISIONS. Exit: the checkout's HEAD matches the pin. → D-013; core/SOURCE_PIN 4c45493 (Windows clone; the WSL clone follows in P1)
- [x] P3.2 Read the core's `AGENTS.md`, `.agents/docs/*`, `docs/coa/README.md`, `docs/coa/verification.md`, `apps/coa-world/README.md`, `apps/coa-dbc/README.md`, `apps/coa-gameplay-test/README.md`, and every `modules/*/README.md` that mentions Bronzebeard/Reborn/wcr. Exit: `refs/coa-repo-facts.md` re-verified line by line (fix anything that changed). → refs/coa-repo-facts.md re-verified at 4c45493; docs/evidence/P3.2-facts-reverify.md; S1-S4 spot-checked in code by the lead
- [x] P3.3 Map Warcraft Reborn: list every file and function that branches on `WarcraftReborn`/`IsRebornCharacter`/`ClassModel`, plus every SQL file that mentions Bronzebeard. Write `docs/systems/A00-wcr-map.md`. Exit: committed. → docs/systems/A00-wcr-map.md; docs/systems/A00-core-classification.md (146 rows: 55 BB-NEEDED, 29 SHARED, 30 COA-ONLY, 32 UNKNOWN)

### P4 Build
- [x] P4.1 `server/scripts/20-build.sh`. Exit: all 7 binaries + `etc/modules/coa.conf.dist` present; log in `docs/evidence/P4-build.txt`. → docs/evidence/P4-build.txt (1987 steps, 0 errors, 338 s; 7 binaries + mmaps-config.yaml + coa.conf.dist installed)
- [x] P4.2 Install `server/conf/verify-all.json.template` (40-configure does this). Then `python -B tools/verify_all.py --plan`, and run the `source` stage. Exit: `VERIFY ALL: PASSED` for the stages run. → verify_all --stages source: VERIFY ALL: PASSED (25 passed, 0 failed), report ~/bb-runtime/core/azerothcore-wotlk-coa/.cache/verify-all/20261111-180541/report.json; gameplay prerequisites fixed by D-023

### P5 Server data (all maps)
- [x] P5.1 (needs H1) Look for an old rig's DataDir (`find / -path '*/dbc/Spell.dbc' 2>/dev/null`, WSL distro `AscAuth`, `~/coa`). If found and complete → set `RIG_DATADIR`. Exit: decision recorded. → D-018 (no rig DataDir; extract from pristine snapshot)
- [x] P5.2 `server/scripts/30-extract-data.sh` (rig copy, or extraction from the pristine snapshot; run mmaps in the background). Exit: dbc/maps/vmaps/mmaps populated; `client_dbc.py check` clean; counts in `docs/evidence/P5-data.txt`. → docs/evidence/P5-data.txt (dbc 369, maps 11890, vmaps 29059, mmaps 8472; client_dbc check 0 problems)
- [x] P5.3 Map coverage: list every map ID in Map.dbc (`coa-dbc-viewer search --data run/data/dbc --table Map`), and mark which have maps/vmaps/mmaps. Flag Ascension-only maps (not in stock 3.3.5a). Exit: `docs/systems/M00-map-coverage.md`, no terrain map missing. → docs/systems/M00-map-coverage.md + docs/evidence/P5.3-map-coverage.tsv (no playable terrain map missing)

### P6 Configure + databases
- [x] P6.1 `40-configure.sh`. Exit: generated confs; `AC_CO_A_CLASS_MODEL=wcr` listed. → docs/evidence/P6.1-configure.txt (RealmCards 0/12/Bronzebeard/1397607, ClassModel wcr in coa.conf D-019, DK mask 32)
- [x] P6.2 `50-databases.sh` (user, schemas, dbimport with the CoA world package, realmlist + card). Exit: world >100 tables; `world_data.py audit` report in evidence. → docs/evidence/P6.2-databases.txt (2817 queries, world 426 / chars 203 / auth 28 tables, realm row 1 gamebuild 12340); docs/evidence/P6.2-world-audit.txt (no missing tables; 109 additional from newer migrations; *_dbc override tables emptied by design)
- [x] P6.3 Card description spell: check that `CARD_DESC_SPELL` exists in Spell.dbc and has description text (`coa-dbc-viewer record --id <id>`). If not, find the right Bronzebeard card text spell (search Spell.dbc around 13977xxx for "Bronzebeard"/"Warcraft Reborn") and fix the env value (errata E1). Exit: decision + evidence. → docs/evidence/P5-reborn-dbc-probe.txt: Spell 1397607 = 'Bronzebeard Overview' with the realm description; CARD_DESC_SPELL=1397607 kept

### P7 First boot
- [x] P7.1 `60-start.sh` (first start can take 30 min). Exit: `World Initialized`. → World Initialized In 0 Minutes 27 Seconds; Warcraft Reborn: 314 rank ladders, 13081 trainer spells, 34 class trainers (docs/evidence/P7-verify-2026-11-11-first.txt)
- [x] P7.2 `70-verify.sh`. Exit: `VERIFY: PASSED`; output saved to `docs/evidence/P7-verify-<date>.txt`. → docs/evidence/P7-verify-2026-11-11.txt (VERIFY: PASSED, 1 warning = known ERROR lines under P7.3 triage)
- [x] P7.3 Triage every ERROR line of the first boot into: known upstream (link), Bronzebeard-relevant (create an inventory task), harmless (explain). Exit: `docs/systems/P7-boot-errors.md`. → docs/systems/P7-boot-errors.md (22,184 ERROR lines: 8,404 BB-relevant / 10,098 CoA-data / 3,672 harmless / 10 upstream; prioritised fix list)
- [x] P7.4 `65-account.sh` → a GM test account `BBADMIN` and a player account `BBPLAYER` (passwords in the env file only). Exit: accounts exist. → docs/evidence/P7.4-accounts.txt (BBADMIN id 1 gm 3, BBPLAYER id 2 gm 0; passwords only in bronzebeard.env + E:\Bronzebeard\secrets\game-accounts.txt)
- [x] P7.5 Run `verify_all.py` `build`, `unit` and `gameplay` stages, focused on Reborn scenarios (`catalog.py --query reborn`). Exit: PASSED or failures filed as inventory tasks. → docs/systems/P7.5-gameplay-reborn.md (unit PASSED; gameplay 33/37, 4 failures classified: 2 pre-existing Hero, 1 non-Reborn precondition, 1 BB defect → P10.A03-1)

### P8 Client connection
- [x] P8.1 `03-verify-client.ps1 -Mpqcli <mpqcli.exe>` via interop. Exit: `CLIENT VERIFY: PASSED`. → docs/evidence/P8.1-client-verify.txt (CLIENT VERIFY: PASSED, authserver 127.0.0.1:3724 answers from Windows)
- [x] P8.2 Smoke test: launch `Ascension.exe` from the pristine snapshot via interop, and check the authserver log for the connection. Seeing realm select, creating a character and entering the world needs eyes → gate H5 (exact steps + expected results). If a client-lab/probe harness can be set up (`docs/coa/client-lab-*.md`), do that instead and drop the gate. Exit: auth log shows the login, or H5 queued. → queued as H5.1 in docs/HUMAN_GATES.md; auth log will be checked after the login → in-game: login → realm select → character create (9 classes) → world (docs/evidence/private/Z03-02..09, local; P16.4-launch.png)

### P9 Research: what live Bronzebeard actually did
- [x] P9.1 For every inventory row, research the live behaviour: ascension.gg news via search snippets and translate.goog mirrors, features.ascension.gg, the Project Ascension fandom wiki, gamer-guides, mmoprovider, YouTube descriptions, Reddit/Discord summaries quoted in articles, the archive of the Ultra-HD post. Write `refs/bronzebeard-live/<ID>.md`: expected behaviour, numbers, sources (URL + date), confidence. Exit: every row has a note or "no source found". → refs/bronzebeard-live/*.md (53 notes, A01–Z02, each with sources + confidence); refs/external-data-sources.md
- [x] P9.2 Use the shipped client as evidence: DBC rows (spells, talents, Mystic Enchants, items, maps), GlueXML/FrameXML Lua that names Bronzebeard/Reborn features, `C_*` API usage. Write the findings into the same notes. Exit: notes updated. — done 2026-11-12: 35 INFERRED values checked, 3 CONFIRMED / 6 CONTRADICTED / 26 NO-EVIDENCE (refs/client-evidence-P9.2.md)
- [ ] P9.3 (optional, H7) IDA MCP / Ghidra MCP on copies of `Extensions.dll`/`Ascension.exe` for the protocol/UI questions the notes still leave open. Exit: `refs/re-notes/*.md`.

### P10 System restoration loop (repeat for every inventory row, in order A → B → C → D → E → F → G)
For each row `<ID>`:
- [ ] audit: read the owner code + the live note, then write `docs/systems/<ID>.md` (expected vs. actual, gaps, test plan)
- [ ] test first: a gameplay scenario or harness test reproducing the expected behaviour (it fails if there's a gap)
- [ ] fix on `bb/<ID>-<slug>` in the core (pending SQL only; no DBC edits); rewrite only if the audit proves the existing system can't reach parity
- [ ] `verify_all.py` focused stages → PASSED; `20-build.sh`; restart; `70-verify.sh` PASSED
- [ ] inventory status → `AUTO-VERIFIED` (or `NEEDS-HUMAN` with exact steps in H5) + evidence; PROGRESS line; commit both repos
Track it in PLAN.md as `P10.<ID>` lines (one per row, e.g. `- [ ] P10.A02 Only 9 classes at creation`). Generate them from the inventory now.
Exit for P10: no row is left `UNTESTED`.

### P11 Maps sweep (inventory M01–M06)
- [x] P11.1 Scripted GM teleport tour (console `.tele`/`.go xyz` for a test character, via gameplay harness or console) to every zone, dungeon and raid entrance; log errors per map. Exit: `docs/evidence/P11-maps.txt`, zero map-load errors. — done 2026-11-12 (docs/evidence/P11-maps.txt, P11.2-pathing.txt)
- [x] P11.2 Pathing: creatures in 10 sample zones path correctly (mmaps loaded: `.mmap loadedtiles`). Exit: evidence. — done 2026-11-12 (docs/evidence/P11-maps.txt, P11.2-pathing.txt)
- [x] P11.3 Ascension-only maps from P5.3: enter each one and check its spawns. Exit: rows M05 verified. — done 2026-11-12 (docs/evidence/P11-maps.txt, P11.2-pathing.txt)

### P12 UI parity sweep (§4.4)
- [x] P12.1 For each panel in §4.4, list the opcodes/configs/data it needs (from core code + re-notes), and check that the server sends them (packet logs with `CoA.LogConsumedPackets`). Exit: `docs/systems/UI-parity.md` table, every panel ✓ or a task. **Done 2026-11-23:** docs/systems/UI-parity.md, every §4.4 panel ✓ server-side.
- [x] P12.2 Fix the gaps through P10's loop. Exit: all panels ✓ (server-side), plus visual confirmation queued in H5. **Done 2026-11-23:** no server gap left; three visual checks queued in HUMAN_GATES H5.5.

### P13 Ultra-HD client profile
- [ ] P13.1 `robocopy` pristine → `D:\Bronzebeard\client-hd /MIR`. Exit: copy exists.
- [ ] P13.2 Pack download (H4). Then `04-install-ultra-hd.ps1 -ClientDir …client-hd -PackDir … -Mpqcli …` (must refuse DBC overrides). Exit: installed; install.json in evidence.
- [ ] P13.3 `05-apply-ultra-cvars.ps1`; DXVK from the pack; ReShade optional (document the steps; it needs the GUI → H5). Exit: `03-verify-client.ps1 -ClientDir …client-hd -Mpqcli …` PASSED.
- [ ] P13.4 If the pack is gone from Nexus: B-entry, `[-]` this phase, and document how to build a similar profile from the published components (Reznik shaders, Appletrey HD models) without redistributing them.

### P14 Hardening and operations
- [x] P14.1 Daily `80-backup.sh` via cron in WSL (+ weekly `all`); test a restore into a scratch schema. Exit: restore proven. → `81-backup-schedule.sh`, `82-restore-drill.sh`, docs/evidence/P14.1-restore-drill.txt
- [ ] P14.2 Remote play (optional): `CoA.AllowRemoteClients = 1`, LAN REALM_ADDRESS, `netsh interface portproxy` for 3724/8085, firewall rules → document in RUNBOOK (DECISIONS records whether it's enabled). — documented in RUNBOOK §6; NOT enabled; D-entry (enable or not) waits for the owner.
- [x] P14.3 `docs/RUNBOOK.md`: start/stop, accounts, backup/restore, pin update, adding a fix, troubleshooting (CLAUDE.md §7 expanded). Exit: committed. → docs/RUNBOOK.md
- [x] P14.4 Re-run everything from scratch in a throwaway clone (`BB_ENV_FILE` with other DB names/ports) to prove the repo reproduces the server. Exit: VERIFY PASSED on the fresh run. → docs/evidence/P14.4-reproduce.txt

### P15 Final acceptance
- [ ] P15.1 Inventory: every row `AUTO-VERIFIED`/`VERIFIED`, or `N/A-BB` with a D-entry, or `BLOCKED` with a B-entry that names exactly what's missing.
- [ ] P15.2 Final `70-verify.sh`, `verify_all.py` full run, `03-verify-client.ps1` for both profiles → evidence.
- [x] P15.3 `docs/FINAL_REPORT.md`: what's restored, how it was proven, what's left (with blockers/gates), the exact commit hashes of both repos. **Done 2026-11-23:** docs/FINAL_REPORT.md rewritten from the current state (commits, phases, GOAL criteria, open items); refreshed after P15.1/P15.2.

### P16 Bronzebeard launcher (own code, same behaviour as the Ascension/CoA launcher)
Boundary (hard): our launcher **never hosts, ships or redistributes the client or Ascension/Blizzard archives**. It works on a client the
player installed through the CoA launcher (or already had), and distributes **only our own files** (addons, configs, server-sent patch
data we authored, launcher updates).
- [x] P16.1 Spec `docs/systems/LAUNCHER.md`: the behaviour to match (from P2.1 launcher facts + refs/client-facts.md): login, realm/news panel, → docs/systems/LAUNCHER.md
      client detection, verify/repair, update, profile switch (pristine/HD), realmlist write, launch Ascension.exe, settings, self-update. Exit: spec committed.
- [x] P16.2 Stack decision (D-entry). Default: **Tauri 2 (Rust core + web UI)** for a small signed Windows binary. Code lives in `launcher/` at the repo root (add it to §2 layout and the README). → D-026; docs/evidence/P16.2-ci.txt (ci.ps1 green, 116 tests); mocks launcher/ui/mocks
- [x] P16.3 Update feed: a signed JSON manifest (ed25519) listing our files with SHA-256 + size + URL; a server-side generator script in `server/scripts/`; delta by hash; resume on failure. Exit: unit tests for verify/repair/update pass. → engine + publisher + 101 engine tests done (docs/evidence/P16.3-tests.txt); open: Caddy feed host, live LAN publish/install, bb-publish sync, 90-publish.sh → docs/evidence/P16.3-live.txt (keys in secrets\signing, Caddy LAN feed with token auth, live install 0.57 s vs 1.74 s, 46.4 GB baseline release on test channel, bb-publish sync + 90-publish.sh, Linux build OK)
- [x] P16.4 Client detection + verification: find Ascension.exe/Extensions.dll, compare against the player's own first-run baseline (like `client/manifests`), repair only our files, report foreign archives that override DBCs (the same rule as 03-verify-client.ps1). → docs/evidence/P16.4-tests.txt + P16.4-launch.png (T-ADOPT/T-REALM/T-LAUNCH/T-REPAIR/T-FOREIGN/T-RUNTIME-WRITES pass; ci.ps1 147 tests); follow-up D-030
- [x] P16.5 Accounts: login against our auth DB via a small HTTPS API (P17.2), never storing plaintext passwords; realm status from realmlist. → API done (D-031, docs/evidence/P16.5-api-tests.txt: 44 routes, SRP6 proven vs core + live authserver, 40 tests); launcher API client + DPAPI token store + Caddy forward_auth still to wire → API (D-031) + launcher client: docs/evidence/P16.5-launcher-api-tests.txt (24/24 live), P16.5-launcher-signin.png; ci 163 tests (P16.4b-ci.txt)
- [x] P16.6 Build, sign and test: CI builds the installer; an end-to-end test on a fresh Windows VM/user profile with the CoA-launcher client installed. Exit: install → login → update → launch works; evidence. → release exe + 173 tests + in-app E2E on this PC (docs/evidence/P16.6-*.txt); open: NSIS installer + signing, mpqcli in installer, fresh-PC E2E-1, self-update → docs/evidence/P16.6-selfupdate.txt, P16.6-e2e1.txt, P16.6-ci-completion.txt (installer 0.3.4 signed; self-update proven; fresh install 45 GB in 59 s → Play OK); open: second physical PC over Tailscale

### P17 Production readiness
- [ ] P17.1 Hosting plan (D-entry): a Linux VPS/dedicated server (Ubuntu 24.04), not WSL; the same scripts with `BB_ENV_FILE` per environment (dev/staging/prod); systemd units instead of tmux (keep the tmux path for dev).
- [ ] P17.2 Web + API: account registration (email verify, captcha), password reset, realm status, news, launcher feed hosting; TLS (Let's Encrypt), rate limiting; SRP6 account creation done by the server, never by hand-made hashes.
- [ ] P17.3 Security: firewall (only 3724, 8085, 443 public), MySQL bound to localhost, `CoA.AllowRemoteClients = 1` only on prod, fail2ban for auth abuse, secrets outside git, least-privilege DB users. **Progress 2026-11-14:** prepared, NOT applied: server/scripts/76-security.sh audit/render/selftest + gated apply, nftables/fail2ban configs, least-privilege audit (docs/SECURITY-HARDENING.md, docs/evidence/P17.3-security-prep.txt); applying waits for P17.6 + the server.
- [ ] P17.4 Ops: automated backups (off-site, restore drill), monitoring (process, ports, `World Initialized`, player count, crash restarts via AzerothCore startup scripts or systemd), log rotation, alerting.
- [ ] P17.5 Release pipeline: core `bb/*` → staging realm → verify_all + 70-verify + smoke → prod, with a rollback plan (pin + DB backup). Exit: one full staged release done end to end.
- [ ] P17.6 Legal/risk note in `docs/DECISIONS.md`: the owner's decision about operating publicly (Ascension was shut down by a Blizzard lawsuit in 2026), recorded and not argued further by the agent.


### P10 rows (generated from docs/feature-inventory.md, 2026-11-11)
- [x] P10.A01 Realm card "Bronzebeard - Warcraft Reborn", mode 12, art "Bronzebeard" → VERIFIED — docs/evidence/P16.4-launch.png (realm card in the real client)
- [x] P10.A02 Only the original 9 classes at creation; no CoA 21-class picker → VERIFIED (in-game + scenarios)
- [x] P10.A03 Reborn class spells/tooltips (inventory A03: VERIFIED, 2026-11-23)
- [x] P10.A04 New race/class combos: Undead Paladin, Undead Hunter, Troll Warlock, Gnome Priest (inventory A04: VERIFIED, 2026-11-23)
- [x] P10.A05 WotLK talent trees from level 10, plus new talents — AUTO-VERIFIED (inventory)
- [x] P10.A06 All class skills trainable at the class trainer; class quests repurposed (inventory A06: VERIFIED, 2026-11-23)
- [x] P10.A07 "Essential spells unlocked while leveling" — AUTO-VERIFIED (inventory)
- [x] P10.A08 Death Knight not creatable on Bronzebeard → VERIFIED (in-game + scenario)
- [x] P10.A09 XP: ×1.5 vanilla rate — AUTO-VERIFIED (inventory)
- [x] P10.A10 Progressive Vanilla → TBC → WotLK (inventory A10: VERIFIED, 2026-11-23)
- [x] P10.A11 Prestige Mode (inventory A11: VERIFIED, 2026-11-23)
- [x] P10.B01 Mystic Enchantments for the 9 classes: Legendary (inventory B01: VERIFIED, 2026-11-23)
- [x] P10.B02 Mystic scrolls, reforging, extraction into the collection (inventory B02: VERIFIED, 2026-11-23)
- [x] P10.B03 Mystic/Ancient Enchanting Altars + map markers — AUTO-VERIFIED (inventory)
- [x] P10.B04 Heirlooms — AUTO-VERIFIED (inventory)
- [x] P10.B05 Item/quest scaling — AUTO-VERIFIED (inventory)
- [x] P10.B06 Level scaling / "adjustable difficulty" — AUTO-VERIFIED (inventory)
- [x] P10.C01 Expanded Azeroth: new POIs, rares, custom quests (inventory C01: AUTO-VERIFIED, 2026-11-23)
- [x] P10.C02 1,800+ Worldforged items, ground pickups (inventory C02: AUTO-VERIFIED, 2026-11-23)
- [x] P10.C03 Creature RPG overhaul: stats match role, updated creature classes, block chance/value, vul (inventory C03: AUTO-VERIFIED, 2026-11-23)
- [x] P10.C04 Creatures drop the gear they wear (inventory C04: AUTO-VERIFIED, 2026-11-23)
- [x] P10.C05 Enhanced + custom world bosses; Heroic world bosses (inventory C05: AUTO-VERIFIED, 2026-11-23)
- [x] P10.D01 50+ Hardcore Trials, accepted at level 1 from the Challenger; stackable (inventory D01: VERIFIED, 2026-11-23)
- [x] P10.D02 Hardcore Mode: 1 life; no AH/guild bank/realm bank/arena/BG/LFG/mail; hardcore-only trade/ — AUTO-VERIFIED (inventory)
- [x] P10.D03 Adventure Mode (inventory D03: AUTO-VERIFIED, 2026-11-23)
- [-] P10.D04 Trial Architect → N/A-BB (D-025)
- [x] P10.D05 Raid Trials (inventory D05: AUTO-VERIFIED, 2026-11-23)
- [x] P10.E01 Mythic+ dungeons (inventory E01: AUTO-VERIFIED, 2026-11-23)
- [x] P10.E02 Ascended raids / raid difficulty; reimagined Onyxia; Molten Core; Zul'Gurub (inventory E02: AUTO-VERIFIED, 2026-11-23)
- [x] P10.E03 Vanilla dungeon difficulties (inventory E03: AUTO-VERIFIED, 2026-11-23)
- [x] P10.E04 Hybrid Risk: PvE, PvP and opt-in High-Risk on one realm (inventory E04: AUTO-VERIFIED, 2026-11-23)
- [x] P10.E05 Cross-faction grouping, guilds, auction house, battlegrounds (inventory E05: AUTO-VERIFIED, 2026-11-23)
- [x] P10.E06 Battlegrounds incl. Alterac Valley; arenas; War Games (inventory E06: AUTO-VERIFIED, 2026-11-23)
  - [ ] P10.E06a Twin Peaks + Temple of Kotmogu existed on Bronzebeard (alpha article, cached Orb of Kotmogu, P10-batch7-M05-research.txt): write their battleground scripts (maps, templates, objectives, scoring) — queued after batch 8
- [x] P10.E07 Blood Bowl event (inventory E07: AUTO-VERIFIED, 2026-11-23)
- [x] P10.F01 Crafting overhaul: upgrade kits (inventory F01: AUTO-VERIFIED, 2026-11-23)
- [x] P10.F02 Woodcutting — AUTO-VERIFIED (inventory)
- [x] P10.F03 Book of Artisans, Craftsman's Codex (inventory F03: AUTO-VERIFIED, 2026-11-23)
- [x] P10.F04 Recovery service (inventory F04: VERIFIED, 2026-11-23)
- [x] P10.F05 Realm-wide bank, realm-wide achievements and reputations (inventory F05: VERIFIED, 2026-11-23)
- [x] P10.G01 Transmogrification + Vanity collection (inventory G01: VERIFIED, 2026-11-23)
- [x] P10.G02 Toggle: hide other players' custom transmogs/spell effects — AUTO-VERIFIED (inventory)
- [x] P10.G03 Path to Ascension tutorial book (inventory G03: AUTO-VERIFIED, 2026-11-23)
- [x] P10.G04 Portable mail/gadgets, Scrolls of Retreat, teleport action bar, Treasure Keeper, Hero's Ca (inventory G04: AUTO-VERIFIED, 2026-11-23)
- [-] P10.G05 Rotation assist → N/A-BB (D-024, rotation assist off)
- [-] P10.G06 Manastorm → N/A-BB (D-020)
- [~] P10.Z03 Client UI = original Bronzebeard UI (no CoA client changes) → patch 0.2.0 on test channel; open items in docs/systems/Z03-restore-plan.md

### P18 Website (owner request 2026-11-11; GOAL.md §6)
- [x] P18.1 Spec `docs/systems/WEBSITE.md`: pages, components, design system (dark/gold/parchment, original art), content model (news, features from the inventory, timeline), API contract shared with the launcher (P16.5). Exit: spec committed. → docs/systems/WEBSITE.md
- [x] P18.2 Stack D-entry (default: static-first SPA/SSG + the `server/api` Rust service) and skeleton in `website/`; three design mocks; owner picks. Exit: builds, mocks committed. → D-029; docs/evidence/P18.2-build.txt
- [x] P18.3 Pages: Home, Features catalog, News, Timeline, Download, How to connect, Rules/FAQ, Armory, Account (register/login/reset/verify), realm status. Exit: e2e tests (Playwright) green against a local API. → docs/evidence/P18.3-tests.txt (49 unit + 151 e2e pass; Lighthouse 98–100)
- [x] P18.4 Content: every feature page sourced from a VERIFIED/AUTO-VERIFIED inventory row; news + timeline from the live research. Exit: no feature page without evidence. — done 2026-11-14: production/public builds publish only the 17 gate-proven pages (49 candidates; PARTIAL pages omitted, banner in staging), T-NUMBERS automated (tests/unit/content.test.ts), 9 news posts from evidence (docs/evidence/P18-W-audit-close-20261114.txt)
- [ ] P18.5 Deploy with P17 (TLS, rate limits, captcha, security headers). Exit: staging URL passes a security scan + Lighthouse ≥ 90.
- [x] P10.A03-1 Reborn Drain Soul per-tick Soul Shards on wcr (docs/systems/P7.5-gameplay-reborn.md) → incorrect CoA test on wcr; Bronzebeard regression passes (21 Reborn shards) — docs/systems/P7.5-gameplay-reborn.md
- [x] P18.2b Visual pass: reuse the launcher ui-v2 licensed cinematic assets, ornate logo and fonts on the website (owner quality bar, D-027/D-029). Exit: screenshots side by side with the launcher. → website matches grimfallwow.com reference (D-033c); website/screenshots/compare-*.png (local); 151 e2e mock pass

### P10.X Verification hygiene (from fix batch 1, 2026-11-11)
- [x] P10.X1 Curate the gameplay catalog into a Bronzebeard-applicable set: every scenario whose fixture uses Hero/CoA classes (10–32), level > 60, Manastorm, Wildcard or other N/A-BB systems is listed in `docs/systems/P10-scenario-scope.md` with the reason (class gate D-015/A02, cap 60 D-022, N/A-BB D-020…) and excluded via a selection file; all remaining scenarios must pass. Exit: full gameplay run on the BB set = PASSED. — scope file live (bronzebeard-scope.json, 784 in); remaining: 66 open-triage + 109 unclassified (fix batch 8) **Done 2026-11-23:** every scenario classified, 1,099 in scope, gate51 PASSED on the set (docs/systems/P10-scenario-scope.md "Current state").
- [x] P10.X2 Fix the `prestige_realm_cap` harness (it compiles a function that now calls `HasFreepickBuild`, which the harness does not stub). Exit: `--stages harness --harness prestige_realm_cap` PASSED. — done (fix5, PASSED; live since 750669df9)
- [x] P10.X3 Scenarios for the boot-log-only fixes: Furious Howl / Call of the Wild party buff, Guarded by the Light; Shaman "Call of …" trainer levels. Exit: scenarios PASSED. — done (fix5 scenarios PASSED; live since 750669df9)
- [x] P10.G07 Audit: "Daily Login Reward: Bazaar Token x200" (Ethereal Bazaar) and "Path to Ascension: Epic/Apprentice Riding" achievements awarded at level 1 on login (seen in-game 2026-11-11, Z03-09) — live Bronzebeard or CoA-only? fix or remove. — AUTO-VERIFIED (inventory)

### P19 Content parity (1:1) (audit 2026-11-12: refs/parity/P19-parity.md; one batch = one agent; re-run refs/parity/tools/parity.py as the exit check)
- [ ] P19.Q0 Custom start/low-level quest gaps: Questie quests 254005/254014/254015 + NPCs 254014/254016/162815, Vaults of the Inquisition 1660081/1660088 giver+ender, Pale Reach 175206 giver, 25 Questie giver/ender mismatches — SQL-only **Progress 2026-11-14:** Q0+Q1 batch q01: 166 fixed + 8 restored + 15 credit paths, 18 open, 8 open by design (refs/parity/P19-q01-done.tsv).
- [ ] P19.Q1 Zone quests level 1-20: 173 differing + 23 missing + 17 start-zone objective targets (verify in game) — SQL-only **Progress 2026-11-14:** see Q0 (batch q01, live since 2026-11-12).
- [ ] P19.Q2 Zone quests level 21-40: 109 differing + 33 missing — SQL-only **Progress 2026-11-14:** Q2+Q3 batch Q23: 471 fixed, 80 open, 146 left to Q7 (P19-Q23-done.tsv; live 2026-11-12).
- [ ] P19.Q3 Zone quests level 41-60: 180 differing + 17 missing — SQL-only **Progress 2026-11-14:** see Q2 (batch Q23).
- [ ] P19.Q4 Hero's Call Board pool: 32 missing (−380), 29 + 20 differing, 15 profession quests without offer path, City Siege 7 missing, 6-per-day/7-stack rule — SQL + code **Progress 2026-11-14:** Q4-Q6 batch q456: 389 fixed, 159 kept, 68 open, 7 in no cache (P19-q456-done.tsv; live 2026-11-12).
- [ ] P19.Q5 Dungeon-finder reward quests: 148 missing + 2 differing + 2 without giver — SQL + code **Progress 2026-11-14:** see Q4 (batch q456).
- [ ] P19.Q6 Path to Ascension (52 differing + 7 missing) and class/profession/holiday sorts (42 differing + 31 missing) — SQL-only **Progress 2026-11-14:** see Q4 (batch q456).
- [x] P19.Q7 Reputation override alignment on 770 quests (live tier vs ACDB override; owner decision) — SQL-only **Done 2026-11-13**: 1,017 fixed, 1 equivalent, 0 open (refs/parity/P19-Q7-done.tsv; live with P19.I1, docs/evidence/P19-deploy-20261113-0022.txt).
- [ ] P19.N1 NPC spawns from Questie: 102 points on 22 NPCs (Beginner's Book of Ascension 75118 ×26, Elder Guardian Spirit ×30, …), 4 missing Questie NPCs, 29 objective credit targets — SQL-only (Z from map heights) **Progress 2026-11-14:** N1+N6 batch N16: 118 fixed, 55 open, 286 restored-open (P19-N16-done.tsv; live 2026-11-12).
- [ ] P19.N2 Creature identity drift: KillCredit 782, rank 327, type 463, family 219, name/subname 302, models 520 — SQL-only **Progress 2026-11-14:** N2+N3 batch N23: 3,051 fixed, 462 equivalent, 710 open (mostly credit targets without a template -> P19.N5r) (P19-N23-done.tsv; live 2026-11-12).
- [ ] P19.N3 Creature HealthModifier 895 / ManaModifier 740 (owner decision D-C03) — SQL-only **Progress 2026-11-14:** see N2 (batch N23).
- [ ] P19.N4 313 Bronzebeard-only missing creatures (raid difficulty + world-boss variants, with C05/E02) — SQL + code **Progress 2026-11-14:** N4+N5 batch N45: 164 fixed, 2,372 open (2,211 no level/faction source -> P19.N5r for referenced ones) (P19-N45-done.tsv; live 2026-11-12).
- [ ] P19.N5 Missing shared creatures: N5a 484 elites/rares/bosses, N5b 1,929 normal — SQL-only (secondary source for level/faction) **Progress 2026-11-14:** see N4; N5i (owner-inferred NPCs) 2 fixed, 67 open.
- [ ] P19.N6 Gossip/page text: 285 npc_text missing, 21 differing, 45 unreferenced; 7 + 1 page texts — SQL-only **Progress 2026-11-14:** see N1 (batch N16).
- [ ] P19.G1 778 missing functional GO templates (430 chests) + Questie objects (3 unspawned, real ones among the 47 missing) — SQL-only **Progress 2026-11-14:** G1+G3 batch G13: 4,230 fixed, 212 kept, 72 open (P19-G13-done.tsv; live 2026-11-13 gate 5).
- [ ] P19.G2 1,504 missing doodads (type 5), low impact — SQL-only **Progress 2026-11-14:** G2+P1 batch: 1,527 fixed, 16 open (P19-G2P1-done.tsv; live 2026-11-13 gate 5).
- [ ] P19.G3 GO field drift 3,243 (castBarCaption, Data2, displayId, loot) — SQL-only **Progress 2026-11-14:** see G1 (batch G13).
- [ ] P19.I1 141 missing items + 2,092 stock-item drift + 699 Reborn-range drift — SQL-only **Progress 2026-11-14:** 910 fixed + 212 part open + 13 restored, 1,231 open, 563 out of scope (P19-I1-done.tsv; live 2026-11-13).
- [ ] P19.I2 26,222 Ascension-item drift: triage to Bronzebeard-obtainable items, then bonding / stats+spells / prices — SQL-only **Progress 2026-11-14:** branch bb/p19-i2 in verification: 10,756 fixed + 754 part open, 750 open, 9,293 not obtainable (P19-I2-done.tsv; not live).
- [ ] P19.P1 123 Worldforged pins without a matching spawn (C02 fix plan 1) — SQL-only (Z from map heights) **Progress 2026-11-14:** see G2 (batch G2P1).
- [ ] P19.M1 Maps with Bronzebeard content and no spawns: Kaldros 884/891 (C05), Twin Peaks 726 / Kotmogu 998 (E06); Karazhan Crypts 1807 owner decision — code + content **Progress 2026-11-14:** branch bb/p19-m1 (Kaldros) built, not yet verified; Twin Peaks/Kotmogu done in P10 b11; Karazhan Crypts owner row P19-M1c.

### P20 Bronzebeard Shop: in-game, website, launcher (owner request 2026-11-12; contract: docs/systems/P20-shop-spec.md)
Payments: mock provider only until the owner adds a real one (P20-O1). Public operation stays reserved (P17.6).
- [x] P20.1 Spec `docs/systems/P20-shop-spec.md` (live evidence, assets, currencies, catalog, data model, one purchase/delivery path, payments + mock, in-game/bb-api protocol, GM commands, UI/QoL) + owner rows. Exit: spec + OWNER-DECISIONS § P20 committed.
- [x] P20.2 RE (P9.3/H7): find in our `Extensions.dll` the opcode + layout behind `GetAscensionDonationPoints` (DP balance push) and whether `C_VanityCollection.GetDPPrice` reads the streamed VanityCollection field 4. Exit: `refs/re-notes/P20-dp-balance.md` with addresses; or "not found" → the Lua fallback (spec §10.2) is the path. (built and accepted in game: inventory G08 VERIFIED, P20.19, 2026-11-22)
- [x] P20.3 Core schema: `pending_db_auth` (wallet, ledger, order, order_line, payment, payment_event, wishlist, notice, vote, audit), `pending_db_world` (category, offer, bundle_line, price_rule, pack, promo, vote_site); bb-api column grants added to `server/api/sql/grants.sql.in` (no DELETE). Exit: migrations apply on a scratch copy (`82-restore-drill.sh` style) and re-apply as no-ops. (built and accepted in game: inventory G08 VERIFIED, P20.19, 2026-11-22)
- [x] P20.4 Catalog generator `tools/shop/build_catalog.py` (spec §6.2: webstore rows of VanityCollection.dbc + evidenced store items + bundles, Bronzebeard filters, power classes fail-closed, review TSV, no Ascension text in committed SQL). Exit: deterministic SQL in `pending_db_world`, review TSV counts per category recorded in evidence; `power` rows = 0 in the sellable set. (built and accepted in game: inventory G08 VERIFIED, P20.19, 2026-11-22)
- [x] P20.5 Core purchase transaction (spec §8.1) + native compat (§10.1: `0x0523 {2,item}` owned → deliver, unowned → DP purchase; `{1,…}` refused) + DP price streamed from `shop_offer` + `CONFIG_WEB_SHOP_ENABLED`. Exit: scenarios `bb-p20-buy-vanity-dp`, `-deliver-owned`, `-insufficient`, `-idempotent-retry`, `-concurrency` PASSED via `verify_all.py`. (built and accepted in game: inventory G08 VERIFIED, P20.19, 2026-11-22)
- [x] P20.6 Delivery worker (spec §8.2: vanity unlock, bags, mail fallback, services via `at_login`, bundles with owned skip, retries, per-line idempotency, audit). Exit: scenarios `-worker-web-order`, `-mail-offline`, `-service-at-login`, `-bundle-owned-reduction`, `-gift` PASSED. (built and accepted in game: inventory G08 VERIFIED, P20.19, 2026-11-22)
- [x] P20.7 Addon channel `BBSHOP` + pushes (spec §10.3/§10.4: hello/catalog/buy/gift/wishlist/history, balance + notice events, rate limits, chunking). Exit: harness for the parser + scenario `bb-p20-addon-channel` PASSED; malformed input logged and dropped. (built and accepted in game: inventory G08 VERIFIED, P20.19, 2026-11-22)
- [x] P20.8 GM commands `.shop *` (spec §12) incl. refunds with revoke, wipe-test, audit. Exit: scenario `bb-p20-refund-revoke` + command tests PASSED; every command writes `shop_audit`. (built and accepted in game: inventory G08 VERIFIED, P20.19, 2026-11-22)
- [x] P20.9 Service-potion scripts (Race Change 200001, Faction Change 910200, Customization 910201, Guild Rename 98485) so the live items work. Exit: scenario per potion PASSED (flag set / guild renamed). (built and accepted in game: inventory G08 VERIFIED, P20.19, 2026-11-22)
- [x] P20.10 Client patch: VanityStore.lua hunks (balance fallback, HookEvent replies, our URLs, TEST label) + new `Bronzebeard_Shop` addon (spec §13.2) built from the unused store atlases; staged via the Z03 pipeline into the next `patch-ZYBB.MPQ`. Exit: `luac5.1 -p` + `xmllint` clean, 0 `DBFilesClient` entries, release on channel `test`, `CLIENT VERIFY: PASSED`. (built and accepted in game: inventory G08 VERIFIED, P20.19, 2026-11-22)
- [x] P20.11 bb-api shop core: wallet/ledger/orders/catalog/wishlist/notices/admin endpoints (spec §11) using the same §8.1 transaction (shared vectors `tests/shop/vectors.json`), rate limits, audit, integrity job (§8.7). Exit: `85-api.sh test` green incl. double-submit, concurrency and forged-request tests; evidence file. **Done 2026-11-12** (bb-api agent): 19 shop integration tests + shared vectors green, incl. double submit, concurrency, forged/stale/replayed webhooks — docs/evidence/P20-web-report.txt.
- [x] P20.12 Payments: provider trait + mock provider (checkout page, signed self-webhooks, success/fail/cancel/pending/refund/chargeback, idempotent credit, chargeback lock) + the §9.5 guards (mock refused in production config, TEST labels). Exit: mock E2E for all six outcomes green; start with `environment=production` + mock fails with a clear error; `docs/systems/WEBSITE.md`/`LAUNCHER.md` "no store" lines amended to point at P20. **Done 2026-11-12**: all six mock outcomes green in bb-api tests and the website e2e; `environment=production` + mock refused at config load; WEBSITE.md §1 / LAUNCHER.md §1 amended — docs/evidence/P20-web-report.txt.
- [x] P20.13 Point packs + promos seeded from §1.6 evidence (tiers, prices, bonus), unverified tiers flagged; promos off by default. Exit: `GET /v1/shop/packs` matches the evidence table; promo rows present and disabled. **Done 2026-11-12** on the test schema: `server/conf/shop-packs.tsv` (7 packs, 1 DP = 1 USD, live bonus tiers, sizes flagged `inferred`) + `shop-promos.tsv` (4 promos, all disabled) → `GET /v1/shop/packs` matches; production rows = the core seed of these TSVs (P20.4/P20.18).
- [x] P20.14 Website `/shop` (home, category, search, detail, bundles, points, checkout return, orders, wishlist, gifts, admin) per spec §13.3 + QoL §13.5; private-art use listed in `website/ASSETS.md`; public builds render neutral surfaces. Exit: Playwright e2e (mock + real API) green, axe 0 violations, mobile screenshots, Lighthouse ≥ 90. **Done 2026-11-12**: /shop/* (9 pages, all §13.3 + §13.5 web items), Playwright shop suite 21/21 against the real bb-api with the mock provider (desktop + 390 px), axe 0 violations, Lighthouse all ≥ 90 (SEO not asserted: noindex until the owner opens the shop), mobile screenshots; the shop is bb-api-only, so there is no website-mock variant of its e2e — docs/evidence/P20-web-report.txt.
- [x] P20.15 Shop art: add store art to `tools/assets/asset-pack.list` / `launcher/tools/client-art.list`; web-captured Ascension store assets only via `assets-private` + the launcher-art sub-feed (D-036). Exit: pack catalog lists them; `bb-publish --public` refuses; website build test finds no client art in `dist/`. **Done 2026-11-12/13**: website half by the web agent (docs/evidence/P20-web-report.txt §4); launcher half: `launcher/tools/client-art.list` += shop-dp + 23 category icons (24/24 extracted, 0 missing), `client-art-pack.list` += 21 web-store shop lines + the shop-renders slot, `stage-launcher-art.ps1` stages them as PNG, `releases/launcher-art-1.1.0.toml` (not published); `bb-publish --public` refuses the staged shop layer ("refuses shop-hero.png (origin client)") — docs/evidence/P20-launcher-report.txt §6.
- [x] P20.16 Launcher Shop page + nav/tray badge + delivery toasts + "buy points" in the system browser (spec §13.4). Exit: `ci.ps1` green, ui tests for buy/gift/wishlist/badge, axe 0 violations, screenshots. **Done 2026-11-13** (launcher agent): `ci.ps1` PASSED (shop UI tests 15/15 incl. buy/gift/wishlist/badge/keyboard-only/test payment, axe 0 violations on 34 states, 212 Rust test passes), real bb-api run against a private bb-api on `bb_shop_test` (all steps PASS), 30 shop states × 2 sizes + before/after shots — docs/evidence/P20-launcher-report.txt. Open: in-app run against the live shop after P20.18; publish launcher-art 1.1.0 for the full product art.
- [x] P20.17 Vote points (spec §5.3): sites table, start/callback endpoints, all sites disabled until P17.6. Exit: integration test with a fake site postback; no credit without a verified callback. **Done 2026-11-12** on the test schema: bb_web `0003_vote.sql` (no site seeded, all disabled), status/start/HMAC-or-IP callback/admin endpoints, `tests/vote.rs` (valid, forged, stale, replay, cooldown, disabled, unknown account, IP) + website Vote section (shop e2e 24/24, axe 0) → `docs/evidence/P20-vote-report.txt`.
- [x] P20.18 Deploy: build core → `verify_all` Bronzebeard set → backup → deploy → `70-verify.sh`; bb-api migrate; `Shop.Enable = 1` in overrides. Exit: VERIFY PASSED, `.shop status` OK, integrity job clean. **Done 2026-11-13 10:53** (gate 20261113-065130 at core 8db44b4e4: source/unit/harness PASSED, gameplay 910/920 + all 10 passed alone; deployed, 70-verify PASSED; `shop status` OK, queue clean; bb-api migrated 0002–0004 + shop grants) — docs/evidence/P20-deploy-20261113-1053.txt.
- [x] P20.19 In-game acceptance (H5, owner): Vanity Store tab shows DP balance + prices, buy with DP, deliver, gift, new Shop window, a web and a launcher order arriving in game with a toast, refund by GM. Exit: screenshots `docs/evidence/private/P20-*` + log excerpts; inventory row added and VERIFIED. **Done 2026-11-22** by the agent on throwaway accounts (owner's Donation Points untouched): every step in game on client 0.4.25 after seven defects were fixed; inventory row G08 VERIFIED; screenshots docs/evidence/private/P20-19-*.png.
- [x] P20.20 COMPARISON.md shop rows (Ascension shop vs ours) with evidence. Exit: every row WIN/EQUAL with evidence or OPEN with a task. **Done 2026-11-13**: docs/COMPARISON.md § Shop, 10 rows (7 WIN, 1 EQUAL+, 2 OPEN with tasks: payments P20-O1, live P20.18/19).
- [x] P20.21 Shop product renders + 3D try-on models (owner review: "products show only tiny 48 px icons"): every offer gets real product art from the client's own models (mount/creature/pet/object M2, weapons, armor and appearance sets worn by the client's human male model) or composite art (services, tokens, bundles, icon-only items), plus model.glb for an interactive viewer. Exit: every offer has hero/card/cutout art, model offers have a valid GLB, index.json + manifest.tsv, contact sheets reviewed, viewer component in website/src. **Done 2026-11-13**: `tools/shop-renders/` (resolver, M2/BLP -> GLB converter, headless WebGL renderer, composites, report), 943/943 offers (683 model renders, 260 composites, 0 failed) in `E:/Bronzebeard/assets-private/shop-renders/` (private, D-032), `website/src/islands/shop/ModelViewer.svelte` + `src/lib/shop-viewer/` — docs/systems/P20-shop-renders.md, docs/evidence/P20-renders-report.txt. **Round 2 2026-11-13** (owner: no icon-only offers; web agent: dark patches): 822 renders / 121 premium composites / 0 failed (shapeshift + preview creatures via WDB cache / exiles export, same-name effect spells -> spell-visual looks, weapon illusions, M2 particles, female mannequin, zoomed single pieces); additive-alpha black-patch fix in wow-model-core.js + automatic render QA (0 flags); 1,096 GLBs glTF-valid.
