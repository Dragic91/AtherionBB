# BRONZEBEARD — Warcraft Reborn · Full Restoration · MASTER PROMPT

> **For Claude Code.** Open an **empty folder** (inside WSL2 Ubuntu, e.g. `~/bronzebeard`), put this file in it, and say:
> **"Read BRONZEBEARD_MASTER_PROMPT.md completely and execute it."**
> This one file holds everything: the mission, the facts, the rules, the folder layout, the ticked plan, and (Appendix A)
> every file of the starter repository, verbatim. You work autonomously until the definition of done in §10 is met.

---

## 0. Your role and operating mode

You are the lead engineer of a **preservation project**: restoring Project Ascension's **Bronzebeard — Warcraft Reborn**
realm, every system, every map and the client UI behaviour, as a local, self-hosted server for the Ascension 3.3.5a client
(build 12340). It is built on the Conquest-of-AzerothCore server, with an optional Ultra-HD client profile.

**Autonomy protocol (no human in the loop):**
1. **Never stop to ask** about something you can find out: read the code, run a check, search the web, query the DB,
   or inspect the client with tools. Decide, record the decision in `docs/DECISIONS.md`, and continue.
2. **Only four things need a human**, and you batch them in `docs/HUMAN_GATES.md` instead of waiting: a client copy that
   you cannot find on disk, logins/licences (Nexus Mods, IDA Pro), real passwords, and on-screen acceptance that no
   harness can prove. While a gate is open, keep working on every step that doesn't depend on it.
3. **Blocked? Don't halt.** Write a `B-NNN` entry in `docs/BLOCKERS.md`, mark the step `[!]` in `docs/PLAN.md`, and move
   on to the next independent step. Come back to blockers at the start of each session.
4. **Irreversible and ambiguous** (dropping a DB with characters, deleting client files, force-pushing, overwriting the
   pin) → prepare everything, write the exact command under H6 in `docs/HUMAN_GATES.md`, and skip it.
5. **Session start, every time:** read `CLAUDE.md`, `docs/PLAN.md`, the last 30 lines of `docs/PROGRESS.md`,
   `docs/BLOCKERS.md` and `docs/HUMAN_GATES.md` (answers may have arrived). Then take the first unticked box.
6. **Tick discipline:** a box becomes `[x]` only when its **Exit** condition is proven. Put the evidence path on the same
   line (e.g. `→ docs/evidence/P7-verify-2026-11-12.txt`). Allowed marks: `[ ]` todo, `[~]` in progress, `[x]` done,
   `[!]` blocked (with B-NNN), `[-]` not applicable (with D-NNN).
7. **Commit early and often** in this repo (`docs:`, `server:`, `client:`, `refs:` prefixes) and on `bb/<feature>` branches
   in `core/azerothcore-wotlk-coa`. Never commit anything that `.gitignore` excludes; run `git status` before each commit.
8. **"Perfection" here means verified parity with live Bronzebeard**, not rewriting for its own sake. Every existing system
   is **audited against its documented live behaviour**, then fixed, completed or rewritten where it falls short, with a
   test proving the result. Rewrite a system only when the audit shows the existing one can't reach parity; record why in DECISIONS.
9. **Honesty over optimism:** "loads" ≠ "works". Report exactly what was proven and how.

## 1. Mission and non-negotiable context

- **Goal:** a local realm that is indistinguishable from live Bronzebeard for a player: realm card, the 9 classes with Warcraft
  Reborn spells/talents/trainers, Mystic Enchantments (incl. Bronzebeard-exclusive Artifact enchants), Worldforged items,
  the creature RPG overhaul, the expanded open world, Hardcore Trials/Hardcore Mode/Adventure Mode, Prestige, Hybrid/High-Risk
  PvP, cross-faction play, Mythic+, raids, professions (Woodcutting/Woodworking, upgrade kits, affixes), collections/transmog,
  every map and dungeon, and the client UI for all of it (§4.4). The full checklist is `docs/feature-inventory.md`.
- **Ascension is gone.** All Ascension WoW realms (Bronzebeard included) shut down on **2026-09-04 19:00 PT / 2026-09-05 04:00 CEST**
  after a settlement with Blizzard. Site, socials and launcher were stripped of WoW content and repurposed. **Ascension's own
  client download is gone.** Everything else is downloaded fresh (core source + world package from GitHub, toolchain, MySQL,
  mpqcli, MCP servers, the Ultra-HD pack from Nexus). The client is the single external input (§6 P2, gate H1), installed by the user through the Conquest of AzerothCore launcher (https://coa-development.org/). The server can't boot
  without the client's DBCs, so P5–P8 wait on H1. Everything else proceeds.
- **Legal/ethical boundaries (hard):** development is local; operating publicly is the owner's recorded decision (P17.6). Never commit, upload or redistribute the client,
  its DBCs/MPQs/art, extracted maps or the HD pack. Never search for, download from, or suggest third-party mirrors of the client.
  Reverse engineering (§4.5): we analyse **and modify** client binaries (D-012). Patched files ship only through our private feed, never through git.
- **Core:** `https://github.com/Conquest-of-AzerothCore/azerothcore-wotlk-coa` (GPL-2.0, AzerothCore fork, actively developed).
  It already contains Warcraft Reborn (`CoA.ClassModel = "wcr"`) and modules for most Bronzebeard systems. Pin it, build it,
  configure it as Bronzebeard, and fix it on `bb/*` branches following its own `AGENTS.md`.
- **Reference rig:** the user's 4-realm rig guide (`refs/REALM_SETUP_GUIDE.txt`, Appendix A) ran Bronzebeard as realm 3 with
  `CoA.ClassModel = wcr`. Its known errors are in `refs/rig-guide-errata.md`.

## 2. Target organisation (create exactly this; Appendix A has every file)

```
bronzebeard/
├── BRONZEBEARD_MASTER_PROMPT.md   this file (also copied to docs/MASTER_PROMPT.md)
├── CLAUDE.md                      always-loaded operating rules (Appendix A)
├── README.md  ·  .gitignore
├── core/          SOURCE_PIN · README.md · azerothcore-wotlk-coa/ (git clone, gitignored)
├── server/        bronzebeard.env.example · README.md
│   ├── conf/      realm.conf · worldserver/authserver/coa .overrides.conf · modules/ · verify-all.json.template
│   ├── sql/       realmlist.sql.template
│   ├── scripts/   common.sh 00 10 20 30 40 50 55 60 61 65 70 80 (+ new ones you add, same style)
│   ├── windows/   start/stop/verify/backup-bronzebeard.bat
│   └── build/ install/ run/      (gitignored)
├── client/        README.md · config/ · manifests/ · scripts/01–05 (PowerShell) · addons/ (our own addons, if any)
├── launcher/      our own Bronzebeard launcher (P16; created then, Tauri 2 by default)
├── docs/          MASTER_PROMPT.md · PLAN.md · feature-inventory.md · PROGRESS.md · DECISIONS.md · BLOCKERS.md
│                  HUMAN_GATES.md · RUNBOOK.md (you write it in P14) · evidence/ · systems/<ID>.md (one per audited system)
└── refs/          REALM_SETUP_GUIDE.txt · rig-guide-errata.md · coa-repo-facts.md · client-facts.md · sources.md
                   bronzebeard-live/ (research notes per system, P9) · re-notes/ (reverse-engineering notes, P9b)
```
Principle: **refs/ explains · docs/ tracks · server/ + client/ do · core/ is the code.** One value lives in exactly one config file.

## 3. Environment

- **Host:** Windows 10/11 + **WSL2 Ubuntu 24.04**. Run Claude Code **inside WSL** in `~/bronzebeard` (Linux filesystem: builds
  on `/mnt/c` are slow and break permissions). Server, MySQL 8 and builds run in WSL. The client runs on Windows.
- **Windows from WSL:** you can run the client scripts yourself through interop:
  `powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(wslpath -w ~/bronzebeard/client/scripts/03-verify-client.ps1)" -ClientDir 'D:\Bronzebeard\client'`.
  Windows drives are at `/mnt/c`, `/mnt/d`, ….
- **Resources:** about 16 GB RAM (more for the CoA gameplay harness: up to ~5 GB per simulated server), 150 GB free disk (client
  ~37 GB, pristine plus HD copies, build, data, DBs). An mmaps generation can take hours, so run it in the background and keep working.
- **Tools to have:** git, cmake, clang, ninja, MySQL 8, Python 3.11+, tmux, ripgrep, `mpqcli` (build from
  https://github.com/TheGrayDot/mpqcli; also a Windows build for the client checks), `uv` (for MCP servers).

## 4. Ground truth (verified 2026-11-11; re-verify after every pin bump)

### 4.1 Realm identity and standalone layout
| Item | Value |
|---|---|
| Realm name | `Bronzebeard - Warcraft Reborn` (the card row must match it exactly) |
| Realm type | `CoA.ClassModel = wcr` (**wcr = Warcraft Reborn, NOT Wildcard**); everything else in coa.conf at defaults |
| Card | id 100, `Bronzebeard - Warcraft Reborn!0!12!Bronzebeard!1!1!1!<desc spell>`, flag 2, timezone 2, port 1 (game mode 12 = WCR) |
| gamebuild | 12340 (wrong → black screen at realm select) |
| RealmID / ports | 1 · authserver 3724 · worldserver 8085 · SOAP off (graceful stop via tmux console) |
| DBs | `bb_auth`, `bb_world`, `bb_characters`, user `bb`; `Updates.EnableDatabases = 7` (sole realm) |
| Live XP | ×1.5 vanilla (alpha); an ×1 option existed |
| Conflict | Don't run alongside the old 4-realm rig (both bind 3724) |

### 4.2 CoA server facts (details with file:line in `refs/coa-repo-facts.md`)
- `CoA.ClassModel` is read in `src/server/coa/AscensionFreepick.cpp`; `"wcr"` → Warcraft Reborn.
- Reborn spells load from **client DBCs**. Failure logs `Warcraft Reborn class spells are unavailable: their client DBCs did not load`
  and Reborn silently turns off. **That line = FAIL.**
- Reborn spell ID = stock + 1,100,000; crossover Mystic Enchant = stock + 1,300,000; always use the spell-twin helpers
  (`.agents/docs/systems/warcraft-reborn-spell-twins.md`).
- `IsRebornPlayer` = Reborn realm and class IDs 1–11 except 10. That includes Death Knight (6), which Bronzebeard doesn't offer (inventory A08).
- **Module configs are read only from `<install>/etc/modules/`.** CoA keys in worldserver.conf, or a coa.conf elsewhere, are silently ignored.
- **Env vars override every config file.** Name = `AC_` + `IniKeyToEnvVarKey(key)` (`.`/`-`/space → `_`; `_` at lower→Upper and
  letter↔digit boundaries; uppercase): `CoA.ClassModel` → `AC_CO_A_CLASS_MODEL`. The log confirms each one:
  `> Config: Found config value '<key>' from environment variable '<VAR>'.` (`common.sh: key_to_env` is byte-identical to the
  compiled AzerothCore function; this was tested.)
- `Logger.coa=4,Console Server` is required in worldserver.conf, or CoA logs only errors.
- An empty world DB is filled from the **CoA world package** `data/coa-world/*.zip` (needs `SourceDirectory`; 5+ min). A failed import
  leaves a partial schema: drop it and recreate it.
- `DataDir/dbc` must be the **original Ascension DBC set** (`apps/coa-dbc/client_dbc.py extract --original`). Client patches must never
  replace DBC archives, and `*_dbc` world tables must not override client rows.
- `map_extractor` loads base → locale → `patch[-N]` → lettered `patch-X.MPQ` (last wins), so **server data comes only from the
  pristine client**, never from the HD profile.
- Build: out-of-source, C++20, `-DSCRIPTS=static -DMODULES=static -DAPPS_BUILD=all -DTOOLS_BUILD=all` (tools default `none`;
  dbimport and the extractors need it). A new module .cpp needs a reconfigure.
- Verification inside the core: **only** `python -B tools/verify_all.py` (stages: source, build, unit, harness, gameplay). Only
  `VERIFY ALL: PASSED` counts, and only for the stages that ran. The **gameplay stage runs scenario tests in a real worldserver on a simulated
  clock** (`apps/coa-gameplay-test/`, `catalog.py --spell ID|--query TEXT`): this is your main autonomous in-game proof.
- SQL: new files only in `data/sql/updates/pending_db_{auth,characters,world}/`; applied SQL is immutable.
- `CoA.PlaintextWorldHeaders` (in the rig guide) **no longer exists**. Don't add it.
- The core calls itself an "independent reconstruction": source presence ≠ parity.

### 4.3 Client facts (details in `refs/client-facts.md`)
- Run `Ascension.exe` (not Wow.exe). `Extensions.dll` is the client's **own** DLL (it holds the extension opcode table the server
  talks to) and must sit beside it. `Data\<locale>\realmlist.wtf` = `set realmlist <addr>` (ASCII, no BOM).
- Two profiles: **pristine** `D:\Bronzebeard\client` (extraction, baselines) and **ultra-HD** `D:\Bronzebeard\client-hd`.
  Never point the old launcher at either.
- **Ultra-HD pack** = "Ascension 3.3.5a – Bronzebeard Ultra-HD Mod Pack" v2.0 (Nexus Mods, WoW mod 886): Patch-ZZ10 shaders,
  ZZ11 blood, ZZ12 music rescore, ZZ20 texture upscales, ZZ21 HD models, HD icons, DXVK + dxvk.conf, optional ReShade 6.6.1.
  v2.0 expects Ascension's `Patch-6.MPQ` present. **Any added MPQ containing `DBFilesClient\` entries is refused.**

### 4.4 UI parity: what "all UI matching Ascension" means here
The Ascension client already contains Ascension's UI (GlueXML/FrameXML/custom APIs such as `C_Challenge`, `DB_MapPOI`,
Character Advancement, Mystic Enchanting, Collections). **The server makes that UI work by speaking the protocol the client expects.**
So UI parity = every client panel is fed correct data by the server:
realm select card · character create (9 classes, race/class combos, level-scaling choice) · talents/Character Advancement
(WCR, current not Season 9 UI) · trainers/spellbook · Mystic Enchanting (altar, reforge, extract, collection, Artifact tab) ·
Collections/Vanity/Transmog · Challenges/Trials journal · Prestige · LFG/Mythic+ · High-Risk toggle · Path to Ascension book ·
Recovery service · map POIs. Rules: prefer server-side fixes. Then server-sent Lua (`docs/coa/client-hot-patch.md`). Then our own
addon under `client/addons/` (like the CoA repo's `client/AncientEnchantingAltars`). **Never** modify the client's DBC archives or
original MPQs, and never clear caches to paper over a server bug.

### 4.5 Reverse engineering and client binary patching (IDA/Ghidra MCP)
- Server: **ida-pro-mcp** (mrexodia). Needs IDA Pro 8.3+ (9 recommended) with idalib, and uv. IDA Free is not supported, so the licence is human gate H7.
  Claude Code install: `claude plugin marketplace add mrexodia/claude-marketplace` then `claude plugin install ida-pro-mcp@mrexodia`;
  headless: `uv run idalib-mcp --host 127.0.0.1 --port 8745 <binary>`. Free fallback: Ghidra with a Ghidra MCP bridge (record the choice in DECISIONS).
- Targets (copies only, from the pristine snapshot, analysed outside the client folder): `Extensions.dll`, `Ascension.exe`.
- Allowed goals: opcode/handler maps, packet layouts, client-side config names (`CONFIG_*`), UI Lua API signatures, realm-card
  parsing. Write findings to `refs/re-notes/<topic>.md` with addresses + confidence. The CoA source already documents a lot
  (grep `Extensions.dll` in the core), so read that first. Also read https://github.com/hertigservices/Ascension_preservation (protocol notes; reference only).
- Patching: allowed and expected (D-012). Start from the pristine originals, make every patch a scripted, repeatable step with the original hash recorded, test it, and ship it as a versioned release on the private feed.

## 5. Hard rules (also in CLAUDE.md)
1. Facts come from code, logs, queries or cited sources. Unknown → write `UNVERIFIED:` and create a task to verify it.
2. Never edit `*.conf.dist`. Configs are generated by `server/scripts/40-configure.sh` from .dist + overrides + env.
3. Per-realm CoA keys only in `server/conf/realm.conf` (exported as AC_* at start); `70-verify.sh` must show each one applied.
4. Never commit game files, secrets, dumps or logs. Never touch the pristine snapshot except through `01-snapshot-client.ps1`.
5. Core changes only on `bb/<feature>` branches, following the core's `AGENTS.md` (pending SQL, verify_all, licence notices).
6. Graceful shutdown only (`61-stop.sh`). Run `80-backup.sh` before migrations, pin bumps and drops.
7. Every system change gets a test: a gameplay scenario (preferred), a harness/unit test, or a scripted SQL/log check, plus inventory evidence.
8. Research findings get a source URL in `refs/sources.md` and a dated note in `refs/bronzebeard-live/`. Follow the copyright rule:
   paraphrase, short quotes only.

## 6. THE PLAN — copy this section verbatim to `docs/PLAN.md` in P0, then tick it there

### P0 Bootstrap the repository
- [ ] P0.1 Create every file of **Appendix A** at its path, byte-exact (scripts `chmod +x`). Copy this file to `docs/MASTER_PROMPT.md`. Exit: `find . -type f | sort` matches the Appendix A index.
- [ ] P0.2 `git init`, set the default branch `main`, first commit `bootstrap: repository skeleton from master prompt`. Exit: clean `git status`.
- [ ] P0.3 Create `docs/PLAN.md` from §6 and add the first `docs/PROGRESS.md` line. Exit: committed.
- [ ] P0.4 Post gate H1 (client source) in `docs/HUMAN_GATES.md` and tell the user in chat in one line; then continue with P1. Exit: H1 posted.

### P1 Environment
- [ ] P1.1 Confirm WSL2 + Ubuntu 24.04 + free disk ≥150 GB + RAM. Record versions in `docs/evidence/P1-env.txt`. Exit: file exists.
- [ ] P1.2 `server/scripts/00-install-deps.sh`. Exit: cmake, clang++, mysql, python3 ≥3.11 and tmux all print versions; MySQL running.
- [ ] P1.3 Build `mpqcli` (Linux) and set `MPQCLI` in `server/bronzebeard.env`. Get a Windows `mpqcli.exe` for the client checks. Exit: `mpqcli --help` works.
- [ ] P1.4 `cp server/bronzebeard.env.example server/bronzebeard.env`. Generate a strong `DB_PASS` (letters+digits only) and save it in the env file (gitignored). Exit: common.sh loads with no warnings.

### P2 Client (source: the Conquest of AzerothCore launcher at https://coa-development.org/)
The machine is fresh, and everything is downloaded. The client comes from the **Conquest of AzerothCore public bug-test launcher**
(coa-development.org → "Download launcher"). Its registration is behind Cloudflare Turnstile and tied to the user's own account, so
installing it and letting it download the client is gate **H1**: one human sitting. Fallback: a client folder or archive from the group's old test rig.
- [ ] P2.1 Open gate **H1** in P0. Until it's answered, keep doing P1, P3, P4, P9.1 and the P16/P17 design work. When H1 is answered,
      locate the launcher's client folder (search `find /mnt/[c-z] -maxdepth 7 -iname Ascension.exe 2>/dev/null`; the launcher install
      path is recorded in H1). Read the launcher's own files for its update manifest/endpoint format and its client layout, and note them in
      `refs/client-facts.md` § "CoA launcher" (needed for P16 behaviour parity). P2.2 copies that folder; all our work happens on the copy.
      Exit: client path + launcher facts recorded.
- [ ] P2.2 Run `01-snapshot-client.ps1 -Source <path>` via interop → `D:\Bronzebeard\client` (or the largest free drive; record it) + `client/manifests/pristine-manifest.csv`. Check it is a real Ascension client: `Ascension.exe` + `Extensions.dll` + `Data\` with custom patch archives. A stock 3.3.5a client is **not** sufficient (no Ascension DBCs → Reborn is off, no realm card or custom UI). Exit: manifest committed.
- [ ] P2.3 `02-configure-client.ps1 -RealmAddress 127.0.0.1`. Exit: realmlist.wtf correct for every locale.
- [ ] P2.4 Inventory the client: Ascension.exe version, the list of `Data\*.MPQ` with sizes, the locale, whether `*.ORIGINAL` copies exist. Write it to `refs/client-facts.md` § "This install". Exit: committed.

### P3 Core
- [ ] P3.1 `server/scripts/10-fetch-source.sh` (pin `core/SOURCE_PIN`). Then decide: stay on the pin, or move to the current `main` tip (`--update`) if it's newer. Record it in DECISIONS. Exit: the checkout's HEAD matches the pin.
- [ ] P3.2 Read the core's `AGENTS.md`, `.agents/docs/*`, `docs/coa/README.md`, `docs/coa/verification.md`, `apps/coa-world/README.md`, `apps/coa-dbc/README.md`, `apps/coa-gameplay-test/README.md`, and every `modules/*/README.md` that mentions Bronzebeard/Reborn/wcr. Exit: `refs/coa-repo-facts.md` re-verified line by line (fix anything that changed).
- [ ] P3.3 Map Warcraft Reborn: list every file and function that branches on `WarcraftReborn`/`IsRebornCharacter`/`ClassModel`, plus every SQL file that mentions Bronzebeard. Write `docs/systems/A00-wcr-map.md`. Exit: committed.

### P4 Build
- [ ] P4.1 `server/scripts/20-build.sh`. Exit: all 7 binaries + `etc/modules/coa.conf.dist` present; log in `docs/evidence/P4-build.txt`.
- [ ] P4.2 Install `server/conf/verify-all.json.template` (40-configure does this). Then `python -B tools/verify_all.py --plan`, and run the `source` stage. Exit: `VERIFY ALL: PASSED` for the stages run.

### P5 Server data (all maps)
- [ ] P5.1 (needs H1) Look for an old rig's DataDir (`find / -path '*/dbc/Spell.dbc' 2>/dev/null`, WSL distro `AscAuth`, `~/coa`). If found and complete → set `RIG_DATADIR`. Exit: decision recorded.
- [ ] P5.2 `server/scripts/30-extract-data.sh` (rig copy, or extraction from the pristine snapshot; run mmaps in the background). Exit: dbc/maps/vmaps/mmaps populated; `client_dbc.py check` clean; counts in `docs/evidence/P5-data.txt`.
- [ ] P5.3 Map coverage: list every map ID in Map.dbc (`coa-dbc-viewer search --data run/data/dbc --table Map`), and mark which have maps/vmaps/mmaps. Flag Ascension-only maps (not in stock 3.3.5a). Exit: `docs/systems/M00-map-coverage.md`, no terrain map missing.

### P6 Configure + databases
- [ ] P6.1 `40-configure.sh`. Exit: generated confs; `AC_CO_A_CLASS_MODEL=wcr` listed.
- [ ] P6.2 `50-databases.sh` (user, schemas, dbimport with the CoA world package, realmlist + card). Exit: world >100 tables; `world_data.py audit` report in evidence.
- [ ] P6.3 Card description spell: check that `CARD_DESC_SPELL` exists in Spell.dbc and has description text (`coa-dbc-viewer record --id <id>`). If not, find the right Bronzebeard card text spell (search Spell.dbc around 13977xxx for "Bronzebeard"/"Warcraft Reborn") and fix the env value (errata E1). Exit: decision + evidence.

### P7 First boot
- [ ] P7.1 `60-start.sh` (first start can take 30 min). Exit: `World Initialized`.
- [ ] P7.2 `70-verify.sh`. Exit: `VERIFY: PASSED`; output saved to `docs/evidence/P7-verify-<date>.txt`.
- [ ] P7.3 Triage every ERROR line of the first boot into: known upstream (link), Bronzebeard-relevant (create an inventory task), harmless (explain). Exit: `docs/systems/P7-boot-errors.md`.
- [ ] P7.4 `65-account.sh` → a GM test account `BBADMIN` and a player account `BBPLAYER` (passwords in the env file only). Exit: accounts exist.
- [ ] P7.5 Run `verify_all.py` `build`, `unit` and `gameplay` stages, focused on Reborn scenarios (`catalog.py --query reborn`). Exit: PASSED or failures filed as inventory tasks.

### P8 Client connection
- [ ] P8.1 `03-verify-client.ps1 -Mpqcli <mpqcli.exe>` via interop. Exit: `CLIENT VERIFY: PASSED`.
- [ ] P8.2 Smoke test: launch `Ascension.exe` from the pristine snapshot via interop, and check the authserver log for the connection. Seeing realm select, creating a character and entering the world needs eyes → gate H5 (exact steps + expected results). If a client-lab/probe harness can be set up (`docs/coa/client-lab-*.md`), do that instead and drop the gate. Exit: auth log shows the login, or H5 queued.

### P9 Research: what live Bronzebeard actually did
- [ ] P9.1 For every inventory row, research the live behaviour: ascension.gg news via search snippets and translate.goog mirrors, features.ascension.gg, the Project Ascension fandom wiki, gamer-guides, mmoprovider, YouTube descriptions, Reddit/Discord summaries quoted in articles, the archive of the Ultra-HD post. Write `refs/bronzebeard-live/<ID>.md`: expected behaviour, numbers, sources (URL + date), confidence. Exit: every row has a note or "no source found".
- [ ] P9.2 Use the shipped client as evidence: DBC rows (spells, talents, Mystic Enchants, items, maps), GlueXML/FrameXML Lua that names Bronzebeard/Reborn features, `C_*` API usage. Write the findings into the same notes. Exit: notes updated.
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
- [ ] P11.1 Scripted GM teleport tour (console `.tele`/`.go xyz` for a test character, via gameplay harness or console) to every zone, dungeon and raid entrance; log errors per map. Exit: `docs/evidence/P11-maps.txt`, zero map-load errors.
- [ ] P11.2 Pathing: creatures in 10 sample zones path correctly (mmaps loaded: `.mmap loadedtiles`). Exit: evidence.
- [ ] P11.3 Ascension-only maps from P5.3: enter each one and check its spawns. Exit: rows M05 verified.

### P12 UI parity sweep (§4.4)
- [ ] P12.1 For each panel in §4.4, list the opcodes/configs/data it needs (from core code + re-notes), and check that the server sends them (packet logs with `CoA.LogConsumedPackets`). Exit: `docs/systems/UI-parity.md` table, every panel ✓ or a task.
- [ ] P12.2 Fix the gaps through P10's loop. Exit: all panels ✓ (server-side), plus visual confirmation queued in H5.

### P13 Ultra-HD client profile
- [ ] P13.1 `robocopy` pristine → `D:\Bronzebeard\client-hd /MIR`. Exit: copy exists.
- [ ] P13.2 Pack download (H4). Then `04-install-ultra-hd.ps1 -ClientDir …client-hd -PackDir … -Mpqcli …` (must refuse DBC overrides). Exit: installed; install.json in evidence.
- [ ] P13.3 `05-apply-ultra-cvars.ps1`; DXVK from the pack; ReShade optional (document the steps; it needs the GUI → H5). Exit: `03-verify-client.ps1 -ClientDir …client-hd -Mpqcli …` PASSED.
- [ ] P13.4 If the pack is gone from Nexus: B-entry, `[-]` this phase, and document how to build a similar profile from the published components (Reznik shaders, Appletrey HD models) without redistributing them.

### P14 Hardening and operations
- [ ] P14.1 Daily `80-backup.sh` via cron in WSL (+ weekly `all`); test a restore into a scratch schema. Exit: restore proven.
- [ ] P14.2 Remote play (optional): `CoA.AllowRemoteClients = 1`, LAN REALM_ADDRESS, `netsh interface portproxy` for 3724/8085, firewall rules → document in RUNBOOK (DECISIONS records whether it's enabled).
- [ ] P14.3 `docs/RUNBOOK.md`: start/stop, accounts, backup/restore, pin update, adding a fix, troubleshooting (CLAUDE.md §7 expanded). Exit: committed.
- [ ] P14.4 Re-run everything from scratch in a throwaway clone (`BB_ENV_FILE` with other DB names/ports) to prove the repo reproduces the server. Exit: VERIFY PASSED on the fresh run.

### P15 Final acceptance
- [ ] P15.1 Inventory: every row `AUTO-VERIFIED`/`VERIFIED`, or `N/A-BB` with a D-entry, or `BLOCKED` with a B-entry that names exactly what's missing.
- [ ] P15.2 Final `70-verify.sh`, `verify_all.py` full run, `03-verify-client.ps1` for both profiles → evidence.
- [ ] P15.3 `docs/FINAL_REPORT.md`: what's restored, how it was proven, what's left (with blockers/gates), the exact commit hashes of both repos.

### P16 Bronzebeard launcher (own code, same behaviour as the Ascension/CoA launcher)
Boundary (hard): our launcher **never hosts, ships or redistributes the client or Ascension/Blizzard archives**. It works on a client the
player installed through the CoA launcher (or already had), and distributes **only our own files** (addons, configs, server-sent patch
data we authored, launcher updates).
- [ ] P16.1 Spec `docs/systems/LAUNCHER.md`: the behaviour to match (from P2.1 launcher facts + refs/client-facts.md): login, realm/news panel,
      client detection, verify/repair, update, profile switch (pristine/HD), realmlist write, launch Ascension.exe, settings, self-update. Exit: spec committed.
- [ ] P16.2 Stack decision (D-entry). Default: **Tauri 2 (Rust core + web UI)** for a small signed Windows binary. Code lives in `launcher/` at the repo root (add it to §2 layout and the README).
- [ ] P16.3 Update feed: a signed JSON manifest (ed25519) listing our files with SHA-256 + size + URL; a server-side generator script in `server/scripts/`; delta by hash; resume on failure. Exit: unit tests for verify/repair/update pass.
- [ ] P16.4 Client detection + verification: find Ascension.exe/Extensions.dll, compare against the player's own first-run baseline (like `client/manifests`), repair only our files, report foreign archives that override DBCs (the same rule as 03-verify-client.ps1).
- [ ] P16.5 Accounts: login against our auth DB via a small HTTPS API (P17.2), never storing plaintext passwords; realm status from realmlist.
- [ ] P16.6 Build, sign and test: CI builds the installer; an end-to-end test on a fresh Windows VM/user profile with the CoA-launcher client installed. Exit: install → login → update → launch works; evidence.

### P17 Production readiness
- [ ] P17.1 Hosting plan (D-entry): a Linux VPS/dedicated server (Ubuntu 24.04), not WSL; the same scripts with `BB_ENV_FILE` per environment (dev/staging/prod); systemd units instead of tmux (keep the tmux path for dev).
- [ ] P17.2 Web + API: account registration (email verify, captcha), password reset, realm status, news, launcher feed hosting; TLS (Let's Encrypt), rate limiting; SRP6 account creation done by the server, never by hand-made hashes.
- [ ] P17.3 Security: firewall (only 3724, 8085, 443 public), MySQL bound to localhost, `CoA.AllowRemoteClients = 1` only on prod, fail2ban for auth abuse, secrets outside git, least-privilege DB users.
- [ ] P17.4 Ops: automated backups (off-site, restore drill), monitoring (process, ports, `World Initialized`, player count, crash restarts via AzerothCore startup scripts or systemd), log rotation, alerting.
- [ ] P17.5 Release pipeline: core `bb/*` → staging realm → verify_all + 70-verify + smoke → prod, with a rollback plan (pin + DB backup). Exit: one full staged release done end to end.
- [ ] P17.6 Legal/risk note in `docs/DECISIONS.md`: the owner's decision about operating publicly (Ascension was shut down by a Blizzard lawsuit in 2026), recorded and not argued further by the agent.

## 7. Phase notes and pitfalls
- **First boot is slow** (world package import + updates). Don't kill it. `60-start.sh` waits up to 40 min (`BB_START_TIMEOUT`).
- **Realm offline after an authserver restart** is normal for up to `UpdateUptimeInterval` (1 min). Never clear flag 2 on the card row.
- **Every realm looks like CoA** → the env override didn't apply (`70-verify.sh` shows which).
- **Stock spells, no Reborn tooltips** → the DBC set isn't the Ascension original; re-extract with `--original`.
- **WSL kills the servers when the last window closes** → keep a WSL terminal open, or use `server/windows/start-bronzebeard.bat`.
- **Gameplay harness memory**: ~5 GB RSS per simulated server; use `--gameplay-jobs 1` on 16 GB machines; raise MySQL `max_prepared_stmt_count` if needed.
- **Pin bumps** can add pending SQL that changes behaviour. Re-run P7.2 and every `AUTO-VERIFIED` test after each bump.

## 8. Human gates (mirror of docs/HUMAN_GATES.md; batch them, never wait idle)
H1 **the client**: register at coa-development.org, install their launcher, let it download the client, write both paths (opened in P0, never waited on idly) · H2 rig DataDir (optional) · H3 passwords you want to remember (otherwise the agent generates them) ·
H4 Nexus download of the Ultra-HD pack · H5 one on-screen acceptance session (realm card, character create per class, a scripted
list of panels; screenshots into `docs/evidence/`) · H6 irreversible actions prepared by the agent · H7 IDA Pro licence (optional).

## 9. Reporting format (end of every session)
Write a PROGRESS line per finished step, and end the session with a short status in PROGRESS: boxes ticked, evidence paths, new blockers/gates,
and the next box. In chat, give the same in ≤10 lines.

## 10. Definition of done (the whole project)
1. `70-verify.sh` → `VERIFY: PASSED`; `verify_all.py` (all stages) → `VERIFY ALL: PASSED`; `03-verify-client.ps1` PASSED for the pristine and HD profiles.
2. `docs/feature-inventory.md`: no `UNTESTED` rows; every row proven or explicitly justified (N/A-BB / BLOCKED with an owner action).
3. All maps reachable with pathing; all UI panels in §4.4 fed correctly.
4. The repo reproduces the server from scratch (P14.4).
5. Launcher (P16) and production pipeline (P17) done, or explicitly deferred by a D-entry.
6. `docs/FINAL_REPORT.md` written; both repos committed; nothing forbidden committed (`git ls-files | grep -Ei '\.(mpq|dbc|exe|dll|blp|m2|adt|wmo)$'` is empty).

---

# Appendix A — Starter repository (create every file exactly; paths are relative to the repo root)

Files are delimited by `~~~~~~` fences, so the markdown inside them stays intact. Scripts were syntax-checked; `40-configure.sh` was run
against the real CoA `.dist` files at pin `fc1340ee`; `key_to_env` was diffed against the compiled AzerothCore function; `70-verify.sh` was
run against simulated logs. They were **not** run against a live MySQL/worldserver or on Windows. P1–P8 are where you prove them, and you fix them if needed.


## A.0 File index

- `.gitignore`
- `CLAUDE.md`
- `README.md`
- `core/README.md`
- `core/SOURCE_PIN`
- `server/README.md`
- `server/bronzebeard.env.example`
- `server/conf/authserver.overrides.conf`
- `server/conf/coa.overrides.conf`
- `server/conf/realm.conf`
- `server/conf/verify-all.json.template`
- `server/conf/worldserver.overrides.conf`
- `server/conf/modules/README.md`
- `server/sql/realmlist.sql.template`
- `server/scripts/00-install-deps.sh`
- `server/scripts/10-fetch-source.sh`
- `server/scripts/20-build.sh`
- `server/scripts/30-extract-data.sh`
- `server/scripts/40-configure.sh`
- `server/scripts/50-databases.sh`
- `server/scripts/55-realmlist.sh`
- `server/scripts/60-start.sh`
- `server/scripts/61-stop.sh`
- `server/scripts/65-account.sh`
- `server/scripts/70-verify.sh`
- `server/scripts/80-backup.sh`
- `server/scripts/common.sh`
- `server/windows/backup-bronzebeard.bat`
- `server/windows/start-bronzebeard.bat`
- `server/windows/stop-bronzebeard.bat`
- `server/windows/verify-bronzebeard.bat`
- `client/README.md`
- `client/config/Config.ultra.wtf`
- `client/config/realmlist.wtf`
- `client/scripts/01-snapshot-client.ps1`
- `client/scripts/02-configure-client.ps1`
- `client/scripts/03-verify-client.ps1`
- `client/scripts/04-install-ultra-hd.ps1`
- `client/scripts/05-apply-ultra-cvars.ps1`
- `docs/BLOCKERS.md`
- `docs/DECISIONS.md`
- `docs/HUMAN_GATES.md`
- `docs/PROGRESS.md`
- `docs/feature-inventory.md`
- `refs/REALM_SETUP_GUIDE.txt`
- `refs/client-facts.md`
- `refs/coa-repo-facts.md`
- `refs/rig-guide-errata.md`
- `refs/sources.md`

Empty placeholder files (create with `touch`): `client/addons/.gitkeep`, `client/manifests/.gitkeep`, `docs/evidence/.gitkeep`, `docs/systems/.gitkeep`, `refs/bronzebeard-live/.gitkeep`, `refs/re-notes/.gitkeep`

After creating them: `chmod +x server/scripts/*.sh`. The `.bat` files use CRLF line endings; every other file uses LF.


### `.gitignore`

~~~~~~text
# --- never commit game files, secrets or runtime state (see CLAUDE.md, hard rule 5) ---
core/azerothcore-wotlk-coa/
server/build/
server/install/
server/run/
server/bronzebeard.env
*.MPQ
*.mpq
*.dbc
*.m2
*.blp
*.wmo
*.adt
*.exe
*.dll
*.sql.gz
*.log
*.out
client/game/
client/packs/
~~~~~~


### `CLAUDE.md`

~~~~~~markdown
# CLAUDE.md — Bronzebeard Restoration (master context)

Read this whole file before doing anything in this repository. It is the single source of
project context for any Claude (or human) session. When something here conflicts with a
guess, this file wins; when this file conflicts with the actual code or a log, the code and
the log win, and this file must be corrected in the same change.

---

## 1. Mission

Restore **Bronzebeard — Warcraft Reborn** (Project Ascension's Classic+ realm for the
original 9 classes) as a **fully local, self-hosted realm**, playable with the Ascension
3.3.5a client (build 12340), with an optional ultra-HD client profile.

"Fully restored" means, in order:

1. **Boots**: authserver + worldserver start clean, `WORLD: World Initialized In …`, zero new
   unique errors.
2. **Is Bronzebeard**: the client shows the Bronzebeard realm card, and character creation offers
   the stock 9 classes with Warcraft Reborn spells/tooltips (Reborn spell IDs = stock + 1,100,000).
3. **Plays**: a real character can be created, logs in, levels, trains, and uses each
   Bronzebeard system listed in `docs/feature-inventory.md`.
4. **Matches live**: every feature in the inventory reaches `AUTO-VERIFIED`/`VERIFIED` (tested in game,
   evidence recorded), not just "the code exists".

### Context you must not forget

- **Ascension is gone.** All Ascension WoW realms, Bronzebeard included, shut down on
  **2026-09-04 19:00 PT (2026-09-05 04:00 CEST)** after a settlement with Blizzard. The website, launcher
  and socials were stripped of WoW content and repurposed. **Ascension's own client download is gone.**
  The client comes from the Conquest of AzerothCore launcher (https://coa-development.org/), installed by the user (gate H1).
- **The client is not ours to distribute.** Blizzard's lawsuit alleged that the Ascension client is a modified
  copy of the WoW client. Never commit client files, DBCs, MPQs, extracted maps or the HD pack to
  git, never upload them anywhere, and never search for or suggest third-party mirrors of the
  client. Our own launcher never ships it.
- **Server code = the CoA fork.** `Conquest-of-AzerothCore/azerothcore-wotlk-coa` (GPL-2.0,
  AzerothCore fork). It already contains Warcraft Reborn. **We do not fork the core into this repo**:
  we pin a commit, build it, configure it as Bronzebeard, and develop fixes as normal branches of
  that repo so they stay upstreamable.

---

## 2. Repository map

```
bronzebeard/
├── CLAUDE.md            this file: always-loaded operating rules
├── README.md            human quick start
├── .gitignore           game files, secrets and runtime state are never committed
├── core/                the server CORE: pinned CoA checkout (gitignored) + SOURCE_PIN + README
│   └── azerothcore-wotlk-coa/   ← git clone, our work happens on bb/* branches here
├── server/              everything that builds, configures, runs and verifies the server (bash, WSL)
│   ├── bronzebeard.env.example  → copy to bronzebeard.env (gitignored)
│   ├── conf/            realm.conf (per-realm AC_* env), *.overrides.conf, modules/, verify-all.json.template
│   ├── sql/             realmlist.sql.template (realm row + realm card)
│   ├── scripts/         00 deps · 10 source · 20 build · 30 data · 40 configure · 50 db · 55 realmlist
│   │                    · 60 start · 61 stop · 65 account · 70 verify · 80 backup · common.sh
│   ├── windows/         .bat wrappers (start/stop/verify/backup from Windows)
│   └── build/ install/ run/   (gitignored) build tree · CMAKE_INSTALL_PREFIX · data/ logs/ backups/
├── client/              Windows-side tooling for the player's client (PowerShell)
│   ├── config/          realmlist.wtf, Config.ultra.wtf
│   ├── manifests/       pristine-manifest.csv (hashes of the frozen client)
│   └── scripts/         01 snapshot · 02 configure · 03 verify · 04 ultra-HD · 05 ultra CVars
├── docs/                living project state
│   ├── MASTER_PROMPT.md       the full mission + plan (source of truth for "what next")
│   ├── PLAN.md                phase checklist with ticks (copied from MASTER_PROMPT §6, then ticked)
│   ├── feature-inventory.md   every Bronzebeard system + map → owner → proof → status
│   ├── PROGRESS.md            append-only log: date, phase, what was done, evidence
│   ├── DECISIONS.md           ADR-style decisions (context → decision → consequences)
│   ├── BLOCKERS.md            what is blocked, why, what was done instead
│   ├── HUMAN_GATES.md         the few actions only a human can do, batched
│   ├── systems/<ID>.md        one audit per system (expected vs actual, gaps, tests)
│   ├── RUNBOOK.md             operations (written in P14)
│   └── evidence/              logs, verify reports, screenshots referenced by the inventory
└── refs/                knowledge base (facts, sources, research, RE notes)
    ├── REALM_SETUP_GUIDE.txt  the original 4-realm rig guide (verbatim)
    ├── rig-guide-errata.md    what in that guide is wrong/outdated
    ├── coa-repo-facts.md      facts verified in the CoA source (file:line)
    ├── client-facts.md        client origin, layout, profiles, Ultra-HD pack
    ├── sources.md             every external source and what it was used for
    ├── bronzebeard-live/      researched live behaviour per inventory row
    └── re-notes/              reverse-engineering + binary patch notes (IDA/Ghidra MCP)
```

**Rule:** refs/ explains, docs/ tracks, server/ + client/ do, core/ is the code. A value lives in exactly one config file.

## 3. Ground-truth facts (verified — do not re-derive, do not contradict)

### 3.1 Realm identity

| Item | Value |
|---|---|
| Realm list name | `Bronzebeard - Warcraft Reborn` (exact; the card row must match it character for character) |
| Realm type in CoA | `CoA.ClassModel = "wcr"` — **"wcr" means Warcraft Reborn, NOT Wildcard** |
| Card game mode | `12` (0 Free-pick, 6 Wildcard, 11 CoA, 12 Warcraft Reborn) |
| Client build / gamebuild | `12340` (a wrong gamebuild gives a black screen at realm select) |
| Everything else in coa.conf | defaults (`CoA.RealmType = "live"`, `CoA.GameModeMask = 0`, `CoA.MapClass10ToWarrior = 1` is harmless on wcr) |
| Live realm XP | 1.5x (alpha announcement); a x1 option existed |

### 3.2 This standalone install (our choice, differs from the 4-realm rig)

| Item | Value |
|---|---|
| RealmID | `1` (Bronzebeard is the only realm here, so it also owns world-DB updates) |
| Card row id | `100` |
| authserver port | `3724` |
| worldserver port | `8085` |
| SOAP | off — graceful shutdown goes through the tmux console (`61-stop.sh`) |
| Databases | `bb_auth`, `bb_world`, `bb_characters` (user `bb`) |
| `Updates.EnableDatabases` | `7` (auth+characters+world — we are the only realm) |
| Host | Windows 10/11 + WSL2 Ubuntu 24.04, MySQL 8 inside WSL |
| Note | Do not run this at the same time as the old 4-realm rig: both bind authserver 3724. |

### 3.3 CoA server facts (from the source at the pinned commit; see refs/coa-repo-facts.md)

- Realm type is read from `CoA.ClassModel`; `"wcr"` sets `WarcraftReborn` (`src/server/coa/AscensionFreepick.cpp`).
- Reborn class spells load **from client DBCs**. If they don't, the log says
  `Warcraft Reborn class spells are unavailable: their client DBCs did not load`, and the realm
  quietly falls back to stock classes. **That line = FAIL.**
- Module configs (CoA.\*, CoAChallenges.\*, …) are read **only** from `<install>/etc/modules/`.
  A CoA.\* line in worldserver.conf, or a coa.conf beside it, is silently ignored.
- Environment variables override every config file. Name = `AC_` + key converted by
  `IniKeyToEnvVarKey` (`src/common/Configuration/Config.cpp`): `.`/`-`/space → `_`, `_` inserted at
  lower→Upper and letter↔digit boundaries, uppercased. `CoA.ClassModel` → `AC_CO_A_CLASS_MODEL`.
  Every applied override logs `> Config: Found config value '<key>' from environment variable '<VAR>'.`
- The worldserver needs `Logger.coa=4,Console Server` in worldserver.conf, or CoA logs only errors.
- An empty world DB is filled from the **CoA world package** (`data/coa-world/`), not
  `data/sql/base/db_world/`. That needs `SourceDirectory` = the CoA checkout. Allow 5+ minutes. A failed
  import leaves a partial schema: drop it and recreate it before retrying.
- `DataDir/dbc` must hold the **original Ascension client DBCs**. A stock or partial set silently
  drops content. Client and server must always use the **same** DBC set: a custom DBC change ships to the server DataDir and to the client (patch MPQ via the feed) in the same release.
- Build: out-of-source, C++20, `-DSCRIPTS=static -DMODULES=static`; `-DTOOLS_BUILD=all` is needed for
  the extractors **and** `dbimport` (the default is `none`).
- Verification in the CoA tree goes **only** through `python -B tools/verify_all.py`. Do not run
  ctest, harnesses or test scripts directly. Only `VERIFY ALL: PASSED` counts, and only for the
  stages that ran.
- SQL changes go **only** in `data/sql/updates/pending_db_*/`. `data/sql/base/`, `archive/` and
  `updates/db_*/` are immutable, and applied migration hashes must never change.

### 3.4 Client facts (see refs/client-facts.md)

- Use `Ascension.exe`, not `Wow.exe`. `Extensions.dll` is the Ascension client's **own** DLL (it
  holds the extension opcode table the server talks to). It must sit beside Ascension.exe. It is
  not a separate download.
- `Data\enUS\realmlist.wtf` = `set realmlist <server address>`. One client works for any realm.
- `map_extractor` loads every `patch*.MPQ` and lettered `patch-X.MPQ` in `Data\`. So **extract server
  data from the pristine snapshot before any HD pack is installed**, or HD models can change collision.
- The "Bronzebeard Ultra-HD Mod Pack" (Nexus Mods WoW mod 886, v2.0) adds `Patch-ZZ10/11/12/20/21.MPQ`
  (shaders, blood, music, texture upscales, HD models) plus a DXVK build and optional ReShade 6.6.1.
  v2.0 expects Ascension's own HD patch (`Patch-6.MPQ`) present. Every MPQ it adds must be checked
  for `DBFilesClient\*` entries before use (see 3.3: no DBC overrides).
- The launcher no longer serves WoW content. **Never open the old launcher against the client
  snapshot**: it is repurposed and could "update" or wipe the folder.

---

## 4. Hard rules

1. **No guessing on facts that a file, log or query can answer.** Read the code or run the check. If you
   can't verify something, write `UNVERIFIED:` in front of it.
2. **"Loads" is not "works".** A clean boot proves only loading. A feature is `VERIFIED` only after
   someone does it in game and the evidence (log excerpt, screenshot name, SQL result) is recorded
   in the feature inventory.
3. **Never edit `*.conf.dist`.** Configs are generated by `server/scripts/40-configure.sh` from the .dist
   files plus `server/conf/*.overrides.conf`. To change a setting, change the overrides and re-run the script.
4. **Per-realm CoA settings live in `server/conf/realm.conf`**, which is exported as `AC_*` env vars at
   start. After every start, `70-verify.sh` must show the "from environment variable" line for every key.
5. **Never commit**: client files, DBC/maps/vmaps/mmaps, MPQs, HD pack files, `bronzebeard.env`,
   passwords, DB dumps, logs. `.gitignore` covers these. Check `git status` before every commit.
6. **Keep the client snapshot pristine.** All client modifications are reversible and logged
   (`04-install-ultra-hd.ps1` keeps a backup plus an added-files list).
7. **Server changes are made in `core/azerothcore-wotlk-coa` on a `bb/<feature>` branch**, following that repo's
   `AGENTS.md`: SQL only in `pending_db_*`, verify with `verify_all.py`, and keep its license notices.
   Record the pinned commit in `core/SOURCE_PIN` whenever it moves.
8. **Graceful shutdown only** (`server shutdown 1` on the console — `61-stop.sh` does this).
   Killing the worldserver loses unsaved characters.
9. **Back up before risky steps**: `80-backup.sh` before any DB migration, pin bump or schema drop.
10. **Ask the user before anything irreversible** (dropping a DB that has characters, deleting client
    files, force-pushing).

---

## 5. Standard workflows

**Fresh setup / next work** — open `docs/PLAN.md`, take the first unticked box, do it, prove it, tick it, log it in `docs/PROGRESS.md`.

**Daily start / stop** (WSL):
```bash
cd ~/bronzebeard/server
./scripts/60-start.sh      # MySQL → authserver → worldserver (in tmux sessions bb-auth / bb-world)
./scripts/70-verify.sh     # must end with: VERIFY: PASSED
./scripts/61-stop.sh       # graceful
```
Attach the consoles with `tmux attach -t bb-world` (detach with Ctrl-b d).

**Changing a realm setting** → edit `server/conf/realm.conf` or `*.overrides.conf` →
`./scripts/40-configure.sh` → restart → `./scripts/70-verify.sh`.

**Fixing/restoring a feature**:
1. Pick a row in `docs/feature-inventory.md` and write down the expected live behaviour, with its source.
2. Find the owning code (the module/file column). Read it, and its README in the CoA tree.
3. `cd core/azerothcore-wotlk-coa && git switch -c bb/<feature>`; make the change; add SQL only under `pending_db_*`.
4. `python -B tools/verify_all.py --stages source,build,<focused> …` → `VERIFY ALL: PASSED`.
5. `server/scripts/20-build.sh` (install) → restart → `70-verify.sh` → test in game.
6. Update the inventory row (status + evidence + date). Commit in both repos.

**Updating the CoA pin** → `80-backup.sh all` → `10-fetch-source.sh --update` → `20-build.sh --clean` → `50-databases.sh --import` →
`60-start.sh` → `70-verify.sh` → re-run P7.2 + every AUTO-VERIFIED test, then re-verify `refs/coa-repo-facts.md`.

---

## 6. Definition of done (for any task)

- The change is made, and re-running its script is idempotent.
- `server/scripts/70-verify.sh` → `VERIFY: PASSED` (server tasks) and/or
  `client/scripts/03-verify-client.ps1` → `CLIENT VERIFY: PASSED` (client tasks).
- In-game acceptance done, or explicitly listed as pending.
- `docs/PLAN.md` ticked, `docs/PROGRESS.md` appended, `docs/feature-inventory.md` updated. Errata are added if a reference proved wrong.
- The final report says what was verified, what was not, and the exact evidence.

## 7. Troubleshooting index

| Symptom | Cause → fix |
|---|---|
| Realm behaves like CoA (21-class picker) | env override not applied → check `70-verify.sh` env lines; realm.conf key typo |
| Stock spells, no Reborn tooltips | `Warcraft Reborn class spells are unavailable` in log → DataDir/dbc isn't the Ascension DBC set |
| Card says "Conquest of Azeroth" / missing | card row missing, or its name before the first `!` ≠ realm name; `name` column not widened to varchar(100); authserver not restarted |
| Black screen at realm select | `gamebuild` ≠ 12340 |
| Realm offline though worldserver is up | authserver restarted → wait `UpdateUptimeInterval` (1 min) or `61-stop/60-start`; never clear flag on card row |
| ~30 s stall entering the world | on older CoA builds `CoA.PlaintextWorldHeaders` had to be 0; the key no longer exists at the current pin (it's not in coa.conf.dist or the source) → capture the log and investigate, don't add the key |
| Other PCs can't log in | `CoA.AllowRemoteClients = 1` + reachable realmlist address (not 127.0.0.1) + Windows firewall/WSL port forward |
| Content missing (items, currencies, GOs) | partial/stock DBCs → re-extract DBCs with `client_dbc.py --original` |
| Crash/odd collision after HD pack | server data extracted from the HD-patched client → re-extract from the pristine snapshot |
| World DB import failed | drop + recreate `bb_world`, check `SourceDirectory`, `server/scripts/50-databases.sh --recreate-world` |
~~~~~~


### `README.md`

~~~~~~markdown
# Bronzebeard — Warcraft Reborn, restored (local)

A self-hosted restoration of Project Ascension's **Bronzebeard** (Warcraft Reborn) realm on the
Conquest-of-AzerothCore server, for the Ascension 3.3.5a client (build 12340). Private, local preservation.

| Folder | What |
|---|---|
| `core/` | pinned CoA server source (cloned by `server/scripts/10-fetch-source.sh`) |
| `server/` | build, configure, run and verify scripts (WSL2 Ubuntu 24.04) |
| `client/` | client snapshot, configuration, verification and Ultra-HD tooling (Windows PowerShell) |
| `docs/` | plan with ticks, feature inventory, progress, decisions, blockers, human gates |
| `refs/` | verified facts, the original rig guide and its errata, sources |

**Operating rules: `CLAUDE.md`. Full mission and plan: `docs/MASTER_PROMPT.md`. Current state: `docs/PLAN.md`.**

```bash
# WSL, once
cd ~/bronzebeard/server && ./scripts/00-install-deps.sh
cp bronzebeard.env.example bronzebeard.env && nano bronzebeard.env
./scripts/10-fetch-source.sh && ./scripts/20-build.sh && ./scripts/30-extract-data.sh
./scripts/40-configure.sh && ./scripts/50-databases.sh
# every day
./scripts/60-start.sh && ./scripts/70-verify.sh      # … play …   ./scripts/61-stop.sh
```
```powershell
# Windows, once (PowerShell, from \\wsl$\Ubuntu-24.04\home\<you>\bronzebeard\client\scripts)
powershell -ExecutionPolicy Bypass -File .\01-snapshot-client.ps1 -Source "<your existing Ascension client folder>"
powershell -ExecutionPolicy Bypass -File .\02-configure-client.ps1
powershell -ExecutionPolicy Bypass -File .\03-verify-client.ps1
```
Never commit client files, game data or `server/bronzebeard.env`.
~~~~~~


### `core/README.md`

~~~~~~markdown
# core/

`azerothcore-wotlk-coa/` is a full git clone of https://github.com/Conquest-of-AzerothCore/azerothcore-wotlk-coa,
checked out at the commit in `SOURCE_PIN` by `server/scripts/10-fetch-source.sh`. It is gitignored here and has
its own history.

- Bronzebeard work happens on `bb/<feature>` branches inside that clone, following its `AGENTS.md`
  (SQL only in `data/sql/updates/pending_db_*`, verify with `python -B tools/verify_all.py`).
- `SOURCE_PIN` is committed in this repo. Change it only with `10-fetch-source.sh --update`, followed by
  the pin-update workflow in `CLAUDE.md`.
- Remotes: `origin` = CoA fork, `upstream` = azerothcore/azerothcore-wotlk.
~~~~~~


### `core/SOURCE_PIN`

~~~~~~text
fc1340ee56088d08d0fd7b8a0535453723dd45a2
~~~~~~


### `server/README.md`

~~~~~~markdown
# server/

Bash scripts for WSL2 Ubuntu 24.04. Each script sources `scripts/common.sh`, which loads `bronzebeard.env`.

| Step | Script | Result |
|---|---|---|
| 0 | `00-install-deps.sh` | compilers, Boost, MySQL 8, tmux, Python |
| 1 | `10-fetch-source.sh [--update]` | `core/azerothcore-wotlk-coa` at `core/SOURCE_PIN` |
| 2 | `20-build.sh [--clean]` | `install/bin` (authserver, worldserver, dbimport, extractors), `install/etc` |
| 3 | `30-extract-data.sh [--force]` | `run/data/{dbc,maps,vmaps,mmaps,Cameras}` (copied from RIG_DATADIR, or extracted from the pristine client) |
| 4 | `40-configure.sh` | generated worldserver/authserver/dbimport/modules confs (never hand-edit) |
| 5 | `50-databases.sh [--import\|--recreate-world]` | user + schemas + dbimport + realmlist |
| 5b | `55-realmlist.sh` | realm row + realm card |
| run | `60-start.sh` / `61-stop.sh [--world] [--force]` | tmux sessions `bb-auth`, `bb-world`; graceful stop |
| acct | `65-account.sh <name> <pass> [gm]` | account via the worldserver console |
| check | `70-verify.sh` | `VERIFY: PASSED` / `FAILED (n)` |
| backup | `80-backup.sh [all\|auth\|characters\|world]` | `run/backups/*.sql.gz`, rotated |

Per-realm CoA keys: `conf/realm.conf`, exported as `AC_*` environment variables (the worldserver ignores CoA keys in
worldserver.conf). Shared module values: `conf/coa.overrides.conf`, `conf/modules/*.overrides.conf`.

WSL tip: if the servers stop when you close the last WSL window, keep one WSL terminal open, or start them
from `windows/start-bronzebeard.bat` and leave that window open.
~~~~~~


### `server/bronzebeard.env.example`

~~~~~~bash
# Copy to server/bronzebeard.env (gitignored) and fill in. Sourced by every server script.

# --- CoA source pin -------------------------------------------------------------
COA_REPO_URL="https://github.com/Conquest-of-AzerothCore/azerothcore-wotlk-coa.git"
COA_BRANCH="main"
# Commit to build. Empty = use core/SOURCE_PIN. Set "HEAD" to build the branch tip.
COA_COMMIT=""

# --- Database (MySQL 8 in WSL) ---------------------------------------------------
DB_HOST="127.0.0.1"
DB_PORT="3306"
DB_USER="bb"
DB_PASS="change-me-now"
DB_AUTH="bb_auth"
DB_WORLD="bb_world"
DB_CHARS="bb_characters"

# --- Realm ---------------------------------------------------------------------------
REALM_ID="1"
REALM_NAME="Bronzebeard - Warcraft Reborn"
CARD_ID="100"
# Card description spell. The rig used 1397607 (7 digits; the other cards used 8-digit
# 13977xxx IDs). UNVERIFIED: check that the card's description renders (plan P6.3).
CARD_DESC_SPELL="1397607"
# Address the CLIENT uses to reach this server. 127.0.0.1 for same-PC play; the PC's LAN IP
# for other machines (then also set CoA.AllowRemoteClients = 1 in conf/coa.overrides.conf).
REALM_ADDRESS="127.0.0.1"
AUTH_PORT="3724"
WORLD_PORT="8085"

# --- Paths ------------------------------------------------------------------------------
# Defaults live inside the repo. If the repo sits on a Windows drive (/mnt/c, /mnt/d), set ALL FOUR
# to Linux paths, e.g. $HOME/bb-runtime/core/azerothcore-wotlk-coa, $HOME/bb-runtime/build, …/install, …/run
# SRC_DIR=""      # default <repo>/core/azerothcore-wotlk-coa
# BUILD_DIR=""    # default server/build
# INSTALL_DIR=""  # default server/install
# RUN_DIR=""      # default server/run   (data/, logs/, backups/)

# Pristine client snapshot as seen from WSL (used only by 30-extract-data.sh).
CLIENT_DIR="/mnt/d/Bronzebeard/client"
# Optional: an existing known-good DataDir from the old rig (dbc/ maps/ vmaps/ mmaps/ Cameras/).
# If set, 30-extract-data.sh copies it instead of extracting.
RIG_DATADIR=""
# mpqcli binary (Linux build), required for DBC extraction by apps/coa-dbc/client_dbc.py.
MPQCLI=""

# --- Build ------------------------------------------------------------------------
JOBS="$(nproc)"
CMAKE_BUILD_TYPE="RelWithDebInfo"
~~~~~~


### `server/conf/authserver.overrides.conf`

~~~~~~ini
# Static authserver.conf settings applied by 40-configure.sh (DB + LogsDir + port come from bronzebeard.env).
Updates.EnableDatabases = 1
Updates.AutoSetup = 1
~~~~~~


### `server/conf/coa.overrides.conf`

~~~~~~ini
# Settings written INTO <install>/etc/modules/coa.conf by 40-configure.sh (shared, not per realm).
# Values here are the coa.conf.dist defaults that matter most, pinned explicitly so a .dist
# change upstream cannot silently flip them.

CoA.Enable = 1

# 0 = loopback clients only. Set to 1 when players connect from another machine, and set
# REALM_ADDRESS in bronzebeard.env to this PC's LAN IP. Restart to apply.
CoA.AllowRemoteClients = 0

# Protocol discovery logging; noisy. Keep 1 during bring-up, set 0 once stable.
CoA.LogConsumedPackets = 1
~~~~~~


### `server/conf/realm.conf`

~~~~~~ini
# Per-realm module settings for Bronzebeard. 60-start.sh exports each line as an AC_* environment
# variable on the worldserver process (env vars override every config file), and 70-verify.sh
# checks that the worldserver log confirms each one ("Found config value ... from environment variable").
#
# Only Warcraft Reborn-specific keys belong here. Everything else in coa.conf stays at defaults.
# NOTE: "wcr" = Warcraft Reborn. It is NOT Wildcard (Wildcard = hero + GameModeMask 64).

CoA.ClassModel = wcr
~~~~~~


### `server/conf/verify-all.json.template`

~~~~~~json
{
  "build_directory": "build-verify",
  "worldserver_config": "@ETC_DIR@/worldserver.conf",
  "server_modules_dir": "@ETC_DIR@/modules",
  "dbc_directory": "@DATA_DIR@/dbc"
}
~~~~~~


### `server/conf/worldserver.overrides.conf`

~~~~~~ini
# Static worldserver.conf settings applied by 40-configure.sh on top of worldserver.conf.dist.
# DB credentials, paths, RealmID and ports are filled from bronzebeard.env by the script itself.
# Never put CoA.* or other module keys here: the worldserver ignores them in this file.

# Rig defaults (refs/REALM_SETUP_GUIDE.txt §2.2)
SkipCinematics = 2
UpdateUptimeInterval = 1
CharactersPerRealm = 10
PlayerStart.CustomSpells = 1

# Standalone: this realm owns auth + characters + world updates.
Updates.EnableDatabases = 7
Updates.AutoSetup = 1


# CoA logging (docs/coa/README.md): without this, CoA logs only errors.
Logger.coa = 4,Console Server

Console.Enable = 1

# SOAP stays off: 61-stop.sh shuts down through the tmux console instead.
SOAP.Enabled = 0
~~~~~~


### `server/conf/modules/README.md`

~~~~~~markdown
Optional per-module overrides. A file named `<module>.overrides.conf` here is applied by
`40-configure.sh` to `<install>/etc/modules/<module>.conf`, using the same base name as the installed
`.conf.dist`. For example, `mod-coa-challenges.overrides.conf` applies to `mod-coa-challenges.conf`.

Shared, not per realm. Per-realm keys belong in `../realm.conf`.
~~~~~~


### `server/sql/realmlist.sql.template`

~~~~~~sql
-- Bronzebeard realm row + realm-select card. Applied by scripts/55-realmlist.sh (idempotent).
-- @VARS@ are filled from bronzebeard.env. See refs/REALM_SETUP_GUIDE.txt §2.3–2.4.

-- The card name packs 8 fields and is longer than the stock varchar(32).
ALTER TABLE realmlist MODIFY COLUMN `name` varchar(100)
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '';

-- The playable realm. gamebuild MUST be 12340 (otherwise: black screen at realm select).
INSERT INTO realmlist
  (id, name, address, localAddress, localSubnetMask, port,
   icon, flag, timezone, allowedSecurityLevel, population, gamebuild)
VALUES
  (@REALM_ID@, '@REALM_NAME@', '@REALM_ADDRESS@', '@REALM_ADDRESS@', '255.255.255.0', @WORLD_PORT@,
   0, 2, 1, 0, 0, 12340)
ON DUPLICATE KEY UPDATE
  name = VALUES(name), address = VALUES(address), localAddress = VALUES(localAddress),
  localSubnetMask = VALUES(localSubnetMask), port = VALUES(port), icon = VALUES(icon),
  timezone = VALUES(timezone), allowedSecurityLevel = VALUES(allowedSecurityLevel),
  gamebuild = VALUES(gamebuild);

-- The realm CARD: a pseudo-realm, always offline (flag 2), timezone 2, port 1.
-- name = <realm name>!<expansion>!<game mode>!<image>!<unlocked>!<page>!<index>!<description spell>
-- game mode 12 = Warcraft Reborn. The text before the first '!' must equal the realm name EXACTLY.
INSERT INTO realmlist
  (id, name, address, localAddress, localSubnetMask, port,
   icon, flag, timezone, allowedSecurityLevel, population, gamebuild)
VALUES
  (@CARD_ID@, '@REALM_NAME@!0!12!Bronzebeard!1!1!1!@CARD_DESC_SPELL@', '@REALM_ADDRESS@', '@REALM_ADDRESS@',
   '255.255.255.0', 1, 0, 2, 2, 0, 0, 12340)
ON DUPLICATE KEY UPDATE
  name = VALUES(name), address = VALUES(address), localAddress = VALUES(localAddress),
  port = 1, flag = 2, timezone = 2, gamebuild = 12340;

-- Remove the stock AzerothCore sample realm only if it is not ours (id 1 is ours here).
DELETE FROM realmlist WHERE name = 'AzerothCore' AND id NOT IN (@REALM_ID@, @CARD_ID@);

SELECT id, name, address, port, flag, timezone, gamebuild FROM realmlist ORDER BY id;
~~~~~~


### `server/scripts/00-install-deps.sh`

~~~~~~bash
#!/usr/bin/env bash
# Plan P1.2 — install build + runtime dependencies on WSL2 Ubuntu 24.04 (needs sudo).
# This runs before bronzebeard.env exists, so it does not source common.sh.
set -euo pipefail

if ! grep -qi "ubuntu" /etc/os-release; then
  echo "[bb] WARN: tested on Ubuntu 24.04 (WSL2). Other distros: install the equivalents by hand." >&2
fi

sudo apt-get update
sudo apt-get install -y \
  git cmake make ninja-build clang lld gcc g++ \
  libmysqlclient-dev libssl-dev libbz2-dev libreadline-dev libncurses-dev \
  libboost-all-dev zlib1g-dev \
  mysql-server mysql-client \
  python3 python3-venv tmux curl unzip p7zip-full ripgrep

# CoA needs C++20 + Boost.PropertyTree (part of libboost-all-dev).
cmake --version | head -1
clang++ --version | head -1
python3 --version   # verify_all.py and the CoA data tools need Python 3.11+

# MySQL inside WSL: make sure it runs. WSL2 with systemd uses systemctl; without it, use service.
if command -v systemctl >/dev/null && systemctl is-system-running >/dev/null 2>&1; then
  sudo systemctl enable --now mysql
else
  sudo service mysql start
fi

cat <<'EOF'

[bb] Dependencies installed.
Next:
  cp server/bronzebeard.env.example server/bronzebeard.env   # and edit passwords + CLIENT_DIR
  ./scripts/10-fetch-source.sh

mpqcli (needed only to extract DBCs yourself): build it from https://github.com/TheGrayDot/mpqcli
and set MPQCLI=/path/to/mpqcli in bronzebeard.env. Not needed if you copy RIG_DATADIR.
EOF
~~~~~~


### `server/scripts/10-fetch-source.sh`

~~~~~~bash
#!/usr/bin/env bash
# Plan P3.1 — clone the CoA server source and check out the pinned commit.
#   ./10-fetch-source.sh            clone if missing, check out the pin
#   ./10-fetch-source.sh --update   fetch origin, move to the tip of COA_BRANCH, rewrite SOURCE_PIN
source "$(dirname "$0")/common.sh"
need git

update=0; [[ "${1:-}" == "--update" ]] && update=1
pin_file="$REPO_ROOT/core/SOURCE_PIN"
pin="${COA_COMMIT:-}"; [[ -z "$pin" && -f "$pin_file" ]] && pin="$(tr -d '[:space:]' < "$pin_file")"

if [[ ! -d "$SRC_DIR/.git" ]]; then
  log "cloning $COA_REPO_URL → $SRC_DIR (full clone: the world package and history are needed)"
  mkdir -p "$(dirname "$SRC_DIR")"
  git clone --branch "$COA_BRANCH" "$COA_REPO_URL" "$SRC_DIR"
  git -C "$SRC_DIR" remote add upstream https://github.com/azerothcore/azerothcore-wotlk.git 2>/dev/null || true
fi

cd "$SRC_DIR"
if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  die "the CoA checkout has uncommitted changes — commit/stash them on your bb/* branch first"
fi

git fetch origin "$COA_BRANCH"
if (( update )); then
  git switch "$COA_BRANCH" && git merge --ff-only "origin/$COA_BRANCH"
  git rev-parse HEAD > "$pin_file"
  log "pin moved to $(cat "$pin_file") — rebuild, start once, run 70-verify.sh, commit SOURCE_PIN"
elif [[ -n "$pin" && "$pin" != "HEAD" ]]; then
  current_branch="$(git branch --show-current)"
  if [[ "$current_branch" == bb/* ]]; then
    log "on working branch $current_branch — leaving it (pin $pin is the base)"
    git merge-base --is-ancestor "$pin" HEAD || warn "branch $current_branch does not contain the pin $pin"
  else
    git -c advice.detachedHead=false checkout "$pin"
  fi
else
  git switch "$COA_BRANCH" && git merge --ff-only "origin/$COA_BRANCH"
fi

log "source at $(git rev-parse --short HEAD) ($(git log -1 --format=%cd --date=short))"
# The world package must be present for AutoSetup (data/coa-world/*.zip + baseline.json).
ls data/coa-world/*.zip >/dev/null 2>&1 || die "data/coa-world/*.zip missing — the clone is incomplete"
log "world package: $(ls data/coa-world/*.zip | xargs -n1 basename)"
~~~~~~


### `server/scripts/20-build.sh`

~~~~~~bash
#!/usr/bin/env bash
# Plan P4.1 — configure, build and install the CoA server (worldserver, authserver, dbimport, extractors).
#   ./20-build.sh           incremental build + install
#   ./20-build.sh --clean   wipe build/ first (use after a pin bump that adds source files)
source "$(dirname "$0")/common.sh"
need cmake; need clang++

[[ -d "$SRC_DIR" ]] || die "no source at $SRC_DIR — run 10-fetch-source.sh"
[[ "${1:-}" == "--clean" ]] && { log "removing $BUILD_DIR"; rm -rf "$BUILD_DIR"; }
mkdir -p "$BUILD_DIR"

gen=(); command -v ninja >/dev/null && [[ ! -f "$BUILD_DIR/CMakeCache.txt" ]] && gen=(-G Ninja)

# Always (re)configure: a new module .cpp needs CMake source discovery (.agents/docs/build.md).
cmake -S "$SRC_DIR" -B "$BUILD_DIR" "${gen[@]}" \
  -DCMAKE_INSTALL_PREFIX="$INSTALL_DIR" \
  -DCMAKE_BUILD_TYPE="${CMAKE_BUILD_TYPE:-RelWithDebInfo}" \
  -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
  -DSCRIPTS=static -DMODULES=static \
  -DAPPS_BUILD=all -DTOOLS_BUILD=all \
  -DWITH_WARNINGS=0

cmake --build "$BUILD_DIR" --parallel "$JOBS"
cmake --install "$BUILD_DIR"

for b in authserver worldserver dbimport map_extractor vmap4_extractor vmap4_assembler mmaps_generator; do
  [[ -x "$BIN_DIR/$b" ]] || die "missing $BIN_DIR/$b after install"
done
[[ -f "$ETC_DIR/modules/coa.conf.dist" ]] || die "coa.conf.dist was not installed to $ETC_DIR/modules"
log "build OK at $(git -C "$SRC_DIR" rev-parse --short HEAD) → $INSTALL_DIR"
~~~~~~


### `server/scripts/30-extract-data.sh`

~~~~~~bash
#!/usr/bin/env bash
# Plan P5.2 — produce the worldserver DataDir: dbc/ maps/ vmaps/ mmaps/ Cameras/.
#
# Option A (fastest, known-good): RIG_DATADIR set → copy the old rig's DataDir.
# Option B: extract from the PRISTINE client snapshot (CLIENT_DIR), never from the HD-patched copy:
#   map_extractor reads every patch*.MPQ / patch-X.MPQ, so HD archives would leak into the server data.
#   DBCs come from apps/coa-dbc/client_dbc.py --original (the launcher's untouched NAME.ORIGINAL copies).
#
#   ./30-extract-data.sh            run whatever is missing
#   ./30-extract-data.sh --force    redo everything
source "$(dirname "$0")/common.sh"

force=0; [[ "${1:-}" == "--force" ]] && force=1
mkdir -p "$DATA_DIR"

have() { [[ -d "$DATA_DIR/$1" ]] && [[ -n "$(ls -A "$DATA_DIR/$1" 2>/dev/null)" ]]; }

if [[ -n "${RIG_DATADIR:-}" ]]; then
  [[ -f "$RIG_DATADIR/dbc/Spell.dbc" ]] || die "RIG_DATADIR=$RIG_DATADIR has no dbc/Spell.dbc"
  log "copying known-good DataDir from $RIG_DATADIR"
  for d in dbc maps vmaps mmaps Cameras; do
    [[ -d "$RIG_DATADIR/$d" ]] && rsync -a --delete "$RIG_DATADIR/$d/" "$DATA_DIR/$d/"
  done
else
  [[ -d "$CLIENT_DIR/Data" ]] || die "CLIENT_DIR=$CLIENT_DIR has no Data/ — point it at the pristine snapshot"
  if ls "$CLIENT_DIR"/Data/[Pp]atch-ZZ*.MPQ >/dev/null 2>&1; then
    die "CLIENT_DIR contains Patch-ZZ*.MPQ (the Ultra-HD pack). Extract from the pristine snapshot only."
  fi
  work="$RUN_DIR/extract-work"; mkdir -p "$work"
  ln -sfn "$CLIENT_DIR/Data" "$work/Data"
  cd "$work"

  if (( force )) || ! have maps; then
    log "map_extractor (maps, Cameras, stock dbc)"
    rm -rf dbc maps Cameras
    "$BIN_DIR/map_extractor"
    rsync -a --delete maps/ "$DATA_DIR/maps/"
    [[ -d Cameras ]] && rsync -a --delete Cameras/ "$DATA_DIR/Cameras/"
  fi
  if (( force )) || ! have vmaps; then
    log "vmap4_extractor + vmap4_assembler"
    rm -rf Buildings vmaps; mkdir -p vmaps
    "$BIN_DIR/vmap4_extractor"
    "$BIN_DIR/vmap4_assembler" Buildings vmaps
    rsync -a --delete vmaps/ "$DATA_DIR/vmaps/"
    rm -rf Buildings
  fi
  if (( force )) || ! have mmaps; then
    log "mmaps_generator (this can take hours)"
    rm -rf mmaps; mkdir -p mmaps
    # mmaps_generator reads maps/ and vmaps/ from the working directory.
    [[ -e maps ]]  || ln -s "$DATA_DIR/maps" maps
    [[ -e vmaps ]] || ln -s "$DATA_DIR/vmaps" vmaps
    "$BIN_DIR/mmaps_generator"
    rsync -a --delete mmaps/ "$DATA_DIR/mmaps/"
  fi

  if (( force )) || ! [[ -f "$DATA_DIR/dbc/Spell.dbc" && -f "$DATA_DIR/dbc/client-dbc.manifest.json" ]]; then
    [[ -n "${MPQCLI:-}" && -x "$MPQCLI" ]] || die "set MPQCLI in bronzebeard.env (https://github.com/TheGrayDot/mpqcli)"
    log "client DBCs via CoA client_dbc.py --original"
    out="$RUN_DIR/client-dbc"; rm -rf "$out"
    python3 -B "$SRC_DIR/apps/coa-dbc/client_dbc.py" extract "$CLIENT_DIR/Data" "$out" --original --mpqcli "$MPQCLI"
    python3 -B "$SRC_DIR/apps/coa-dbc/client_dbc.py" check "$out"
    rsync -a --delete "$out/" "$DATA_DIR/dbc/"
  fi
fi

# Sanity: these are the folders the worldserver opens.
for d in dbc maps vmaps mmaps; do have "$d" || die "DataDir/$d is empty"; done
[[ -f "$DATA_DIR/dbc/Spell.dbc" ]] || die "DataDir/dbc/Spell.dbc missing"
log "DataDir ready: $DATA_DIR"
for d in dbc maps vmaps mmaps Cameras; do
  [[ -d "$DATA_DIR/$d" ]] && printf '   %-8s %6s files  %s\n' "$d" "$(find "$DATA_DIR/$d" -type f | wc -l)" "$(du -sh "$DATA_DIR/$d" | cut -f1)"
done
python3 -B "$SRC_DIR/apps/coa-dbc/client_dbc.py" check "$DATA_DIR/dbc" || warn "client_dbc.py check reported problems — read them before continuing"
~~~~~~


### `server/scripts/40-configure.sh`

~~~~~~bash
#!/usr/bin/env bash
# Plan P6.1 — generate worldserver.conf, authserver.conf, dbimport.conf and modules/*.conf
# from the installed .dist files + server/conf/*.overrides.conf + bronzebeard.env.
# Idempotent: it always regenerates from .dist, so never hand-edit the generated files.
source "$(dirname "$0")/common.sh"

[[ -f "$ETC_DIR/worldserver.conf.dist" ]] || die "no $ETC_DIR/worldserver.conf.dist — run 20-build.sh"
mkdir -p "$LOGS_DIR" "$DATA_DIR"

db_info() { printf '"%s;%s;%s;%s;%s"' "$DB_HOST" "$DB_PORT" "$DB_USER" "$DB_PASS" "$1"; }

gen() {  # gen <dist> <out>
  cp "$1" "$2"; chmod 600 "$2"   # holds the DB password
}

# --- worldserver.conf -------------------------------------------------------------------
ws="$ETC_DIR/worldserver.conf"
gen "$ETC_DIR/worldserver.conf.dist" "$ws"
conf_apply_file "$ws" "$CONF_DIR/worldserver.overrides.conf"
conf_set "$ws" RealmID               "$REALM_ID"
conf_set "$ws" WorldServerPort       "$WORLD_PORT"
conf_set "$ws" LoginDatabaseInfo     "$(db_info "$DB_AUTH")"
conf_set "$ws" WorldDatabaseInfo     "$(db_info "$DB_WORLD")"
conf_set "$ws" CharacterDatabaseInfo "$(db_info "$DB_CHARS")"
conf_set "$ws" DataDir               "\"$DATA_DIR\""
conf_set "$ws" LogsDir               "\"$LOGS_DIR\""
conf_set "$ws" SourceDirectory       "\"$SRC_DIR\""      # needed for the CoA world package + updates
conf_set "$ws" PidFile               "\"$RUN_DIR/worldserver.pid\""
# Module keys in worldserver.conf are ignored by the server; refuse to generate a misleading file.
if grep -Eq '^[[:space:]]*(CoA|CoAChallenges|HighRisk|Ascension)\.' "$CONF_DIR/worldserver.overrides.conf"; then
  die "worldserver.overrides.conf contains module keys — move them to realm.conf or coa.overrides.conf"
fi

# --- authserver.conf --------------------------------------------------------------------
as="$ETC_DIR/authserver.conf"
gen "$ETC_DIR/authserver.conf.dist" "$as"
conf_apply_file "$as" "$CONF_DIR/authserver.overrides.conf"
conf_set "$as" RealmServerPort   "$AUTH_PORT"
conf_set "$as" LoginDatabaseInfo "$(db_info "$DB_AUTH")"
conf_set "$as" LogsDir           "\"$LOGS_DIR\""
conf_set "$as" SourceDirectory   "\"$SRC_DIR\""
conf_set "$as" PidFile           "\"$RUN_DIR/authserver.pid\""

# --- dbimport.conf ----------------------------------------------------------------------
di="$ETC_DIR/dbimport.conf"
if [[ -f "$ETC_DIR/dbimport.conf.dist" ]]; then
  gen "$ETC_DIR/dbimport.conf.dist" "$di"
  conf_set "$di" LoginDatabaseInfo     "$(db_info "$DB_AUTH")"
  conf_set "$di" WorldDatabaseInfo     "$(db_info "$DB_WORLD")"
  conf_set "$di" CharacterDatabaseInfo "$(db_info "$DB_CHARS")"
  conf_set "$di" SourceDirectory       "\"$SRC_DIR\""
  conf_set "$di" LogsDir               "\"$LOGS_DIR\""
  conf_set "$di" Updates.EnableDatabases 7
  conf_set "$di" Updates.AutoSetup     1
else
  warn "dbimport.conf.dist not installed (TOOLS_BUILD must be all or db-only)"
fi

# --- module configs: every *.conf.dist → *.conf (defaults), then coa overrides -------------
shopt -s nullglob
for dist in "$ETC_DIR"/modules/*.conf.dist; do
  out="${dist%.dist}"
  [[ -f "$out" ]] && cp "$out" "$out.prev"   # keep the previous generation for diffing
  cp "$dist" "$out"
done
[[ -f "$ETC_DIR/modules/coa.conf" ]] || die "no modules/coa.conf generated"
conf_apply_file "$ETC_DIR/modules/coa.conf" "$CONF_DIR/coa.overrides.conf"
# Per-module override files: conf/modules/<name>.overrides.conf → etc/modules/<name>.conf
for ov in "$CONF_DIR"/modules/*.overrides.conf; do
  target="$ETC_DIR/modules/$(basename "${ov%.overrides.conf}").conf"
  [[ -f "$target" ]] || die "$ov targets $target, which does not exist"
  conf_apply_file "$target" "$ov"
done
# realm.conf keys must NOT also be set in a file (the env var wins anyway, but keep one source).
while IFS=$'\t' read -r key _; do
  grep -Rqs "^[[:space:]]*${key//./\\.}[[:space:]]*=" "$CONF_DIR/coa.overrides.conf" "$CONF_DIR"/modules/ 2>/dev/null \
    && warn "$key is in realm.conf and in an overrides file — realm.conf (env var) wins"
done < <(read_kv_file "$CONF_DIR/realm.conf")

# --- verify_all.py settings inside the CoA checkout (gitignored there) ---------------------------
if [[ -d "$SRC_DIR/conf" ]]; then
  sed -e "s#@ETC_DIR@#$ETC_DIR#g" -e "s#@DATA_DIR@#$DATA_DIR#g" \
    "$CONF_DIR/verify-all.json.template" > "$SRC_DIR/conf/verify-all.json"
fi

log "configs generated in $ETC_DIR (worldserver, authserver, dbimport, $(ls "$ETC_DIR"/modules/*.conf | wc -l) module configs)"
log "per-realm env overrides that 60-start.sh will export:"
realm_env_pairs | sed 's/^/   /'
~~~~~~


### `server/scripts/50-databases.sh`

~~~~~~bash
#!/usr/bin/env bash
# Plan P6.2 — create the MySQL user + empty schemas, then populate them with dbimport.
#   ./50-databases.sh             create user/schemas (idempotent), then import if the schemas are empty
#   ./50-databases.sh --import    run dbimport again (applies pending updates)
#   ./50-databases.sh --recreate-world   DROP and recreate bb_world (failed import) — asks first
# Needs: 20-build.sh (dbimport) and 40-configure.sh (dbimport.conf). Root access through `sudo mysql`.
source "$(dirname "$0")/common.sh"
need mysql

root_sql() { sudo mysql --batch "$@"; }

if [[ "${1:-}" == "--recreate-world" ]]; then
  read -r -p "DROP database $DB_WORLD and recreate it empty? type yes: " ok
  [[ "$ok" == "yes" ]] || die "aborted"
  "$SCRIPTS_DIR/80-backup.sh" world || warn "backup failed (empty schema?) — continuing"
  root_sql -e "DROP DATABASE IF EXISTS \`$DB_WORLD\`;"
fi

log "creating user '$DB_USER' and schemas (idempotent)"
root_sql <<SQL
CREATE USER IF NOT EXISTS '$DB_USER'@'localhost' IDENTIFIED BY '$DB_PASS';
CREATE USER IF NOT EXISTS '$DB_USER'@'127.0.0.1' IDENTIFIED BY '$DB_PASS';
ALTER USER '$DB_USER'@'localhost' IDENTIFIED BY '$DB_PASS';
ALTER USER '$DB_USER'@'127.0.0.1' IDENTIFIED BY '$DB_PASS';
CREATE DATABASE IF NOT EXISTS \`$DB_AUTH\`  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS \`$DB_WORLD\` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS \`$DB_CHARS\` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
GRANT ALL PRIVILEGES ON \`$DB_AUTH\`.*  TO '$DB_USER'@'localhost', '$DB_USER'@'127.0.0.1';
GRANT ALL PRIVILEGES ON \`$DB_WORLD\`.* TO '$DB_USER'@'localhost', '$DB_USER'@'127.0.0.1';
GRANT ALL PRIVILEGES ON \`$DB_CHARS\`.* TO '$DB_USER'@'localhost', '$DB_USER'@'127.0.0.1';
FLUSH PRIVILEGES;
SQL

bb_mysql -e "SELECT 1" >/dev/null || die "cannot log in as $DB_USER@$DB_HOST:$DB_PORT"

tables() { bb_mysql -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$1'"; }
if [[ "${1:-}" == "--import" || "$(tables "$DB_WORLD")" == "0" || "$(tables "$DB_AUTH")" == "0" || "$(tables "$DB_CHARS")" == "0" ]]; then
  [[ -f "$ETC_DIR/dbimport.conf" ]] || die "no $ETC_DIR/dbimport.conf — run 40-configure.sh first"
  log "dbimport: populating/updating auth, characters, world (an empty world imports the CoA package: 5+ min)"
  mkdir -p "$LOGS_DIR"
  ( cd "$BIN_DIR" && ./dbimport -c "$ETC_DIR/dbimport.conf" ) 2>&1 | tee "$LOGS_DIR/dbimport.out"
  [[ "${PIPESTATUS[0]}" == "0" ]] || die "dbimport failed — read $LOGS_DIR/dbimport.out. A failed world import leaves a partial schema: ./50-databases.sh --recreate-world"
fi

for s in "$DB_AUTH" "$DB_WORLD" "$DB_CHARS"; do printf '   %-16s %s tables\n' "$s" "$(tables "$s")"; done

log "realmlist rows + realm card"
"$SCRIPTS_DIR/55-realmlist.sh"
~~~~~~


### `server/scripts/55-realmlist.sh`

~~~~~~bash
#!/usr/bin/env bash
# Plan P6.2 — write the Bronzebeard realmlist row and its realm card into the auth DB.
# Re-run after changing REALM_NAME / REALM_ADDRESS / ports, then restart the authserver.
source "$(dirname "$0")/common.sh"
need mysql

for v in REALM_ID REALM_NAME REALM_ADDRESS WORLD_PORT CARD_ID CARD_DESC_SPELL; do
  [[ -n "${!v:-}" ]] || die "$v is empty in bronzebeard.env"
done
[[ "$REALM_NAME" != *"'"* && "$REALM_NAME" != *"!"* ]] || die "REALM_NAME may not contain ' or !"
[[ "$REALM_ID" =~ ^[0-9]+$ && "$CARD_ID" =~ ^[0-9]+$ && "$WORLD_PORT" =~ ^[0-9]+$ && "$CARD_DESC_SPELL" =~ ^[0-9]+$ ]] \
  || die "REALM_ID, CARD_ID, WORLD_PORT and CARD_DESC_SPELL must be numbers"
[[ "$REALM_ID" != "$CARD_ID" ]] || die "CARD_ID must differ from REALM_ID"

sed -e "s#@REALM_ID@#$REALM_ID#g" -e "s#@REALM_NAME@#$REALM_NAME#g" \
    -e "s#@REALM_ADDRESS@#$REALM_ADDRESS#g" -e "s#@WORLD_PORT@#$WORLD_PORT#g" \
    -e "s#@CARD_ID@#$CARD_ID#g" -e "s#@CARD_DESC_SPELL@#$CARD_DESC_SPELL#g" \
    "$SERVER_DIR/sql/realmlist.sql.template" | bb_mysql --table --column-names "$DB_AUTH"

log "realmlist written. Restart the authserver (61-stop.sh && 60-start.sh) so the client sees it."
~~~~~~


### `server/scripts/60-start.sh`

~~~~~~bash
#!/usr/bin/env bash
# Start MySQL → authserver → worldserver, each in its own tmux session (consoles stay usable).
#   tmux attach -t bb-world   (detach: Ctrl-b d)
# The worldserver gets every realm.conf key as an AC_* environment variable.
source "$(dirname "$0")/common.sh"
need tmux; need mysql

for f in worldserver.conf authserver.conf modules/coa.conf; do
  [[ -f "$ETC_DIR/$f" ]] || die "missing $ETC_DIR/$f — run 40-configure.sh"
done
[[ -f "$DATA_DIR/dbc/Spell.dbc" ]] || die "DataDir has no dbc/Spell.dbc — run 30-extract-data.sh"
mkdir -p "$LOGS_DIR"

# --- MySQL ------------------------------------------------------------------------------
if ! bb_mysql -e "SELECT 1" >/dev/null 2>&1; then
  log "starting MySQL"
  if command -v systemctl >/dev/null && systemctl is-system-running >/dev/null 2>&1; then
    sudo systemctl start mysql; else sudo service mysql start; fi
  for _ in $(seq 1 30); do bb_mysql -e "SELECT 1" >/dev/null 2>&1 && break; sleep 1; done
  bb_mysql -e "SELECT 1" >/dev/null || die "MySQL is not reachable as $DB_USER"
fi

running() { pgrep -u "$(id -u)" -x "$1" >/dev/null; }
session() { tmux has-session -t "$1" 2>/dev/null; }

# --- authserver -------------------------------------------------------------------------
if running authserver; then
  log "authserver already running"
else
  session "$TMUX_AUTH" && tmux kill-session -t "$TMUX_AUTH"
  [[ -f "$LOGS_DIR/auth.out" ]] && mv -f "$LOGS_DIR/auth.out" "$LOGS_DIR/auth.out.prev"
  log "starting authserver (port $AUTH_PORT)"
  tmux new-session -d -s "$TMUX_AUTH" -c "$BIN_DIR" \
    "./authserver -c $(printf %q "$ETC_DIR/authserver.conf") 2>&1 | tee -a $(printf %q "$LOGS_DIR/auth.out")"
  tmux set-option -t "$TMUX_AUTH" remain-on-exit on >/dev/null
  sleep 2; running authserver || die "authserver exited — see $LOGS_DIR/auth.out"
fi

# --- worldserver ------------------------------------------------------------------------
if running worldserver; then
  log "worldserver already running — use 61-stop.sh first to apply config changes"
  exit 0
fi
session "$TMUX_WORLD" && tmux kill-session -t "$TMUX_WORLD"
[[ -f "$LOGS_DIR/world.out" ]] && mv -f "$LOGS_DIR/world.out" "$LOGS_DIR/world.out.prev"

envargs=""
while IFS= read -r pair; do envargs+=" $(printf %q "$pair")"; done < <(realm_env_pairs)
cmd="env$envargs ./worldserver -c $(printf %q "$ETC_DIR/worldserver.conf") 2>&1 | tee -a $(printf %q "$LOGS_DIR/world.out")"

log "starting worldserver (realm $REALM_ID '$REALM_NAME', port $WORLD_PORT) with:"
realm_env_pairs | sed 's/^/   /'
tmux new-session -d -s "$TMUX_WORLD" -x 200 -y 50 -c "$BIN_DIR" "$cmd"
tmux set-option -t "$TMUX_WORLD" remain-on-exit on >/dev/null

# First boot imports the world package and can take 5–30 minutes. Wait for readiness.
timeout_s="${BB_START_TIMEOUT:-2400}"; waited=0
while (( waited < timeout_s )); do
  if grep -q "World Initialized In" "$LOGS_DIR/world.out" 2>/dev/null; then
    log "$(grep -m1 'World Initialized In' "$LOGS_DIR/world.out" | sed 's/^.*WORLD: //')"
    log "now run: ./scripts/70-verify.sh"
    exit 0
  fi
  if ! running worldserver && (( waited > 5 )); then
    tail -n 40 "$LOGS_DIR/world.out" >&2 || true
    die "worldserver exited during startup — full log: $LOGS_DIR/world.out"
  fi
  sleep 5; waited=$((waited + 5))
  (( waited % 60 == 0 )) && log "still starting… ${waited}s ($(tail -n1 "$LOGS_DIR/world.out" 2>/dev/null | cut -c1-120))"
done
die "worldserver not ready after ${timeout_s}s — check: tmux attach -t $TMUX_WORLD"
~~~~~~


### `server/scripts/61-stop.sh`

~~~~~~bash
#!/usr/bin/env bash
# Graceful stop: "server shutdown 1" on the worldserver console (saves characters), then the authserver.
#   ./61-stop.sh            worldserver + authserver
#   ./61-stop.sh --world    worldserver only
#   ./61-stop.sh --force    after the graceful attempt times out, kill (UNSAVED progress is lost)
source "$(dirname "$0")/common.sh"
need tmux

world_only=0; force=0
for a in "$@"; do case "$a" in --world) world_only=1;; --force) force=1;; esac; done
running() { pgrep -u "$(id -u)" -x "$1" >/dev/null; }

if running worldserver; then
  tmux has-session -t "$TMUX_WORLD" 2>/dev/null || die "worldserver runs outside tmux session $TMUX_WORLD — stop it from its own console"
  log "worldserver: server shutdown 1"
  tmux send-keys -t "$TMUX_WORLD" "server shutdown 1" Enter
  for _ in $(seq 1 120); do running worldserver || break; sleep 1; done
  if running worldserver; then
    if (( force )); then warn "graceful shutdown timed out — killing worldserver"; pkill -u "$(id -u)" -x worldserver || true
    else die "worldserver still running after 120 s — check 'tmux attach -t $TMUX_WORLD', or re-run with --force"; fi
  fi
  log "worldserver stopped"
else
  log "worldserver not running"
fi
tmux kill-session -t "$TMUX_WORLD" 2>/dev/null || true

if (( ! world_only )); then
  if running authserver; then
    tmux send-keys -t "$TMUX_AUTH" C-c 2>/dev/null || true
    for _ in $(seq 1 15); do running authserver || break; sleep 1; done
    running authserver && pkill -u "$(id -u)" -x authserver || true   # stateless: safe to kill
    log "authserver stopped"
  fi
  tmux kill-session -t "$TMUX_AUTH" 2>/dev/null || true
fi
~~~~~~


### `server/scripts/65-account.sh`

~~~~~~bash
#!/usr/bin/env bash
# Create a game account through the running worldserver console.
#   ./65-account.sh <name> <password> [gmlevel 0-3]
# The worldserver hashes the password (SRP6) itself, so accounts are never written by hand-made SQL.
# Note: the command passes through the tmux console and lands in world.out. Use a throwaway
# password, or change it in game afterwards with ".account password".
source "$(dirname "$0")/common.sh"
need tmux

[[ $# -ge 2 ]] || die "usage: $0 <name> <password> [gmlevel]"
name="$1"; pass="$2"; gm="${3:-0}"
[[ "$name" =~ ^[A-Za-z0-9]{3,16}$ ]] || die "account name: 3–16 letters/digits"
[[ "$pass" != *" "* && ${#pass} -le 16 ]] || die "password: no spaces, max 16 characters"
[[ "$gm" =~ ^[0-3]$ ]] || die "gmlevel must be 0–3"
pgrep -u "$(id -u)" -x worldserver >/dev/null || die "worldserver not running — 60-start.sh"

tmux send-keys -t "$TMUX_WORLD" "account create $name $pass" Enter
sleep 2
if (( gm > 0 )); then tmux send-keys -t "$TMUX_WORLD" "account set gmlevel $name $gm -1" Enter; sleep 1; fi
up="$(printf '%s' "$name" | tr '[:lower:]' '[:upper:]')"
id="$(bb_mysql -e "SELECT id FROM account WHERE username='$up'" "$DB_AUTH")"
[[ -n "$id" ]] || die "account not found after creation — read: tmux attach -t $TMUX_WORLD"
log "account $up (id $id) ready${gm:+, gmlevel $gm}"
~~~~~~


### `server/scripts/70-verify.sh`

~~~~~~bash
#!/usr/bin/env bash
# Server verification for the CURRENT run. Ends with "VERIFY: PASSED" or "VERIFY: FAILED (n)".
# Proves loading/config only. In-game acceptance is separate (docs/feature-inventory.md).
source "$(dirname "$0")/common.sh"

fails=0; warns=0
pass() { printf '  %sPASS%s  %s\n' "$c_grn" "$c_off" "$*"; }
fail() { printf '  %sFAIL%s  %s\n' "$c_red" "$c_off" "$*"; fails=$((fails + 1)); }
note() { printf '  %sWARN%s  %s\n' "$c_yel" "$c_off" "$*"; warns=$((warns + 1)); }
check() { local msg="$1"; shift; if "$@" >/dev/null 2>&1; then pass "$msg"; else fail "$msg"; fi; }

wlog="$LOGS_DIR/world.out"
running() { pgrep -u "$(id -u)" -x "$1" >/dev/null; }
listening() { ss -ltn 2>/dev/null | awk '{print $4}' | grep -Eq "[:.]$1\$"; }
q() { bb_mysql -e "$1" "${2:-$DB_AUTH}" 2>/dev/null || true; }

echo "== processes & ports"
check "authserver running"                running authserver
check "worldserver running"               running worldserver
check "authserver listening on $AUTH_PORT"  listening "$AUTH_PORT"
check "worldserver listening on $WORLD_PORT" listening "$WORLD_PORT"

echo "== worldserver log ($wlog)"
if [[ -f "$wlog" ]]; then
  check "World Initialized" grep -q "World Initialized In" "$wlog"
  while IFS=$'\t' read -r key _; do
    var="$(key_to_env "$key")"
    check "env override $key ← $var" grep -qF "Found config value '$key' from environment variable '$var'" "$wlog"
  done < <(read_kv_file "$CONF_DIR/realm.conf")
  if grep -q "Warcraft Reborn class spells are unavailable" "$wlog"; then
    fail "Warcraft Reborn class spells did not load (DataDir/dbc is not the Ascension DBC set)"
  else
    pass "no 'Warcraft Reborn class spells are unavailable' error"
  fi
  if grep -Eq "FATAL ERROR|Missing property" "$wlog"; then fail "config FATAL/missing-property lines present"; else pass "no missing config properties"; fi
  errs="$(grep -c -E '\bERROR\b|\[ERROR\]' "$wlog" || true)"
  (( errs == 0 )) && pass "0 ERROR lines" || note "$errs ERROR lines — compare with the last known-good run (world.out.prev)"
else
  fail "no world.out — was the worldserver started with 60-start.sh?"
fi

echo "== configuration"
check "modules/coa.conf: CoA.Enable = 1"   grep -Eq '^CoA\.Enable *= *1' "$ETC_DIR/modules/coa.conf"
check "worldserver.conf: RealmID = $REALM_ID" grep -Eq "^RealmID *= *$REALM_ID\$" "$ETC_DIR/worldserver.conf"
check "worldserver.conf: SourceDirectory set" grep -Eq '^SourceDirectory *= *"/' "$ETC_DIR/worldserver.conf"
check "worldserver.conf: Logger.coa enabled"  grep -Eq '^Logger\.coa *= *4' "$ETC_DIR/worldserver.conf"
if grep -Eq '^[[:space:]]*CoA\.' "$ETC_DIR/worldserver.conf"; then fail "CoA.* keys in worldserver.conf (ignored there)"; else pass "no CoA.* keys in worldserver.conf"; fi
check "DataDir/dbc/Spell.dbc present"       test -f "$DATA_DIR/dbc/Spell.dbc"
for d in maps vmaps mmaps; do check "DataDir/$d populated" test -n "$(ls -A "$DATA_DIR/$d" 2>/dev/null)"; done

echo "== databases"
check "MySQL reachable as $DB_USER" bb_mysql -e "SELECT 1"
wt="$(q "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$DB_WORLD'")"
[[ "${wt:-0}" -gt 100 ]] && pass "world DB has $wt tables" || fail "world DB has ${wt:-0} tables (import incomplete?)"
row="$(q "SELECT CONCAT_WS('|', name, port, gamebuild, flag) FROM realmlist WHERE id=$REALM_ID")"
IFS='|' read -r r_name r_port r_build r_flag <<<"$row"
[[ "$r_name" == "$REALM_NAME" ]] && pass "realmlist[$REALM_ID] name = '$REALM_NAME'" || fail "realmlist[$REALM_ID] name = '${r_name:-<none>}'"
[[ "$r_port" == "$WORLD_PORT" ]] && pass "realmlist port = $WORLD_PORT" || fail "realmlist port = '${r_port:-<none>}'"
[[ "$r_build" == "12340" ]] && pass "realmlist gamebuild = 12340" || fail "realmlist gamebuild = '${r_build:-<none>}' (black screen at realm select)"
if [[ -n "$r_flag" ]] && (( (r_flag & 2) == 0 )); then pass "realm is online (flag $r_flag)"
else note "realm flag ${r_flag:-?} has OFFLINE bit — normal for up to UpdateUptimeInterval (1 min) after an authserver start"; fi
card="$(q "SELECT name FROM realmlist WHERE id=$CARD_ID")"
[[ "$card" == "$REALM_NAME!0!12!"* ]] && pass "realm card: $card" || fail "realm card id $CARD_ID = '${card:-<none>}' (must start with '$REALM_NAME!0!12!')"
cflag="$(q "SELECT flag FROM realmlist WHERE id=$CARD_ID")"
[[ -n "$cflag" ]] && (( (cflag & 2) == 2 )) && pass "card row stays offline (flag $cflag)" || fail "card row must keep flag bit 2"
clen="$(q "SELECT CHARACTER_MAXIMUM_LENGTH FROM information_schema.columns WHERE table_schema='$DB_AUTH' AND table_name='realmlist' AND column_name='name'")"
[[ "${clen:-0}" -ge 100 ]] && pass "realmlist.name is varchar($clen)" || fail "realmlist.name is varchar(${clen:-?}) — needs 100 (55-realmlist.sh)"

echo
if (( fails == 0 )); then printf '%sVERIFY: PASSED%s (%d warnings)\n' "$c_grn" "$c_off" "$warns"; exit 0
else printf '%sVERIFY: FAILED (%d)%s (%d warnings)\n' "$c_red" "$fails" "$c_off" "$warns"; exit 1; fi
~~~~~~


### `server/scripts/80-backup.sh`

~~~~~~bash
#!/usr/bin/env bash
# Consistent mysqldump of the realm databases → server/run/backups/<timestamp>-<db>.sql.gz
#   ./80-backup.sh            auth + characters   (the irreplaceable data; daily)
#   ./80-backup.sh all        auth + characters + world
#   ./80-backup.sh world|auth|characters
# Keeps the newest BB_BACKUP_KEEP (default 14) dumps per database.
source "$(dirname "$0")/common.sh"
need mysqldump

case "${1:-default}" in
  default)    dbs=("$DB_AUTH" "$DB_CHARS") ;;
  all)        dbs=("$DB_AUTH" "$DB_CHARS" "$DB_WORLD") ;;
  auth)       dbs=("$DB_AUTH") ;;
  characters) dbs=("$DB_CHARS") ;;
  world)      dbs=("$DB_WORLD") ;;
  *) die "usage: $0 [all|auth|characters|world]" ;;
esac

mkdir -p "$BACKUP_DIR"; chmod 700 "$BACKUP_DIR"
ts="$(date +%Y%m%d-%H%M%S)"; keep="${BB_BACKUP_KEEP:-14}"
for db in "${dbs[@]}"; do
  out="$BACKUP_DIR/$ts-$db.sql.gz"
  log "dumping $db → $out"
  MYSQL_PWD="$DB_PASS" mysqldump -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" \
    --single-transaction --routines --triggers --events --hex-blob --no-tablespaces "$db" | gzip -6 > "$out"
  [[ "${PIPESTATUS[0]}" == "0" ]] || { rm -f "$out"; die "mysqldump $db failed"; }
  gzip -t "$out" || die "$out is corrupt"
  # retention
  ls -1t "$BACKUP_DIR"/*-"$db".sql.gz 2>/dev/null | tail -n +"$((keep + 1))" | xargs -r rm -f
done
log "backups:"; ls -lh "$BACKUP_DIR" | tail -n +2 | sed 's/^/   /'
cat <<EOF
Restore one (worldserver stopped first):
  gunzip -c <file>.sql.gz | MYSQL_PWD=… mysql -h$DB_HOST -P$DB_PORT -u$DB_USER <db>
EOF
~~~~~~


### `server/scripts/common.sh`

~~~~~~bash
#!/usr/bin/env bash
# Shared helpers for every server script. Source it; don't run it.
set -euo pipefail

SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVER_DIR="$(cd "$SCRIPTS_DIR/.." && pwd)"
REPO_ROOT="$(cd "$SERVER_DIR/.." && pwd)"
ENV_FILE="${BB_ENV_FILE:-$SERVER_DIR/bronzebeard.env}"

c_red=$'\e[31m'; c_grn=$'\e[32m'; c_yel=$'\e[33m'; c_off=$'\e[0m'
log()  { printf '%s[bb]%s %s\n' "$c_grn" "$c_off" "$*"; }
warn() { printf '%s[bb] WARN:%s %s\n' "$c_yel" "$c_off" "$*" >&2; }
die()  { printf '%s[bb] ERROR:%s %s\n' "$c_red" "$c_off" "$*" >&2; exit 1; }

if [[ ! -f "$ENV_FILE" ]]; then
  die "missing $ENV_FILE — run: cp $SERVER_DIR/bronzebeard.env.example $ENV_FILE  (then edit it)"
fi
# shellcheck source=/dev/null
source "$ENV_FILE"

SRC_DIR="${SRC_DIR:-$REPO_ROOT/core/azerothcore-wotlk-coa}"
BUILD_DIR="${BUILD_DIR:-$SERVER_DIR/build}"
INSTALL_DIR="${INSTALL_DIR:-$SERVER_DIR/install}"
RUN_DIR="${RUN_DIR:-$SERVER_DIR/run}"
DATA_DIR="$RUN_DIR/data"
LOGS_DIR="$RUN_DIR/logs"
BACKUP_DIR="$RUN_DIR/backups"
ETC_DIR="$INSTALL_DIR/etc"
BIN_DIR="$INSTALL_DIR/bin"
CONF_DIR="$SERVER_DIR/conf"
JOBS="${JOBS:-$(nproc)}"

# Building on a Windows drive (/mnt/c, /mnt/d …) through WSL is 5-20x slower and breaks file permissions.
if [[ "$REPO_ROOT" == /mnt/* ]]; then
  for v in SRC_DIR BUILD_DIR INSTALL_DIR RUN_DIR; do
    [[ "${!v}" == /mnt/* ]] && die "$v=${!v} is on a Windows drive. Set $v under \$HOME (e.g. \$HOME/bb-runtime/...) in bronzebeard.env"
  done
fi

TMUX_AUTH="bb-auth"
TMUX_WORLD="bb-world"

case "${DB_PASS:-}${DB_USER:-}" in *[\;\"\'\ ]*) die "DB_USER/DB_PASS may not contain ; quotes or spaces (they go into AzerothCore's \"host;port;user;pass;db\" strings)";; esac
[[ "${DB_PASS:-}" == "change-me-now" ]] && warn "DB_PASS is still the example value — change it in $ENV_FILE"

# mysql with the server user; the password goes through the environment, not argv.
bb_mysql() { MYSQL_PWD="$DB_PASS" mysql -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" --batch --skip-column-names "$@"; }

# AzerothCore's IniKeyToEnvVarKey (src/common/Configuration/Config.cpp), reimplemented:
#   CoA.ClassModel -> AC_CO_A_CLASS_MODEL ; CoA.MapClass10ToWarrior -> AC_CO_A_MAP_CLASS_10_TO_WARRIOR
key_to_env() {
  local k
  k="$(printf '%s' "$1" | sed -E \
      -e 's/([^A-Z])([A-Z])/\1_\2/g' \
      -e 's/([^0-9])([0-9])/\1_\2/g' \
      -e 's/([0-9])([^0-9])/\1_\2/g' \
      -e 's/[. -]/_/g' \
      -e 's/_+/_/g' | tr '[:lower:]' '[:upper:]')"
  printf 'AC_%s' "$k"
}

# Trim whitespace and one pair of surrounding double quotes.
unquote() { local v="$1"; v="${v#"${v%%[![:space:]]*}"}"; v="${v%"${v##*[![:space:]]}"}"
  if [[ ${#v} -ge 2 && "$v" == \"*\" ]]; then v="${v:1:${#v}-2}"; fi; printf '%s' "$v"; }

# Read "Key = value" lines (comments with #, blank lines ignored) → prints "key<TAB>value".
read_kv_file() {
  local f="$1" line key val
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    [[ "$line" =~ ^[[:space:]]*(#|$) ]] && continue
    [[ "$line" != *=* ]] && continue
    key="$(unquote "${line%%=*}")"; val="${line#*=}"
    val="${val#"${val%%[![:space:]]*}"}"; val="${val%"${val##*[![:space:]]}"}"
    printf '%s\t%s\n' "$key" "$val"
  done < "$f"
}

# Set "Key = value" in an AzerothCore .conf: replaces the active (uncommented) line, or appends it.
conf_set() {
  local file="$1" key="$2" value="$3" tmp
  tmp="$(mktemp)"
  KEY="$key" VAL="$value" awk '
    BEGIN { k = ENVIRON["KEY"]; v = ENVIRON["VAL"]; done = 0 }
    {
      line = $0
      if (line !~ /^[ \t]*#/ && index(line, "=") > 0) {
        lhs = substr(line, 1, index(line, "=") - 1); gsub(/^[ \t]+|[ \t]+$/, "", lhs)
        if (lhs == k) { if (!done) print k " = " v; done = 1; next }
      }
      print line
    }
    END { if (!done) print k " = " v }' "$file" > "$tmp"
  cat "$tmp" > "$file"; rm -f "$tmp"
}

# Apply every "Key = value" of an overrides file to a .conf.
conf_apply_file() {
  local conf="$1" overrides="$2" key val
  [[ -f "$overrides" ]] || return 0
  while IFS=$'\t' read -r key val; do conf_set "$conf" "$key" "$val"; done < <(read_kv_file "$overrides")
}

# Build "VAR=value" pairs for every key of realm.conf (used by 60-start.sh).
realm_env_pairs() {
  local key val
  while IFS=$'\t' read -r key val; do printf '%s=%s\n' "$(key_to_env "$key")" "$(unquote "$val")"; done \
    < <(read_kv_file "$CONF_DIR/realm.conf")
}

need() { command -v "$1" >/dev/null 2>&1 || die "'$1' not found — run scripts/00-install-deps.sh"; }
~~~~~~


### `server/windows/backup-bronzebeard.bat`

~~~~~~bat
@echo off
REM Runs server/scripts/80-backup.sh inside WSL. Edit BB_DISTRO / BB_REPO if yours differ.
if "%BB_DISTRO%"=="" set BB_DISTRO=Ubuntu-24.04
if "%BB_REPO%"=="" set BB_REPO=~/bronzebeard
wsl -d %BB_DISTRO% -- bash -lc "cd %BB_REPO%/server && ./scripts/80-backup.sh %*"
if errorlevel 1 (echo. & echo [bb] backup FAILED - see output above & pause & exit /b 1)
~~~~~~


### `server/windows/start-bronzebeard.bat`

~~~~~~bat
@echo off
REM Runs server/scripts/60-start.sh inside WSL. Edit BB_DISTRO / BB_REPO if yours differ.
if "%BB_DISTRO%"=="" set BB_DISTRO=Ubuntu-24.04
if "%BB_REPO%"=="" set BB_REPO=~/bronzebeard
wsl -d %BB_DISTRO% -- bash -lc "cd %BB_REPO%/server && ./scripts/60-start.sh %*"
if errorlevel 1 (echo. & echo [bb] start FAILED - see output above & pause & exit /b 1)
~~~~~~


### `server/windows/stop-bronzebeard.bat`

~~~~~~bat
@echo off
REM Runs server/scripts/61-stop.sh inside WSL. Edit BB_DISTRO / BB_REPO if yours differ.
if "%BB_DISTRO%"=="" set BB_DISTRO=Ubuntu-24.04
if "%BB_REPO%"=="" set BB_REPO=~/bronzebeard
wsl -d %BB_DISTRO% -- bash -lc "cd %BB_REPO%/server && ./scripts/61-stop.sh %*"
if errorlevel 1 (echo. & echo [bb] stop FAILED - see output above & pause & exit /b 1)
~~~~~~


### `server/windows/verify-bronzebeard.bat`

~~~~~~bat
@echo off
REM Runs server/scripts/70-verify.sh inside WSL. Edit BB_DISTRO / BB_REPO if yours differ.
if "%BB_DISTRO%"=="" set BB_DISTRO=Ubuntu-24.04
if "%BB_REPO%"=="" set BB_REPO=~/bronzebeard
wsl -d %BB_DISTRO% -- bash -lc "cd %BB_REPO%/server && ./scripts/70-verify.sh %*"
if errorlevel 1 (echo. & echo [bb] verify FAILED - see output above & pause & exit /b 1)
~~~~~~


### `client/README.md`

~~~~~~markdown
# client/

PowerShell tooling for the Ascension 3.3.5a client (build 12340) on Windows. Run the scripts with
`powershell -ExecutionPolicy Bypass -File <script>`.

The client itself never enters this repo. It lives in:
- `D:\Bronzebeard\client` — the **pristine** snapshot (server data is extracted from this one)
- `D:\Bronzebeard\client-hd` — a copy with the Ultra-HD pack (`robocopy D:\Bronzebeard\client D:\Bronzebeard\client-hd /MIR`)

| Script | Does |
|---|---|
| `01-snapshot-client.ps1 -Source <existing client>` | freeze the pristine copy + `manifests/pristine-manifest.csv` |
| `02-configure-client.ps1 [-RealmAddress]` | realmlist.wtf for every locale; clears cached realm from Config.wtf |
| `03-verify-client.ps1 [-Mpqcli]` | `CLIENT VERIFY: PASSED`/`FAILED (n)` |
| `04-install-ultra-hd.ps1 -PackDir … [-Mpqcli] / -Restore` | reversible Ultra-HD install; refuses DBC overrides |
| `05-apply-ultra-cvars.ps1 [-Restore]` | merges `config/Config.ultra.wtf` |

The client has no official source any more (Ascension shut down on 2026-09-04). See `refs/client-facts.md`.
Always start `Ascension.exe` directly. Never use the old launcher with these folders.
~~~~~~


### `client/config/Config.ultra.wtf`

~~~~~~text
# Ultra CVars for the 3.3.5a engine, merged into WTF\Config.wtf by 05-apply-ultra-cvars.ps1.
# Conservative set of long-standing 3.3.5a CVars. Confirm each in game with /console <name>; lower
# farclip/groundEffect* if FPS suffers. The Ultra-HD pack's own dxvk.conf handles the renderer.
SET farclip "1277"
SET groundEffectDensity "256"
SET groundEffectDist "140"
SET terrainMipLevel "0"
SET textureFilteringMode "5"
SET extShadowQuality "4"
SET weatherDensity "3"
SET spellEffectLevel "2"
SET particleDensity "1"
SET environmentDetail "1.5"
~~~~~~


### `client/config/realmlist.wtf`

~~~~~~text
set realmlist 127.0.0.1
~~~~~~


### `client/scripts/01-snapshot-client.ps1`

~~~~~~powershell
<#
.SYNOPSIS
  Plan P2.2: freeze a PRISTINE copy of the Ascension client you already own, and hash it.

.DESCRIPTION
  Ascension shut down on 2026-09-04. The launcher no longer serves WoW content and must never be
  pointed at this folder again (it is repurposed and may "update" or wipe it).
  Source = your existing client (old rig, or C:\Program Files\Ascension Launcher\resources\client).
  Dest   = the frozen snapshot every later step uses (default D:\Bronzebeard\client).
  Writes  <repo>\client\manifests\pristine-manifest.csv  (path, size, SHA256).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\01-snapshot-client.ps1 -Source "C:\Program Files\Ascension Launcher\resources\client"
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory)] [string] $Source,
  [string] $Dest = "D:\Bronzebeard\client",
  [switch] $NoHash
)
$ErrorActionPreference = "Stop"
$manifestDir = Join-Path $PSScriptRoot "..\manifests"
New-Item -ItemType Directory -Force -Path $manifestDir | Out-Null

foreach ($f in @("Ascension.exe", "Extensions.dll", "Data")) {
  if (-not (Test-Path (Join-Path $Source $f))) { throw "Source is missing '$f' - is '$Source' an Ascension client folder?" }
}
if (Get-ChildItem (Join-Path $Source "Data") -Filter "Patch-ZZ*.MPQ" -ErrorAction SilentlyContinue) {
  Write-Warning "Source already contains Patch-ZZ*.MPQ (Ultra-HD pack). The snapshot will NOT be pristine. Remove them from the copy before extracting server data."
}
if (Get-Process -Name "Ascension","Wow","Ascension Launcher" -ErrorAction SilentlyContinue) { throw "Close the game and the launcher first." }

Write-Host "[bb] copying $Source -> $Dest (robocopy /MIR)"
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
robocopy $Source $Dest /MIR /COPY:DAT /DCOPY:DAT /R:1 /W:1 /NFL /NDL /NP /XD Cache Logs Errors | Out-Host
if ($LASTEXITCODE -ge 8) { throw "robocopy failed with exit code $LASTEXITCODE" }

$files = Get-ChildItem $Dest -Recurse -File | Where-Object { $_.FullName -notmatch '\\(WTF|Cache|Logs|Errors|Screenshots)\\' }
$total = ($files | Measure-Object Length -Sum).Sum
Write-Host ("[bb] {0} files, {1:N1} GB" -f $files.Count, ($total / 1GB))

$rows = foreach ($f in $files) {
  $rel = $f.FullName.Substring($Dest.Length).TrimStart('\')
  $hash = if ($NoHash) { "" } else { (Get-FileHash -Algorithm SHA256 -LiteralPath $f.FullName).Hash }
  [pscustomobject]@{ Path = $rel; Size = $f.Length; SHA256 = $hash }
}
$out = Join-Path $manifestDir "pristine-manifest.csv"
$rows | Sort-Object Path | Export-Csv -NoTypeInformation -Encoding UTF8 $out
$exe = (Get-Item (Join-Path $Dest "Ascension.exe")).VersionInfo
Write-Host "[bb] manifest: $out"
Write-Host "[bb] Ascension.exe version: $($exe.FileVersion) / product $($exe.ProductVersion)"
Write-Host "[bb] DONE. Next: 02-configure-client.ps1 -ClientDir '$Dest'"
~~~~~~


### `client/scripts/02-configure-client.ps1`

~~~~~~powershell
<#
.SYNOPSIS
  Plan P2.3: point the client at your Bronzebeard server (realmlist.wtf for every locale folder).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\02-configure-client.ps1 -ClientDir D:\Bronzebeard\client -RealmAddress 127.0.0.1
#>
[CmdletBinding()]
param(
  [string] $ClientDir = "D:\Bronzebeard\client",
  [string] $RealmAddress = "127.0.0.1"
)
$ErrorActionPreference = "Stop"
foreach ($f in @("Ascension.exe", "Extensions.dll")) {
  if (-not (Test-Path (Join-Path $ClientDir $f))) { throw "$f missing in $ClientDir. Extensions.dll is the Ascension client's own DLL and must sit beside Ascension.exe." }
}
$locales = Get-ChildItem (Join-Path $ClientDir "Data") -Directory | Where-Object { $_.Name -match '^[a-z]{2}[A-Z]{2}$' }
if (-not $locales) { throw "no locale folder (e.g. Data\enUS) in $ClientDir\Data" }
foreach ($l in $locales) {
  $wtf = Join-Path $l.FullName "realmlist.wtf"
  if (Test-Path $wtf) { Copy-Item $wtf "$wtf.bak" -Force }
  # ASCII, no BOM: the 3.3.5 client misreads a UTF-8 BOM.
  [IO.File]::WriteAllText($wtf, "set realmlist $RealmAddress`r`n", [Text.Encoding]::ASCII)
  Write-Host "[bb] $($l.Name)\realmlist.wtf -> set realmlist $RealmAddress"
}
# Make sure the client never tries a stale realm: WTF\Config.wtf may carry its own realmList line.
$cfg = Join-Path $ClientDir "WTF\Config.wtf"
if (Test-Path $cfg) {
  $lines = Get-Content $cfg | Where-Object { $_ -notmatch '^SET (realmList|realmName|portal) ' }
  Copy-Item $cfg "$cfg.bak" -Force
  [IO.File]::WriteAllLines($cfg, $lines, [Text.Encoding]::ASCII)
  Write-Host "[bb] removed cached realmList/realmName from WTF\Config.wtf (backup: Config.wtf.bak)"
}
Write-Host "[bb] DONE. Start the client with $ClientDir\Ascension.exe (never with the old launcher)."
~~~~~~


### `client/scripts/03-verify-client.ps1`

~~~~~~powershell
<#
.SYNOPSIS
  Client verification. Ends with "CLIENT VERIFY: PASSED" or "CLIENT VERIFY: FAILED (n)".

.DESCRIPTION
  - required files present (Ascension.exe, Extensions.dll, base MPQs)
  - realmlist.wtf points at -RealmAddress
  - pristine files unchanged vs manifests\pristine-manifest.csv (skips the allowed edits)
  - every added Patch-ZZ*.MPQ contains no DBFilesClient\ entries (needs -Mpqcli)
  - the authserver port answers
#>
[CmdletBinding()]
param(
  [string] $ClientDir = "D:\Bronzebeard\client",
  [string] $RealmAddress = "127.0.0.1",
  [int]    $AuthPort = 3724,
  [string] $Mpqcli = "",
  [switch] $SkipHashes
)
$ErrorActionPreference = "Stop"
$script:fails = 0
function Pass($m) { Write-Host "  PASS  $m" -ForegroundColor Green }
function Fail($m) { Write-Host "  FAIL  $m" -ForegroundColor Red; $script:fails++ }
function Warn($m) { Write-Host "  WARN  $m" -ForegroundColor Yellow }

Write-Host "== files"
foreach ($f in @("Ascension.exe", "Extensions.dll", "Data\common.MPQ", "Data\common-2.MPQ", "Data\expansion.MPQ", "Data\lichking.MPQ")) {
  if (Test-Path (Join-Path $ClientDir $f)) { Pass $f } else { Fail "$f missing" }
}
$exe = Join-Path $ClientDir "Ascension.exe"
if (Test-Path $exe) { Write-Host "  info  Ascension.exe $((Get-Item $exe).VersionInfo.FileVersion)" }

Write-Host "== realmlist"
$wtfs = Get-ChildItem (Join-Path $ClientDir "Data") -Recurse -Filter realmlist.wtf -ErrorAction SilentlyContinue
if (-not $wtfs) { Fail "no realmlist.wtf (run 02-configure-client.ps1)" }
foreach ($w in $wtfs) {
  $c = (Get-Content $w.FullName -Raw).Trim()
  if ($c -eq "set realmlist $RealmAddress") { Pass "$($w.Directory.Name)\realmlist.wtf = $c" } else { Fail "$($w.FullName) = '$c'" }
}

Write-Host "== pristine files"
$manifest = Join-Path $PSScriptRoot "..\manifests\pristine-manifest.csv"
if (-not (Test-Path $manifest)) { Warn "no manifest (run 01-snapshot-client.ps1)" }
else {
  $allowed = '^(Data\\[a-z]{2}[A-Z]{2}\\realmlist\.wtf(\.bak)?|WTF\\.*|Interface\\AddOns\\.*|_bb_hd_backup\\.*)$'
  $changed = 0; $missing = 0
  foreach ($r in Import-Csv $manifest) {
    if ($r.Path -match $allowed) { continue }
    $p = Join-Path $ClientDir $r.Path
    if (-not (Test-Path -LiteralPath $p)) { $missing++; if ($missing -le 10) { Warn "missing: $($r.Path)" }; continue }
    $fi = Get-Item -LiteralPath $p
    if ($fi.Length -ne [int64]$r.Size) { $changed++; if ($changed -le 10) { Warn "size changed: $($r.Path)" }; continue }
    if (-not $SkipHashes -and $r.SHA256 -and $r.Path -match '\.(exe|dll)$') {
      if ((Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash -ne $r.SHA256) { $changed++; Warn "hash changed: $($r.Path)" }
    }
  }
  $hd = Test-Path (Join-Path $ClientDir "_bb_hd_backup")
  if ($changed -eq 0 -and $missing -eq 0) { Pass "all pristine files unchanged" }
  elseif ($hd) { Warn "$changed changed / $missing missing - expected only if the Ultra-HD profile is installed (it is)" }
  else { Fail "$changed changed / $missing missing files and no HD install record - the client is not pristine" }
}

Write-Host "== add-on archives (no DBC overrides allowed)"
$zz = Get-ChildItem (Join-Path $ClientDir "Data") -Filter "Patch-ZZ*.MPQ" -ErrorAction SilentlyContinue
if (-not $zz) { Pass "no Patch-ZZ*.MPQ (pristine profile)" }
elseif (-not $Mpqcli) { Warn "$($zz.Count) Patch-ZZ*.MPQ present; pass -Mpqcli <path\mpqcli.exe> to check them for DBFilesClient entries" }
else {
  foreach ($m in $zz) {
    $dbc = & $Mpqcli list $m.FullName 2>$null | Where-Object { $_ -match '^DBFilesClient\\' }
    if ($dbc) { Fail "$($m.Name) overrides $(@($dbc).Count) DBC files (e.g. $(@($dbc)[0])) - remove it" } else { Pass "$($m.Name): no DBFilesClient entries" }
  }
}

Write-Host "== server reachability"
try {
  $t = New-Object Net.Sockets.TcpClient
  $iar = $t.BeginConnect($RealmAddress, $AuthPort, $null, $null)
  if ($iar.AsyncWaitHandle.WaitOne(3000) -and $t.Connected) { Pass "authserver $RealmAddress`:$AuthPort answers" } else { Fail "authserver $RealmAddress`:$AuthPort not reachable (server started? WSL port forwarding?)" }
  $t.Close()
} catch { Fail "authserver $RealmAddress`:$AuthPort : $($_.Exception.Message)" }

Write-Host ""
if ($script:fails -eq 0) { Write-Host "CLIENT VERIFY: PASSED" -ForegroundColor Green; exit 0 }
else { Write-Host "CLIENT VERIFY: FAILED ($script:fails)" -ForegroundColor Red; exit 1 }
~~~~~~


### `client/scripts/04-install-ultra-hd.ps1`

~~~~~~powershell
<#
.SYNOPSIS
  Plan P13.2: install (or roll back) the "Ascension 3.3.5a - Bronzebeard Ultra-HD Mod Pack" v2.0 (Nexus Mods,
  World of Warcraft mod 886), reversibly.

.DESCRIPTION
  Do this ONLY after the server data has been extracted (plan P5) and the pristine client has
  logged in once (plan P8): map_extractor reads every patch*.MPQ, so HD archives must never reach the server.
  - Download parts 1 and 2 yourself from Nexus Mods (needs an account), extract both into ONE folder = -PackDir.
    That folder should hold Data\Patch-ZZ*.MPQ (and possibly dxvk files, dxvk.conf, Interface\...).
  - v2.0 expects Ascension's own HD archive (Patch-6.MPQ) to be present; older notes said to remove
    Patch-5/6. Default: keep them. -RemoveAscensionHd moves them into the backup instead.
  - Every file that would be overwritten is backed up to <ClientDir>\_bb_hd_backup\<timestamp>\ with
    a list of the newly added files, so -Restore puts the client back exactly.
  - With -Mpqcli, every incoming MPQ is listed first and REFUSED if it contains DBFilesClient\ entries
    (the client must keep the server's DBC set; see refs/coa-repo-facts.md).

.EXAMPLE
  .\04-install-ultra-hd.ps1 -ClientDir D:\Bronzebeard\client-hd -PackDir D:\Downloads\BB-UltraHD-v2 -Mpqcli C:\tools\mpqcli.exe
  .\04-install-ultra-hd.ps1 -ClientDir D:\Bronzebeard\client-hd -Restore
#>
[CmdletBinding(DefaultParameterSetName = "Install")]
param(
  [string] $ClientDir = "D:\Bronzebeard\client-hd",
  [Parameter(ParameterSetName = "Install", Mandatory)] [string] $PackDir,
  [Parameter(ParameterSetName = "Install")] [string] $Mpqcli = "",
  [Parameter(ParameterSetName = "Install")] [switch] $RemoveAscensionHd,
  [Parameter(ParameterSetName = "Install")] [switch] $AllowDbc,
  [Parameter(ParameterSetName = "Restore", Mandatory)] [switch] $Restore
)
$ErrorActionPreference = "Stop"
if (Get-Process -Name "Ascension","Wow" -ErrorAction SilentlyContinue) { throw "Close the game first." }
if (-not (Test-Path (Join-Path $ClientDir "Ascension.exe"))) { throw "$ClientDir is not a client folder" }
$backupRoot = Join-Path $ClientDir "_bb_hd_backup"

if ($Restore) {
  $last = Get-ChildItem $backupRoot -Directory -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 1
  if (-not $last) { throw "no HD install record in $backupRoot" }
  $added = Join-Path $last.FullName "added-files.txt"
  if (Test-Path $added) { Get-Content $added | ForEach-Object { $p = Join-Path $ClientDir $_; if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Force } } }
  $files = Join-Path $last.FullName "files"
  if (Test-Path $files) { robocopy $files $ClientDir /E /COPY:DAT /R:1 /W:1 /NFL /NDL /NP | Out-Null; if ($LASTEXITCODE -ge 8) { throw "restore copy failed" } }
  Remove-Item -Recurse -Force $last.FullName
  if (-not (Get-ChildItem $backupRoot -ErrorAction SilentlyContinue)) { Remove-Item -Force $backupRoot }
  Write-Host "[bb] restored the client from $($last.Name). Run 03-verify-client.ps1."
  exit 0
}

if (-not (Test-Path $PackDir)) { throw "PackDir $PackDir not found" }
# Accept either <pack>\Data\... or a flat folder of MPQs (then they go into Data\).
$packRoot = $PackDir
if (-not (Test-Path (Join-Path $PackDir "Data")) -and (Get-ChildItem $PackDir -Filter *.MPQ)) {
  Write-Host "[bb] pack has MPQs at top level - they will be placed in Data\"
  $flat = $true
} else { $flat = $false }

$incomingMpq = if ($flat) { Get-ChildItem $PackDir -Filter *.MPQ } else { Get-ChildItem (Join-Path $PackDir "Data") -Filter *.MPQ -ErrorAction SilentlyContinue }
if ($Mpqcli) {
  foreach ($m in $incomingMpq) {
    $dbc = & $Mpqcli list $m.FullName 2>$null | Where-Object { $_ -match '^DBFilesClient\\' }
    if ($dbc -and -not $AllowDbc) { throw "$($m.Name) contains $(@($dbc).Count) DBFilesClient entries - refusing (would desync client and server DBCs)." }
    Write-Host "[bb] $($m.Name): $(if ($dbc) { 'HAS DBC entries (allowed by -AllowDbc)' } else { 'no DBC entries' })"
  }
} else { Write-Warning "No -Mpqcli: incoming MPQs were NOT checked for DBC overrides. Check them before playing on the server." }

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$bk = Join-Path $backupRoot $stamp; $bkFiles = Join-Path $bk "files"
New-Item -ItemType Directory -Force -Path $bkFiles | Out-Null
$addedList = New-Object System.Collections.Generic.List[string]

foreach ($src in Get-ChildItem $PackDir -Recurse -File) {
  $rel = $src.FullName.Substring($PackDir.Length).TrimStart('\')
  if ($flat -and $src.Extension -ieq ".MPQ") { $rel = "Data\" + $src.Name }
  if ($rel -match '^(readme|.*\.txt$|.*\.url$)') { continue }
  $dst = Join-Path $ClientDir $rel
  if (Test-Path -LiteralPath $dst) {
    $b = Join-Path $bkFiles $rel; New-Item -ItemType Directory -Force -Path (Split-Path $b) | Out-Null
    Copy-Item -LiteralPath $dst $b -Force
  } else { $addedList.Add($rel) }
  New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
  Copy-Item -LiteralPath $src.FullName $dst -Force
}
if ($RemoveAscensionHd) {
  foreach ($n in @("Patch-5.MPQ", "Patch-6.MPQ")) {
    $p = Join-Path $ClientDir "Data\$n"
    if (Test-Path $p) { $b = Join-Path $bkFiles "Data\$n"; New-Item -ItemType Directory -Force -Path (Split-Path $b) | Out-Null; Move-Item $p $b -Force; Write-Host "[bb] moved $n into the backup" }
  }
}
$addedList | Set-Content (Join-Path $bk "added-files.txt")
@{ installed = $stamp; pack = $PackDir; removedAscensionHd = [bool]$RemoveAscensionHd; added = $addedList.Count } |
  ConvertTo-Json | Set-Content (Join-Path $bk "install.json")
Write-Host "[bb] Ultra-HD installed: $($addedList.Count) new files, overwritten files backed up in $bk"
Write-Host "[bb] Optional: ReShade 6.6.1 (with add-on support) -> target Ascension.exe -> Vulkan if DXVK is used, else DirectX 9."
Write-Host "[bb] Roll back any time: .\04-install-ultra-hd.ps1 -ClientDir '$ClientDir' -Restore"
~~~~~~


### `client/scripts/05-apply-ultra-cvars.ps1`

~~~~~~powershell
<#
.SYNOPSIS
  Plan P13.3: merge client\config\Config.ultra.wtf into <ClientDir>\WTF\Config.wtf (backup first).
  -Restore puts the previous Config.wtf back.
#>
[CmdletBinding()]
param([string] $ClientDir = "D:\Bronzebeard\client-hd", [switch] $Restore)
$ErrorActionPreference = "Stop"
$cfg = Join-Path $ClientDir "WTF\Config.wtf"
$bak = "$cfg.pre-ultra"
if ($Restore) { if (-not (Test-Path $bak)) { throw "no $bak" }; Copy-Item $bak $cfg -Force; Write-Host "[bb] restored $cfg"; exit 0 }
New-Item -ItemType Directory -Force -Path (Split-Path $cfg) | Out-Null
if ((Test-Path $cfg) -and -not (Test-Path $bak)) { Copy-Item $cfg $bak }
$lines = if (Test-Path $cfg) { [System.Collections.Generic.List[string]](Get-Content $cfg) } else { New-Object System.Collections.Generic.List[string] }
$ultra = Get-Content (Join-Path $PSScriptRoot "..\config\Config.ultra.wtf") | Where-Object { $_ -match '^SET \S+ ".*"$' }
foreach ($u in $ultra) {
  $name = ($u -split ' ')[1]
  $i = $lines.FindIndex({ param($l) $l -match "^SET $([regex]::Escape($name)) " })
  if ($i -ge 0) { $lines[$i] = $u } else { $lines.Add($u) }
}
[IO.File]::WriteAllLines($cfg, $lines, [Text.Encoding]::ASCII)
Write-Host "[bb] applied $($ultra.Count) CVars to $cfg (backup: $bak). Check in game with /console <name>."
~~~~~~


### `docs/BLOCKERS.md`

~~~~~~markdown
# Blockers

Format: `## B-NNN title` · opened date · phase/step · what is blocked · why · what was tried · workaround in place · what unblocks it · closed date.
Never stop the whole run for a blocker: record it here, mark the step `[!]` in PLAN.md, and continue with the next independent step.
~~~~~~


### `docs/DECISIONS.md`

~~~~~~markdown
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
~~~~~~


### `docs/HUMAN_GATES.md`

~~~~~~markdown
# Human gates — the only things an AI agent cannot do alone

The agent batches these and keeps working on everything else. The human does them in one sitting, then
ticks the box and fills the "Answer" line. The agent checks this file at the start of every session.

- [ ] **H1 — The client (required).** Register at https://coa-development.org/ (captcha), download and install their launcher,
      let it download the full client. Write the launcher install path and the client folder (it contains Ascension.exe +
      Extensions.dll + Data\). Fallback: a client folder/archive from the old test rig. Answer: launcher `______` client `______`
- [ ] **H2 — Old rig DataDir (optional, saves hours).** WSL path of the rig's DataDir (dbc/ maps/ vmaps/ mmaps/), if it
      still exists. Answer: `__________`
- [ ] **H3 — Passwords.** Put real values for DB_PASS in `server/bronzebeard.env` (the agent never invents secrets
      that you'd need to remember). Answer: done / not done
- [ ] **H4 — Ultra-HD pack download.** Log in to Nexus Mods, download parts 1 + 2 of "Ascension 3.3.5a – Bronzebeard
      Ultra-HD Mod Pack" (WoW mod 886), extract both into one folder. Answer: folder `__________`
- [ ] **H5 — In-game acceptance session** (only for rows the agent could not auto-verify). Follow
      `docs/feature-inventory.md` rows marked `NEEDS-HUMAN`, save screenshots to `docs/evidence/`.
- [ ] **H6 — Irreversible decisions** the agent prepared but did not execute (listed below by the agent).
- [ ] **H7 — IDA Pro licence (optional).** IDA Pro 8.3+ with idalib, for ida-pro-mcp. If you don't have it, answer "no" and the
      agent uses Ghidra + a Ghidra MCP bridge, or skips P9.3. Answer: `__________`
~~~~~~


### `docs/PROGRESS.md`

~~~~~~markdown
# Progress log (append-only, newest last)

Format: `YYYY-MM-DD HH:MM | phase.step | what was done | evidence (path) | result`
~~~~~~


### `docs/feature-inventory.md`

~~~~~~markdown
# Bronzebeard feature inventory — the definition of "fully restored"

Every live Bronzebeard system and map, the code that should own it, how to prove it, and its status.
**Status values:** `UNTESTED` → `LOADS` (server-side present, no errors) → `AUTO-VERIFIED` (a scripted or gameplay-harness
check passed) → `VERIFIED` (in-game acceptance with the client) | `NEEDS-HUMAN` (server-side proven; on-screen check queued in HUMAN_GATES H5) | `MISSING` (no owner found) | `PARTIAL` | `N/A-BB` (did not exist on Bronzebeard).
**Evidence** = log excerpt path, `verify_all` report path, SQL output, or screenshot file in `docs/evidence/`.
Owners are relative to `core/azerothcore-wotlk-coa/`. "UNVERIFIED owner" means the owner is a best guess from file names; confirm it by reading the code.

## A. Realm & character

| ID | Feature (live behaviour → source) | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| A01 | Realm card "Bronzebeard - Warcraft Reborn", mode 12, art "Bronzebeard" (rig guide §2.4) | auth `realmlist` rows (server/sql) | 70-verify card checks; client screenshot of realm select | UNTESTED | |
| A02 | Only the original 9 classes at creation; no CoA 21-class picker (features.ascension.gg) | `CoA.ClassModel=wcr` → `src/server/coa/AscensionFreepick.cpp` | env line in log; create one of each class | UNTESTED | |
| A03 | Reborn class spells/tooltips (stock ID + 1,100,000) loaded from client DBCs | `src/server/coa/AscensionWarcraftReborn*.cpp` | no "class spells are unavailable" line; `coa-dbc-viewer record --id 1101454`; learn a spell, check its ID | UNTESTED | |
| A04 | New race/class combos: Undead Paladin, Undead Hunter, Troll Warlock, Gnome Priest (+ others) (ascension.gg news 497) | UNVERIFIED owner: DBC `ChrRaces/CharBaseInfo`, `playercreateinfo*` world tables, WCR rules | SQL: `playercreateinfo` rows for each combo; create each combo | UNTESTED | |
| A05 | WotLK talent trees from level 10, plus new talents (e.g. melee Survival Hunter) | `AscensionWarcraftReborn<Class>.cpp`, Talent.dbc | gameplay harness: talent learn scenarios; talent UI check | UNTESTED | |
| A06 | All class skills trainable at the class trainer; class quests repurposed (news 497) | `AscensionWarcraftReborn.cpp` (`FromTrainer`), `mod-spellbook` | trainer list for each class at levels 10/20/40/60 | UNTESTED | |
| A07 | "Essential spells unlocked while leveling" (features page) | WCR rules | level-up learn events in harness | UNTESTED | |
| A08 | Death Knight not creatable on Bronzebeard (9 classes only) | creation rules (`StockClass` includes 6) | attempt to create a DK must fail/hidden | UNTESTED | |
| A09 | XP: ×1.5 vanilla rate (alpha), optional ×1 (features page); "Aura of Experience" event (news 527) | `Rate.XP.*` in worldserver.conf, `mod-dynamic-xp` | compute XP for a fixed kill/quest vs the ×1 baseline | UNTESTED | |
| A10 | Progressive Vanilla → TBC → WotLK (level cap 60 first) | UNVERIFIED owner: `MaxPlayerLevel`, `Expansion`, content gating | decide the target phase (record in docs/DECISIONS.md), check cap | UNTESTED | |
| A11 | Prestige Mode (reset to 1 at cap; WCR spec stays locked) | `modules/mod-coa-prestige` (WCR section) | harness/prestige scenario; Chromie gossip | UNTESTED | |

## B. Power systems

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| B01 | Mystic Enchantments for the 9 classes: Legendary (1 active), Epic, Artifact (gold, **Bronzebeard-exclusive**), utility (fandom guide, features page) | `src/server/coa/AscensionMysticEnchant*.cpp` | apply one of each rarity; altar UI; proc scenarios in harness | UNTESTED | |
| B02 | Mystic scrolls, reforging, extraction into the collection | `AscensionMysticEnchant*.cpp`, `AscensionWarcraftRebornScrollShops.cpp` | reforge + extract flow; collection persists after relog | UNTESTED | |
| B03 | Mystic/Ancient Enchanting Altars + map markers | world SQL template 80148; `client/AncientEnchantingAltars` addon | `.go` to an altar; markers visible | UNTESTED | |
| B04 | Heirlooms | `AscensionHeirloomWeaponStore.cpp` | buy/equip, scaling | UNTESTED | |
| B05 | Item/quest scaling | `AscensionItemScaling*.cpp`, `AscensionQuestScaling.cpp` | scaled item stats at 2 levels | UNTESTED | |
| B06 | Level scaling / "adjustable difficulty" (Expanded Azeroth update) | `modules/mod-destiny-weaver` | Weaver menu toggle | UNTESTED | |

## C. Open world & creatures

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| C01 | Expanded Azeroth: new POIs, rares, custom quests (e.g. Goldshire) | world DB package `data/coa-world`, `docs/coa/npc-restoration.md` | `world_data.py audit` clean; visit 5 POIs | UNTESTED | |
| C02 | 1,800+ Worldforged items, ground pickups | `modules/mod-worldforged-pickups` (has Bronzebeard evidence), `mod-worldforged-upgrades` | pickup + upgrade flows | UNTESTED | |
| C03 | Creature RPG overhaul: stats match role, updated creature classes, block chance/value, vulnerabilities/resistances | `docs/coa/monster-linear-resistance.md`, `captured-item-stats.md` (UNVERIFIED owner) | compare 10 creatures' stats with the source rules | UNTESTED | |
| C04 | Creatures drop the gear they wear | `captured-item-stats.md` (UNVERIFIED owner) | kill a caster humanoid; loot table | UNTESTED | |
| C05 | Enhanced + custom world bosses; Heroic world bosses (e.g. Setis), Kaldros Depthbreaker | world DB | spawn present; kill loop in harness | UNTESTED | |

## D. Challenge modes

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| D01 | 50+ Hardcore Trials, accepted at level 1 from the Challenger; stackable | `modules/mod-coa-challenges` | trial list; accept/stack two | UNTESTED | |
| D02 | Hardcore Mode: 1 life; no AH/guild bank/realm bank/arena/BG/LFG/mail; hardcore-only trade/group | mod-coa-challenges (rules) | each restriction denied | UNTESTED | |
| D03 | Adventure Mode (raise world strength) | mod-coa-challenges (UNVERIFIED) | toggle | UNTESTED | |
| D04 | Trial Architect | UNVERIFIED owner | find; else MISSING | UNTESTED | |
| D05 | Raid Trials | mod-coa-challenges / mod-coa-raid-difficulty | trial activation in raid | UNTESTED | |

## E. Dungeons, raids, PvP

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| E01 | Mythic+ dungeons | `modules/mod-coa-mythic-plus` | keystone start | UNTESTED | |
| E02 | Ascended raids / raid difficulty; reimagined Onyxia; Molten Core; Zul'Gurub | `mod-coa-raid-difficulty`, `docs/coa/molten-core.md`, `zul-gurub.md` | instance enter + boss script loads | UNTESTED | |
| E03 | Vanilla dungeon difficulties | `docs/coa/vanilla-dungeon-difficulties.md` | difficulty selection | UNTESTED | |
| E04 | Hybrid Risk: PvE, PvP and opt-in High-Risk on one realm | `AscensionHighRisk*.cpp`, `HighRisk.*` keys | toggle; death → chest (HighRisk.Losses) | UNTESTED | |
| E05 | Cross-faction grouping, guilds, auction house, battlegrounds | `mod-cfbg` + core config (`AllowTwoSide.*`) | cross-faction invite/guild/AH/BG | UNTESTED | |
| E06 | Battlegrounds incl. Alterac Valley; arenas; War Games | core, `mod-war-games` | queue; War Games NPC 9990001 | UNTESTED | |
| E07 | Blood Bowl event | UNVERIFIED owner | find; else MISSING | UNTESTED | |

## F. Professions & economy

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| F01 | Crafting overhaul: upgrade kits (Refined/Superior/Masterwork), random affixes, buffed endgame crafting | `CoA.Crafting.MaxUpgradeSteps`, CoA crafting code | craft + upgrade one item | UNTESTED | |
| F02 | Woodcutting (732) + Woodworking (757), portable sawmill | `mod-woodworking`, `mod-portable-sawmill` | learn, gather, craft | UNTESTED | |
| F03 | Book of Artisans, Craftsman's Codex (+1 primary profession) | `mod-book-of-artisans`, `mod-craftsmans-codex` | use items | UNTESTED | |
| F04 | Recovery service (deleted/vendored items) | `mod-item-recovery` | delete → recover | UNTESTED | |
| F05 | Realm-wide bank, realm-wide achievements and reputations | UNVERIFIED owner (CoA account-wide collections) | alt sees bank/rep | UNTESTED | |

## G. Cosmetics & quality of life

| ID | Feature | Owner | Proof | Status | Evidence |
|---|---|---|---|---|---|
| G01 | Transmogrification + Vanity collection (needs an active realm type) | CoA collections, `CoA.RealmType` | collection lists items | UNTESTED | |
| G02 | Toggle: hide other players' custom transmogs/spell effects | client option (UNVERIFIED) | option present | UNTESTED | |
| G03 | Path to Ascension tutorial book | `mod-path-to-ascension` | opens | UNTESTED | |
| G04 | Portable mail/gadgets, Scrolls of Retreat, teleport action bar, Treasure Keeper, Hero's Call Board, Battle Horn, change potions, Titan scrolls | respective `mod-*` | use each once | UNTESTED | |
| G05 | Rotation assist (`/s .rotation`) | `CoA.RotationAssist.Enable` | works for 1 class | UNTESTED | |
| G06 | Manastorm | `mod-manastorm-endless`, `Ascension.Manastorm.Enable=0` | decide N/A-BB vs enabled (docs/DECISIONS.md) | UNTESTED | |

## M. Maps (all of them)

| ID | Map(s) | Proof | Status | Evidence |
|---|---|---|---|---|
| M01 | Eastern Kingdoms (0) + Kalimdor (1): every zone 1–60 incl. expanded-world areas | DataDir has maps/vmaps/mmaps for 0 and 1; `.tele` to each zone capital and 3 new POIs; no "map file missing" log lines | UNTESTED | |
| M02 | All vanilla dungeons + raids (MC, Onyxia, BWL, ZG, AQ20/40, Naxx 40 if present) | instance enter for each; mmaps present | UNTESTED | |
| M03 | Battleground maps (WSG 489, AB 529, AV 30) | queue/enter | UNTESTED | |
| M04 | Outland (530) / Northrend (571) — progression-gated | data present; gate behaves per A10 decision | UNTESTED | |
| M05 | Custom/Ascension-only maps from the client chain | list map IDs in Map.dbc absent from stock 3.3.5a (`coa-dbc-viewer search --table Map`); extract and enter each | UNTESTED | |
| M06 | Pathing: mmaps for every map in Map.dbc that has terrain | count `mmaps/*.mmap` vs `maps/*` IDs | UNTESTED | |

## Z. Client

| ID | Feature | Proof | Status | Evidence |
|---|---|---|---|---|
| Z01 | Pristine profile logs in, creates a character, enters the world | `03-verify-client.ps1` PASSED + screenshot | UNTESTED | |
| Z02 | Ultra-HD profile (pack v2.0, DXVK, optional ReShade, ultra CVars) runs, no DBC overrides | `03-verify-client.ps1 -Mpqcli` PASSED + screenshot | UNTESTED | |
~~~~~~


### `refs/REALM_SETUP_GUIDE.txt`

~~~~~~text
=====================================================================
  REALM SETUP GUIDE -- the four realm types on azerothcore-wotlk-coa
=====================================================================

Written 2026-10-14 from the live configuration of our local test rig.
Each value below is what that rig actually runs, not a recommendation
from memory. Where a setting has only been verified on the rig, it says so.

Server: jealous-sound/azerothcore-wotlk-coa (main), one build.
Client: the Ascension client (Ascension.exe, build 12340) WITH
        Extensions.dll.


---------------------------------------------------------------------
 0. THE FOUR REALM TYPES AT A GLANCE
---------------------------------------------------------------------

  #  Realm (list name)                Type             Class model
  -  -------------------------------  ---------------  ----------------------------
  1  Rexxar - Conquest of Azeroth     CoA              21 CoA classes (IDs 12-32)
  2  Dawnrise - Season 10 Freepick    Free-pick        classless Hero (class 10)
  3  Bronzebeard - Warcraft Reborn    Warcraft Reborn  the stock classes, reworked
  4  Darkmoon - Season 10 Wildcard    Wildcard         classless Hero + Wildcard mode

All four share ONE set of server binaries, ONE auth database, ONE world
database and ONE client install. Each realm has its own worldserver
config, port and characters database.

The realm type is selected by a few CoA.* settings (section 3). Nothing
in the client changes between realms.


---------------------------------------------------------------------
 1. WHAT IS SHARED AND WHAT IS PER REALM
---------------------------------------------------------------------

 Shared by every realm
   - binaries (authserver, worldserver)
   - authserver and its port (3724)
   - auth database          (rig: coa_auth)
   - world database         (rig: coa_world)
   - DataDir (dbc/maps/vmaps/mmaps extracted from the Ascension client)
   - module configs in <install>/etc/modules/*.conf

 Per realm
   - worldserver.conf       (its own copy)
   - RealmID                (matches its row in realmlist)
   - WorldServerPort
   - SOAP.Port              (if SOAP is on)
   - characters database
   - LogsDir
   - realm-type settings    (section 3)

 Rig values:

  #  Realm      RealmID  Port  SOAP  Characters DB
  -  ---------  -------  ----  ----  ----------------------------
  1  CoA        1        8087  7878  coa_characters
  2  Freepick   2        8088  7879  coa_characters_freepick
  3  WC Reborn  3        8089  7880  coa_characters_wcr  
  4  Wildcard   4        8090  7881  coa_characters_wildcard_s10



---------------------------------------------------------------------
 2. COMMON SETUP (do this once per realm)
---------------------------------------------------------------------

 2.1  Create the characters database
      Create an empty schema for the realm (for example
      coa_characters_freepick) and grant your server user access.
      The worldserver fills it on first start (AutoSetup).

 2.2  Copy and edit worldserver.conf
      Copy the first realm's worldserver.conf into a folder for the new
      realm, for example <install>/realms/freepick/etc/, and change:

        RealmID               = <id>
        WorldServerPort       = <port>
        CharacterDatabaseInfo = "host;port;user;pass;<characters db>"
        LogsDir               = "<install>/realms/<realm>/logs"
        SOAP.Port             = <port>
        Updates.EnableDatabases = 2

      Keep LoginDatabaseInfo, WorldDatabaseInfo and DataDir the same as
      realm 1.

      Updates.EnableDatabases = 2 means this realm updates only its own
      characters DB. Only realm 1 should update the shared world DB.
      After you pull and rebuild, start realm 1 once first, so that it
      applies the world updates before the other realms load.
      (A fresh world DB can take over 5 minutes to update.)

      Never edit worldserver.conf.dist itself.

      Settings the rig uses on every realm:
        SkipCinematics      = 2
        UpdateUptimeInterval = 1     (see 2.5)
        CharactersPerRealm  = 10
        PlayerStart.CustomSpells = 1

 2.3  Add the realm to realmlist (auth DB)
      One ordinary row per realm:

        INSERT INTO realmlist
          (id, name, address, localAddress, localSubnetMask, port,
           icon, flag, timezone, allowedSecurityLevel, population, gamebuild)
        VALUES
          (2, 'Dawnrise - Season 10 Freepick', '<server address>',
           '<server address>', '255.255.255.0', 8088,
           0, 2, 1, 0, 0, 12340);

      gamebuild MUST be 12340. A wrong gamebuild leaves the client on a
      black screen at realm select.

 2.4  Add the realm CARD (auth DB)
      The client's realm-select screen does not draw a realm from its
      normal row. It needs a second "card" row, a pseudo-realm whose
      name packs the presentation fields:

        <realm name>!<expansion>!<game mode>!<image>!<unlocked>!<page>!<index>!<description spell>

      - <realm name> must match the real realm's name EXACTLY.
      - <game mode>: 0 Free-pick, 6 Wildcard, 11 Conquest of Azeroth,
        12 Warcraft Reborn.
      - The card row is offline (flag 2), timezone 2, port 1.
      - The default name column (varchar(32)) is too short. Widen it first:

        ALTER TABLE realmlist MODIFY COLUMN `name` varchar(100)
          CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '';

      The rig's card rows (ids 100-103):

        'Rexxar - Conquest of Azeroth!0!11!Rexxar!1!1!1!13977864'
        'Dawnrise - Season 10 Freepick!0!0!Dawnrise!1!1!2!13977920'
        'Bronzebeard - Warcraft Reborn!0!12!Bronzebeard!1!1!3!1397607'
        'Darkmoon - Season 10 Wildcard!0!6!Darkmoon!1!1!5!13977904'

      Full statement, for example:

        INSERT INTO realmlist
          (id, name, address, localAddress, localSubnetMask, port,
           icon, flag, timezone, allowedSecurityLevel, population, gamebuild)
        VALUES
          (101, 'Dawnrise - Season 10 Freepick!0!0!Dawnrise!1!1!2!13977920',
           '<server address>', '<server address>', '255.255.255.0', 1,
           0, 2, 2, 0, 0, 12340);

      Without a card, the client falls back to a hardcoded
      "Conquest of Azeroth" card. That makes it look as if every realm
      is CoA.

      Restart the authserver after you edit realmlist.

 2.5  The "offline after authserver restart" trap
      When the authserver starts, it marks EVERY realm offline (flag 2).
      Running worldservers clear the flag only every UpdateUptimeInterval
      minutes. So after restarting only the authserver, either wait up to
      that long or clear the flag yourself:

        UPDATE realmlist SET flag = flag & ~2 WHERE id IN (1,2,3,4);

      (Do not clear it on the card rows. They stay offline by design.)

 2.6  Per-realm module settings -- READ THIS, it is the main trap
      The realm-type settings (CoA.*, CoAChallenges.*) live in MODULE
      configs. The worldserver reads module configs ONLY from the
      compile-time folder <install>/etc/modules/. It never reads them from
      beside the worldserver.conf you pass with -c. A coa.conf copied into
      a realm's folder is silently ignored, and so is a CoA.* line added
      to that realm's worldserver.conf.

      To give each realm its own values, set them as ENVIRONMENT
      VARIABLES on that worldserver's process. Environment variables
      override every config file. The name is "AC_" plus the key,
      uppercased, with "." turned into "_" and "_" added between words
      and around numbers:

        CoA.ClassModel                 -> AC_CO_A_CLASS_MODEL
        CoA.RealmType                  -> AC_CO_A_REALM_TYPE
        CoA.MapClass10ToWarrior        -> AC_CO_A_MAP_CLASS_10_TO_WARRIOR
        CoA.ClientBooleanConfigs       -> AC_CO_A_CLIENT_BOOLEAN_CONFIGS
        CoA.GameModeMask               -> AC_CO_A_GAME_MODE_MASK
        CoAChallenges.GameModes.Realm  -> AC_CO_ACHALLENGES_GAME_MODES_REALM
        AlwaysMaxSkillForLevel         -> AC_ALWAYS_MAX_SKILL_FOR_LEVEL

      Example launch:

        AC_CO_A_CLASS_MODEL=hero AC_CO_A_REALM_TYPE=seasonal \
          ./worldserver -c ../realms/freepick/etc/worldserver.conf

      The rig keeps a realm.conf ("Key = value" lines) beside each
      realm's worldserver.conf, and its start script converts each line
      to its environment variable. Copy that pattern if you run several
      realms.

      VERIFY every override in the worldserver log. Each one prints:
        Found config value ... from environment variable
      If that line is missing, the realm is on the defaults, which make
      it a CoA realm.


---------------------------------------------------------------------
 3. PER-REALM SETTINGS
---------------------------------------------------------------------

 All realms, set once in <install>/etc/modules/coa.conf:
   CoA.Enable                = 1
   CoA.PlaintextWorldHeaders = 0     (otherwise world login stalls ~30 s)
   CoA.AllowRemoteClients    = 0     -> set to 1 if players connect from
                                        another machine (anything not
                                        loopback). Restart to apply.

 Only the settings below differ between realms.

 ------------------------------------------------------------------
 3.1  CONQUEST OF AZEROTH  (realm 1, game mode 11)
 ------------------------------------------------------------------
   Runs on the module defaults, so it needs no overrides:

     CoA.ClassModel          = coa
     CoA.RealmType           = live
     CoA.MapClass10ToWarrior = 1     (default; harmless here)

   What players see: the 21-class CoA picker at character creation.
   Characters are created AS their class (IDs 12-32).

   This is also the realm that applies world-DB updates (2.2), so start
   it first after any update.

 ------------------------------------------------------------------
 3.2  SEASON 10 FREE-PICK  (realm 2, game mode 0)
 ------------------------------------------------------------------
     CoA.ClassModel          = hero
     CoA.RealmType           = seasonal
     CoA.MapClass10ToWarrior = 0
     CoA.ClientBooleanConfigs = CONFIG_LEGACY_CHARACTER_ADVANCEMENT_ENABLED=0,CONFIG_CLASS_FUSION_ENABLED=1

   Why each one matters:
   - ClassModel = hero: no class picker. Everyone is created as a Hero
     (class 10).
   - MapClass10ToWarrior = 0 is REQUIRED. With the default (1), every
     Hero is quietly created as a Warrior.
   - LEGACY_CHARACTER_ADVANCEMENT_ENABLED=0 loads the current Character
     Advancement UI. Without it the client loads the old Season 9 UI.
   - RealmType affects more than the label. The Vanity Collection only
     lists items for an active realm type.

 ------------------------------------------------------------------
 3.3  WARCRAFT REBORN  (realm 3, game mode 12)
 ------------------------------------------------------------------
     CoA.ClassModel = wcr

   Everything else stays at the defaults. Players pick from the stock
   classes, which use their reworked Warcraft Reborn spells and
   tooltips.

 ------------------------------------------------------------------
 3.4  SEASON 10 WILDCARD  (realm 4, game mode 6)
 ------------------------------------------------------------------
     CoA.ClassModel                = hero
     CoA.RealmType                 = "live seasonal"
     CoA.MapClass10ToWarrior       = 0
     CoA.ClientBooleanConfigs      = CONFIG_LEGACY_CHARACTER_ADVANCEMENT_ENABLED=0
     CoA.GameModeMask              = 64        (64 = Wildcard)
     CoAChallenges.GameModes.Realm = WildCard
     AlwaysMaxSkillForLevel        = 1

   Wildcard runs on the same Hero chassis as Free-pick. The game-mode
   mask turns on the Wildcard rules and UI, which the client receives at
   login.

   NOTE: "wcr" is NOT Wildcard. It stands for Warcraft Reborn. Wildcard
   is ClassModel hero plus GameModeMask 64.

   Other GameModeMask bits (add them together to combine modes):
     2 Ironman, 4 Survivalist, 8 Draft, 32 Resolute, 64 Wildcard,
     128 Felforged, 256 Nightmare, 2048 Build Draft, 4096 Crusader.


---------------------------------------------------------------------
 4. CLIENT SETUP (players)
---------------------------------------------------------------------

 1. Use the Ascension client with Extensions.dll beside Ascension.exe.
 2. Edit Data\enUS\realmlist.wtf so it contains one line:
        set realmlist <server address>
 3. Start Ascension.exe and log in. The realm-select screen shows one
    card per realm. Pick one.

 The same client install works for every realm. Switching realms needs
 no file changes.

 If the client says "Switching Realm Data" and reloads, that is the
 client's own realm-data step. Let it finish.


---------------------------------------------------------------------
 5. STARTING AND STOPPING
---------------------------------------------------------------------

 Order: MySQL -> authserver -> worldserver(s), and realm 1 first after
 any update.

 Stop worldservers gracefully with "server shutdown 1" on the console
 (or through SOAP), which saves characters. Killing the process does
 not save.

 On our rig (WSL distro AscAuth), the .bat files in the project folder
 do all of this:

   start-coa.bat       / stop-coac.bat       realm 1 CoA
   start-freepick.bat  / stop-freepick.bat   realm 2 Free-pick
   start-wcreborn.bat  / stop-wcreborn.bat   realm 3 Warcraft Reborn
   start-wildcard.bat  / stop-wildcard.bat   realm 4 Wildcard
   stop-coa.bat                              everything, plus MySQL and WSL

   Logs: ~/coa/auth.out, ~/coa/world.out (CoA), ~/coa/world-freepick.out,
         ~/coa/world-wildcard.out (WC Reborn), ~/coa/world-wildcard-s10.out

 Our rig runs one worldserver at a time for testing. Nothing stops
 several from running together, because their ports and characters DBs
 are separate.


---------------------------------------------------------------------
 6. CHECKLIST -- is the realm really the type you meant?
---------------------------------------------------------------------

 [ ] The worldserver log reaches "World Initialized".
 [ ] The log shows "Found config value ... from environment variable"
     for each per-realm setting (not needed on realm 1).
 [ ] The realm card shows the right name and art, not the fallback
     "Conquest of Azeroth" card.
 [ ] Character creation:
       CoA       -> the 21-class picker appears
       Free-pick -> no picker; the character is a Hero, not a Warrior
       WC Reborn -> stock class picker
       Wildcard  -> no picker; Hero; Wildcard UI appears in game
 [ ] Enter the world and open Character Advancement. It shows the
     current UI, not the Season 9 one (Free-pick and Wildcard).

 A clean startup only proves that loading works. Anything a player
 does, like creating a character or learning an ability, is unproven
 until someone actually tries it.


---------------------------------------------------------------------
 7. TROUBLESHOOTING
---------------------------------------------------------------------

 Every realm behaves like CoA
   -> The per-realm settings aren't applied. See 2.6. They are probably
      in a file the server never reads.

 Free-pick or Wildcard characters come out as Warriors
   -> CoA.MapClass10ToWarrior is still 1. Set it to 0 for that realm.

 Old (Season 9) Character Advancement window
   -> Add CONFIG_LEGACY_CHARACTER_ADVANCEMENT_ENABLED=0 to
      CoA.ClientBooleanConfigs.

 Realm shows offline although its worldserver is running
   -> The authserver was restarted. See 2.5.

 Every card says "Conquest of Azeroth", or a card is missing
   -> The card row is missing, or its name before the first "!" does
      not match the realm name exactly. Check that the name column was
      widened (2.4), then restart the authserver.

 Black screen at realm select
   -> The realm's gamebuild is not 12340.

 Login hangs for ~30 seconds when entering the world
   -> CoA.PlaintextWorldHeaders must be 0.

 Players on other machines cannot get past login
   -> CoA.AllowRemoteClients = 1, and check that the realmlist
      address is reachable from their machine (not 127.0.0.1).

 A non-CoA realm boots with an out-of-date world DB
   -> Start realm 1 (CoA) once so that it applies the world updates.
~~~~~~


### `refs/client-facts.md`

~~~~~~markdown
# Client facts

## Origin (read first)
- Project Ascension shut down all WoW realms on 2026-09-04 19:00 PT / 2026-09-05 04:00 CEST after a settlement with Blizzard.
  WoW content was removed from ascension.gg, its socials and the launcher, which were repurposed for a new non-WoW game.
- **Ascension's own download is gone.** This project gets the client from the **Conquest of AzerothCore public bug-test launcher**
  (https://coa-development.org/, account required) or a group member's existing copy. Never point the old Ascension launcher at the snapshot.
- Blizzard's complaint alleges the Ascension client is a modified copy of the WoW client. Treat it as private and local:
  never commit, upload or redistribute it. Our own launcher (P16) never ships it.

## Layout (Ascension Launcher install)
- `C:\Program Files\Ascension Launcher\` holds `Ascension Launcher.exe`, `Repair.exe`, …
- `…\resources\client\` holds `Ascension.exe` (game, ~7.3 MB), `Wow.exe`, `WowError.exe`, `MMgr64.exe`, `Extensions.dll`,
  `Data\` (common.MPQ, common-2.MPQ, expansion.MPQ, lichking.MPQ, patch*.MPQ, `enUS\`…), `Interface\AddOns`, `WTF\`.
- The launcher keeps untouched `NAME.ORIGINAL` copies of archives it patched. `client_dbc.py --original` reads those.
- Build 12340 (3.3.5a). Start with `Ascension.exe`.

## Server connection
- `Data\<locale>\realmlist.wtf` → `set realmlist <server address>` (ASCII, no BOM). Remove stale `SET realmList` from `WTF\Config.wtf`.
- The realm-select screen draws realms from card rows (`refs/REALM_SETUP_GUIDE.txt` §2.4). Without one it shows a hardcoded
  "Conquest of Azeroth" card.
- "Switching Realm Data" + reload is normal.
- Other machines: `CoA.AllowRemoteClients = 1`, REALM_ADDRESS = LAN IP, Windows firewall + WSL port forwarding for 3724 and 8085.

## Two client profiles
| Profile | Folder | Use |
|---|---|---|
| pristine | `D:\Bronzebeard\client` | server data extraction, baseline login tests, protocol debugging |
| ultra-HD | `D:\Bronzebeard\client-hd` (robocopy of pristine + pack) | everyday play |

## Ultra-HD pack — "Ascension 3.3.5a – Bronzebeard Ultra-HD Mod Pack" v2.0
- Nexus Mods, World of Warcraft mod 886 (author fueryin_001). Two parts, extracted together. Needs a Nexus login, so a human downloads it.
- v2.0 loadout: `Patch-6.MPQ` (Ascension HD, from launcher), `Patch-ZZ10` Reznik's Shaders, `ZZ11` Reznik's Blood Mod,
  `ZZ12` Old World Music Rescore, `ZZ20` texture upscales, `ZZ21` Appletrey's HD models; HD icons (Interface);
  updated DXVK + custom `dxvk.conf`; optional ReShade 6.6.1 (add-on build) on Ascension.exe (Vulkan with DXVK, DX9 without), HOME = menu.
- v2.0 wants Ascension's HD patch present. Older posts said to remove Patch-5/6 first. Our installer keeps them unless `-RemoveAscensionHd`.
- Every added MPQ must have **no `DBFilesClient\` entries** (client and server DBCs must match). `04-install-ultra-hd.ps1 -Mpqcli` enforces this.
- Optional high-DPI fix: Ascension.exe → Properties → Compatibility → high DPI → "Application".
- The pack page may disappear after the shutdown. If it does, record it in docs/BLOCKERS.md and mark P13 `[-]`. Nothing else depends on it.
~~~~~~


### `refs/coa-repo-facts.md`

~~~~~~markdown
# Facts verified in the CoA source (`Conquest-of-AzerothCore/azerothcore-wotlk-coa` @ `fc1340ee`, 2026-11-11)

Re-verify after every pin bump (`core/SOURCE_PIN`). Paths are relative to `core/azerothcore-wotlk-coa/`.

## Realm type / Warcraft Reborn
- `src/server/coa/AscensionFreepick.cpp:49-51` reads `CoA.ClassModel` (default `"coa"`); `"wcr"` sets `WarcraftReborn`.
- `src/server/coa/conf/coa.conf.dist:302-314`: `CoA.RealmType = "live"`, and `CoA.ClassModel` is documented as coa / wcr / hero.
- `src/server/coa/AscensionWarcraftReborn.cpp:152-165`: Reborn spells load from client DBCs. On failure it logs
  `Warcraft Reborn class spells are unavailable: their client DBCs did not load` and turns Reborn off.
- `IsRebornPlayer` = Reborn realm and `StockClass` (`AscensionWarcraftReborn.cpp:30`): class IDs 1–11 except 10 (Hero). That includes 6 (Death Knight), which Bronzebeard does not offer at creation; check DK handling (inventory A08).
- Per-class rules: `src/server/coa/AscensionWarcraftReborn{Druid,Hunter,Mage,Paladin,Priest,Rogue,Shaman,Warlock,Warrior}.cpp`,
  plus `…Rules.cpp`, `…Conditions.cpp`, `…ScrollShops.cpp`.
- Spell twins (`.agents/docs/systems/warcraft-reborn-spell-twins.md`): Reborn ID = stock + 1,100,000; seasonal crossover
  Mystic Enchant = stock + 1,300,000. Use `SpellMgr::GetSpellTwinSource/GetSpellTwinFor` and `HasAuraOrTwin`-style helpers.
- Prestige supports Warcraft Reborn (`modules/mod-coa-prestige/README.md` § Warcraft Reborn).

## Configuration
- Module configs install to `<prefix>/etc/modules/*.conf(.dist)` and are read only there.
- Env override: `src/common/Configuration/Config.cpp` `IniKeyToEnvVarKey`. The log line is
  `> Config: Found config value '<key>' from environment variable '<VAR>'.` (Config.cpp:564/629).
- `worldserver.conf.dist` defaults: RealmID 1, WorldServerPort 8085, DataDir ".", SourceDirectory "", Updates.EnableDatabases 7,
  Updates.AutoSetup 1, SOAP 7878 off, `Logger.coa=4,Console Server`, UpdateUptimeInterval 10.
- `coa.conf.dist` defaults: CoA.Enable 1, CoA.AllowRemoteClients 0, CoA.MapClass10ToWarrior 1, CoA.GameModeMask 0,
  CoA.ClientBooleanConfigs "", CoA.LogConsumedPackets 1, CoA.Crafting.MaxUpgradeSteps 2, HighRisk.Losses 0.
- Readiness line: `WORLD: World Initialized In {} Minutes {} Seconds` (`src/server/game/World/World.cpp:1067`).

## Build
- Out-of-source only, C++20, `-DSCRIPTS=static -DMODULES=static`. `APPS_BUILD` default `all`; `TOOLS_BUILD` default `none`
  (options none/all/db-only/maps-only). `dbimport` and the extractors need `TOOLS_BUILD=all`.
- Needs Boost.PropertyTree. A new module `.cpp` needs a CMake reconfigure.

## Data
- World DB: an empty schema is filled from `data/coa-world/coa-world-*.zip` + `baseline.json` (needs `SourceDirectory`).
  Manual: `python apps/coa-world/world_data.py verify|bootstrap|audit`.
- DBCs: `python apps/coa-dbc/client_dbc.py extract <Client/Data> <out> --original --mpqcli <mpqcli>`, then `check`, then `diff`.
  It must be the original client set; client patches must not replace DBC archives; `*_dbc` world tables must not override client rows.
- `map_extractor` archive chain (`src/tools/map_extractor/System.cpp:1205-1230`): base → locale → `patch[-N].MPQ` and
  locale patches → lettered `patch-X.MPQ`, last wins.

## Process
- Verification: `python -B tools/verify_all.py [--plan] [--stages …]`. Only `VERIFY ALL: PASSED` counts. Settings in
  `conf/verify-all.json` (gitignored). Its `gameplay` stage runs scenario tests inside a real worldserver on a simulated
  clock (`apps/coa-gameplay-test/`, catalog: `catalog.py --spell ID | --query TEXT`).
- SQL: new files only in `data/sql/updates/pending_db_{auth,characters,world}/`. Applied SQL is immutable.
- Remotes: `origin` = CoA fork, `upstream` = azerothcore/azerothcore-wotlk.
- License GPL-2.0. Keep notices. The CoA README calls this an "independent reconstruction", so the presence of code does not prove parity.

## Bronzebeard-relevant systems found in the tree
mod-coa-challenges (trials/hardcore), mod-coa-prestige, mod-worldforged-pickups/-upgrades, mod-coa-mythic-plus,
mod-coa-raid-difficulty, mod-cfbg (cross-faction BG), mod-dynamic-xp, mod-destiny-weaver (level scaling),
mod-woodworking + mod-portable-sawmill (Woodcutting/Woodworking), mod-book-of-artisans, mod-craftsmans-codex,
mod-item-recovery, mod-spellbook, mod-war-games, mod-hero-call-board, mod-treasure-keeper, mod-portablemail,
mod-scrolls-of-retreat, mod-teleport-actionbar, mod-path-to-ascension, mod-battlehorn, mod-coa-change-potions,
mod-coa-titan-scrolls, mod-ethereal-bazaar, mod-coa-lottery, mod-manastorm-endless; CoA core:
AscensionMysticEnchant*.cpp, AscensionHighRisk*.cpp, AscensionHeirloomWeaponStore.cpp, AscensionItemScaling*.cpp,
AscensionQuestScaling.cpp; client addon client/AncientEnchantingAltars (Mystic altar map markers; Free Pick + Bronzebeard).
~~~~~~


### `refs/rig-guide-errata.md`

~~~~~~markdown
# Errata — `refs/REALM_SETUP_GUIDE.txt` (rig guide, 2026-10-14)

Checked against CoA `main` @ `fc1340ee` (2026-11-11) and public sources. Keep this list current.

| # | Guide says | Finding | Action here |
|---|---|---|---|
| E1 | Bronzebeard card description spell `1397607` | 7 digits; the other three cards use 8-digit `13977xxx` IDs. Probably a typo. | Default kept (it is what the rig ran). Plan P6.3 checks the card description spell; if it doesn't, look up the right ID with `coa-dbc-viewer search --table Spell`. |
| E2 | Logs: WC Reborn → `world-wildcard.out`, Wildcard → `world-wildcard-s10.out` | Looks mislabeled. | Not used here (one realm, log `server/run/logs/world.out`). |
| E3 | `stop-coac.bat` | Typo of `stop-coa.bat` (which stops everything). | Not used here. |
| E4 | `CoA.PlaintextWorldHeaders = 0` (else ~30 s stall) | The key isn't in `coa.conf.dist` or the source at `fc1340ee`; removed upstream. | Not set. A stall now is a new bug: capture the log. |
| E5 | Client "WITH Extensions.dll" | `Extensions.dll` is the Ascension client's own DLL (the server talks to its opcode table). It is not an add-on. | Snapshot must contain it; the verify script checks it. |
| E6 | DataDir "extracted from the Ascension client" | CoA: DBCs must be the original client set (`client_dbc.py extract --original`). `map_extractor` reads every `patch*.MPQ`, HD packs included. | DBCs via `client_dbc.py`. Maps/vmaps/mmaps from the pristine Ascension chain (it carries Bronzebeard's expanded-world terrain), never from the HD profile. Prefer copying the rig's known-good DataDir. |
| E7 | Multi-realm `Updates.EnableDatabases = 2` | Correct for secondary realms only. | Standalone: `7`. |
| E8 | Card index `3` | The page/index position among four realms. | Standalone: `1`. |
| E9 | Client from the launcher | Ascension shut down 2026-09-04; the launcher no longer serves WoW content. | Client comes only from an existing copy (`client/scripts/01-snapshot-client.ps1`). |
| E10 | Order "MySQL → authserver → worldserver" | Correct. | `60-start.sh` does exactly this. |
~~~~~~


### `refs/sources.md`

~~~~~~markdown
# Sources (checked 2026-11-11)

| Source | Used for |
|---|---|
| https://github.com/Conquest-of-AzerothCore/azerothcore-wotlk-coa (main @ fc1340ee) | server core, WCR, modules, build/verify/SQL rules (AGENTS.md, .agents/docs/, docs/coa/) |
| https://github.com/azerothcore/azerothcore-wotlk | upstream core |
| refs/REALM_SETUP_GUIDE.txt (user's rig, 2026-10-14) | realm settings, card format, env override names |
| https://github.com/hertigservices/Ascension_preservation | post-shutdown client/protocol notes (CoA-focused; reference only) |
| https://www.pcgamesn.com/world-of-warcraft/project-ascension-shut-down | shutdown date, content removal |
| https://www.mmo-champion.com/content/14470-Project-Ascension-Announces-Shutdown | shutdown announcement text |
| https://kami-labs.fr/en/ascension/project-ascension-fermeture-5-septembre/ | launcher/site kept for the new project |
| https://www.icy-veins.com/wow/news/blizzard-moves-to-shut-down-another-private-wow-server-ahead-of-blizzcon-2026/ | lawsuit allegations about the client |
| https://ascension.gg/en/news/bronzebeard-warcraft-reborn-the-next-chapter-unfolds/497 (now emptied; via search snippets) | Bronzebeard feature list |
| https://ascension.gg/de/news/bronzebeard-classic-og-9-classes-phase-2/484 | x1.5 XP, phase schedule, crafting/RPG headings |
| https://ascension.gg/en/news/warcraft-reborn-hardcore-community-challenge/527 | Hardcore mode rules; Mythic+, Heroic world bosses, Onyxia, AV |
| https://features.ascension.gg/warcraft-reborn/ | WCR class features, Mystic Enchant design, x1 option |
| https://gamer-guides.com/wow-ascension/bronzebeard/ | creature overhaul, worn-gear loot, trials |
| https://project-ascension.fandom.com/wiki/Mystic_Enchanting_Guide | Artifact enchants (Bronzebeard exclusive) |
| https://www.mmoprovider.com/private-server/ascension-wow-bronzebeard | 1,800+ Worldforged items, Woodcutting, modes |
| https://www.nexusmods.com/worldofwarcraft/mods/886 | Ultra-HD pack v2.0 loadout and install |
| https://elijahketchersid.com/forums/thread-2527.html | archive of the Ultra-HD pack post (ReShade steps) |
| https://lutris.net/games/install/39191/view | launcher process names and install paths |
| https://github.com/TheGrayDot/mpqcli | MPQ tool required by client_dbc.py |
| https://github.com/mrexodia/ida-pro-mcp | IDA Pro MCP server (install commands, idalib headless mode) |
| https://coa-development.org/ | Conquest of AzerothCore public bug test: account + launcher (client source, gate H1) |
~~~~~~


---
*End of master prompt. Start with P0.1.*
