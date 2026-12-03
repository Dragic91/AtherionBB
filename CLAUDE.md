# CLAUDE.md — Bronzebeard Restoration (master context)

Read this whole file before doing anything in this repository. It is the single source of
project context for any Claude (or human) session. When something here conflicts with a
guess, this file wins; when this file conflicts with the actual code or a log, the code and
the log win, and this file must be corrected in the same change.

---

## 1. Mission

> **Finish line: `docs/GOAL.md`** (owner, 2026-11-11). Bronzebeard-only core (D-009), our own launcher/patcher (D-010),
> CoA-style private update pipeline (D-011). Where this file and GOAL.md differ, GOAL.md wins.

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
  Exception (owner, D-045, 2026-12-03): retail login/glue scene art extracted from the owner's own retail install or
  Blizzard's CDN and converted for 3.3.5 may ship in our private client feed (patch MPQ), like D-032 client-origin art.
  It still never goes into git, GitHub or any public download.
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
│   │                    · 25 verify build · 60 start · 61 stop · 65 account · 70 verify · 80 backup
│   │                    · 81 backup schedule · 82 restore drill · 85 api · 90 publish · common.sh (see docs/RUNBOOK.md)
│   ├── windows/         .bat wrappers (start/stop/verify/backup from Windows)
│   └── build/ install/ run/   (gitignored) build tree · CMAKE_INSTALL_PREFIX · data/ logs/ backups/
├── client/              Windows-side tooling for the player's client (PowerShell)
│   ├── config/          realmlist.wtf, Config.ultra.wtf
│   ├── manifests/       pristine-manifest.csv (hashes of the frozen client)
│   └── scripts/         01 snapshot · 02 configure · 03 verify · 04 ultra-HD · 05 ultra CVars
├── website/             our public website (P18; style ref grimfallwow.com, original design)
├── launcher/            our own Bronzebeard launcher (P16; never ships client files)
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
| Realm list name | `Atherion - Warcraft Reborn` (exact; the authserver puts it before the first `!` of the card name; the client splits it at `-` into card title "Atherion" + subtitle "Warcraft Reborn"). Until the 2026-11-15 rename (D-040) it was `Bronzebeard - Warcraft Reborn` |
| Realm type in CoA | `CoA.ClassModel = "wcr"` — **"wcr" means Warcraft Reborn, NOT Wildcard** |
| Card game mode | `12` (0 Free-pick, 6 Wildcard, 11 CoA, 12 Warcraft Reborn) |
| Client build / gamebuild | `12340` (a wrong gamebuild gives a black screen at realm select) |
| Everything else in coa.conf | defaults (`CoA.RealmType = "live"`, `CoA.GameModeMask = 0`, `CoA.MapClass10ToWarrior = 1` is harmless on wcr) |
| Live realm XP | final live "x1" on the WotLK curve (alpha was 1.5x) — D-021 |
| Progression | final live = level cap 60, Vanilla+; Outland/Northrend gated — D-022 |

### 3.2 This standalone install (our choice, differs from the 4-realm rig)

| Item | Value |
|---|---|
| RealmID | `1` (Bronzebeard is the only realm here, so it also owns world-DB updates) |
| Realm card | built by the authserver from `RealmCards.*` (authserver.overrides.conf): expansion 0, game mode 12, image `Atherion` (card art + logo ship in client patch-ZYBB ≥ 0.4.0; was `Bronzebeard`), `RealmCards.Realm.1.DescriptionSpell` = `CARD_DESC_SPELL` |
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
| Card says "Conquest of Azeroth" / missing | `RealmCards.GameMode`/`Image` not set in authserver.conf (default 11 = CoA), or authserver not restarted after 40-configure.sh |
| Black screen at realm select | `gamebuild` ≠ 12340 |
| Realm offline though worldserver is up | authserver restarted → wait `UpdateUptimeInterval` (1 min) or `61-stop/60-start`; never edit the realm flag by hand |
| ~30 s stall entering the world | on older CoA builds `CoA.PlaintextWorldHeaders` had to be 0; the key no longer exists at the current pin (it's not in coa.conf.dist or the source) → capture the log and investigate, don't add the key |
| Other PCs can't log in | `CoA.AllowRemoteClients = 1` + reachable realmlist address (not 127.0.0.1) + Windows firewall/WSL port forward |
| Content missing (items, currencies, GOs) | partial/stock DBCs → re-extract DBCs with `client_dbc.py --original` |
| Crash/odd collision after HD pack | server data extracted from the HD-patched client → re-extract from the pristine snapshot |
| World DB import failed | drop + recreate `bb_world`, check `SourceDirectory`, `server/scripts/50-databases.sh --recreate-world` |
