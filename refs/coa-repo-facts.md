# Facts verified in the CoA source (`Conquest-of-AzerothCore/azerothcore-wotlk-coa`)

Re-verified at 4c45493 on 2026-11-11 (branch `bronzebeard/main` = `coa/main` = `core/SOURCE_PIN`; first written against `fc1340ee`).
Evidence table: `docs/evidence/P3.2-facts-reverify.md`.

Re-verify after every pin bump (`core/SOURCE_PIN`). Paths are relative to `core/azerothcore-wotlk-coa/`.

## Realm type / Warcraft Reborn
- `src/server/coa/AscensionFreepick.cpp:49-51` reads `CoA.ClassModel` (default `"coa"`); `"wcr"` sets `WarcraftReborn`
  (`"coa"` sets `ConquestOfAzeroth`; `"hero"` = Classless, line 574).
- `src/server/coa/conf/coa.conf.dist:302` `CoA.RealmType = "live"`; `:304-314` `CoA.ClassModel` is documented as coa / wcr / hero.
- `src/server/coa/AscensionWarcraftReborn.cpp:154-164` (`LoadRankChains`): Reborn spells load from client DBCs. On failure it logs
  (`LOG_ERROR("coa", …)`, line 160) `Warcraft Reborn class spells are unavailable: their client DBCs did not load` and
  turns Reborn off (`RebornRealm = false`, line 161).
- `IsRebornPlayer` (`AscensionWarcraftReborn.cpp:35-38`) = Reborn realm and `StockClass` (`:30-33`): class IDs 1–11 except 10 (Hero).
  That includes 6 (Death Knight), which Bronzebeard does not offer at creation; check DK handling (inventory A08).
- Per-class rules: `src/server/coa/AscensionWarcraftReborn{Druid,Hunter,Mage,Paladin,Priest,Rogue,Shaman,Warlock,Warrior}.cpp`,
  plus `…Rules.cpp`, `…Conditions.cpp`, `…ScrollShops.cpp`.
- Spell twins (`.agents/docs/systems/warcraft-reborn-spell-twins.md:10,16`): Reborn ID = stock + 1,100,000; seasonal crossover
  Mystic Enchant = stock + 1,300,000. Use `SpellMgr::GetSpellTwinSource/GetSpellTwinFor` (`SpellMgr.h:878,880`) and
  `Unit::HasAuraOrTwin`-style helpers (`Unit.h:1513`).
- Prestige supports Warcraft Reborn (`modules/mod-coa-prestige/README.md:79` § Warcraft Reborn).
- UNVERIFIED: realm-card game mode `12` = Warcraft Reborn. The source names only `11 = Conquest of Azeroth`
  (`authserver.conf.dist:310`); 12 comes from the client enum / rig guide.

## Realm list and realm cards (new at this check — affects 55-realmlist.sh)
- The **authserver generates the card entries itself**: `RealmCards.Enable = 1` by default (`authserver.conf.dist:294`,
  `AuthSession.cpp:877`). For every listed realm it appends an offline entry
  `name!expansion!gamemode!image!1!page!index!descriptionSpell` (`src/server/shared/Realms/RealmCard.cpp:33-37`) in category
  `RealmCards.Category` (default 41).
- Defaults: `RealmCards.Expansion = 2`, `RealmCards.GameMode = 11` (CoA), `RealmCards.Image = "Default"`
  (`authserver.conf.dist:313-315`). Per realm: `RealmCards.Realm.<id>.GameMode`, `.Image`, `.DescriptionSpell`
  (`:318-325`, read in `AuthSession.cpp:885-888`). There is no per-realm expansion key.
- No row is filtered out of the realm list by name (`AuthSession.cpp:817-874`): a hand-written card row in `realmlist`
  is listed as a realm **and** gets a generated card of its own. With the defaults, realm 1 gets a game-mode-11 (CoA) card.
- With generated cards, `realmlist.name` stays `varchar(32)` (`data/sql/base/db_auth/realmlist.sql:25`); "Bronzebeard - Warcraft Reborn" is 29 chars.

## Configuration
- Module configs install as `<CONF_DIR>/modules/*.conf.dist` (`src/cmake/macros/ConfigInstall.cmake:104-105`;
  `CONF_DIR` defaults to `<prefix>/etc`, `src/cmake/platform/unix/settings.cmake:22-23`). At run time they are read only from
  `_CONF_DIR/modules/` (`src/common/Configuration/Config.cpp:721-729,783`). That is the compiled-in path, not the directory
  of the `-c` file. There is no `.dist` fallback, so the `.conf` must exist. CoA installs `coa.conf.dist`,
  `coa_bugreport.conf.dist` and `wildcard.conf.dist` (`src/server/coa/CMakeLists.txt:26-30`).
- Module files load after worldserver.conf (`worldserver/Main.cpp:187` then `:273`), and a later key replaces an earlier
  one (`Config.cpp` `AddKey`). So a `CoA.*` key in worldserver.conf is shadowed by the same key in `modules/coa.conf`.
- Env override: `Config.cpp:390` `IniKeyToEnvVarKey`, `:450-453` adds `AC_`. `CoA.ClassModel` → `AC_CO_A_CLASS_MODEL`. The log line is
  `> Config: Found config value '<key>' from environment variable '<VAR>'.` (`Config.cpp:564/629`, logger `server.loading`).
  It is logged only on the **first read** of the key, and only when the env value **differs** from the file value
  (`:560-566`). `.reload config` applies env vars silently (`:499`, `:527-547`).
- The converter does **not** collapse underscores: `Foo_Bar` → `FOO__BAR`, `Abc1.Def` → `ABC_1__DEF`.
- `worldserver.conf.dist` defaults: RealmID 1 (:93), WorldServerPort 8085 (:100), DataDir "." (:207), SourceDirectory "" (:255),
  Updates.EnableDatabases 7 (:321), Updates.AutoSetup 1 (:329), SOAP.Enabled 0 (:475) / SOAP.Port 7878 (:489),
  `Logger.coa=4,Console Server` (:734, already in the .dist), UpdateUptimeInterval 10 (:1088).
  `Appender.Console=1,4,0,…` (:699): flags 0 means console lines carry **no level/timestamp prefix**
  (`src/common/Logging/Appender.cpp:62-70`; flag 2 = level, 1 = timestamp).
- `authserver.conf.dist`: RealmServerPort 3724 (:58), SourceDirectory (:174), LoginDatabaseInfo (:232), Updates.EnableDatabases 1 (:342).
- `dbimport.conf.dist` (`src/tools/dbimport/`): Updates.EnableDatabases 7 (:160), Updates.AllowedModules "all" (:172), AutoSetup 1 (:180), SourceDirectory (:51).
- `coa.conf.dist` defaults: CoA.Enable 1 (:8), CoA.Crafting.MaxUpgradeSteps 2 (:18), CoA.AllowRemoteClients 0 (:24),
  CoA.MapClass10ToWarrior 1 (:29), CoA.LogConsumedPackets 1 (:44), CoA.GameModeMask 0 (:338), CoA.ClientBooleanConfigs "" (:350),
  HighRisk.Losses 0 (:364). `CoA.PlaintextWorldHeaders` does not exist (the stock header cipher is the only mode, `docs/coa/README.md:456-459`).
- Readiness line: `WORLD: World Initialized In {} Minutes {} Seconds` (`src/server/game/World/World.cpp:1067`).

## Build
- Out-of-source only (`src/cmake/macros/CheckBuildDir.cmake:14-21`), C++20 (`src/cmake/macros/ConfigureBaseTargets.cmake:20`).
  `conf/dist/config.cmake:14-22`: SCRIPTS and MODULES default `static`; `APPS_BUILD` default `all` (none/all/auth-only/world-only);
  `TOOLS_BUILD` default `none` (none/all/db-only/maps-only). `dbimport` needs `TOOLS_BUILD=all|db-only`, the extractors need
  `all|maps-only` (`src/cmake/macros/ConfigureTools.cmake:74-79`).
- Needs Boost.PropertyTree headers (`src/server/coa/CMakeLists.txt:16-22`). A new module `.cpp` needs a CMake reconfigure (`.agents/docs/build.md`).
- `mmaps_generator` needs `mmaps-config.yaml` (cwd, or `--config <path>`). Without it, it fails and waits for ENTER
  (`src/tools/mmaps_generator/PathGenerator.cpp:169-178`). `make install` puts the yaml in `<prefix>/bin` (`src/tools/CMakeLists.txt:188-189`).
  Its `dataDir: "./"` holds `maps/`, `vmaps/` and the output `mmaps/`.

## Data
- World DB: an empty schema is filled from `data/coa-world/coa-world-20260912.zip` + `baseline.json`
  (`DBUpdater.cpp:151`, `:447-486`, `:502-506`). Both worldserver and dbimport do this, and it needs `SourceDirectory`.
  Manual: `python apps/coa-world/world_data.py verify|bootstrap|audit [--defaults-file F] [--database DB] [--mysql P]` (`world_data.py:250-254`).
- An auto-created DB uses `utf8mb4_general_ci` (`DBUpdater.cpp:283`).
- DBCs: `python apps/coa-dbc/client_dbc.py extract <Client/Data> <out> --original --mpqcli <mpqcli> [--archive NAME=PATH]`, then `check <dir>`, then `diff <old> <new> [--ids]`
  (`client_dbc.py:352-371`). `extract` needs an empty or new `<out>`, writes `client-dbc.manifest.json`, and runs `check` itself (`:374-378`).
  It exits 1 on any problem. It must be the original client set. Client patches must not replace DBC archives, and `*_dbc` world tables must not override client rows (`apps/coa-dbc/README.md`).
- `map_extractor` archive chain (`src/tools/map_extractor/System.cpp:1203-1230`): base → locale base → `patch[-N].MPQ`
  interleaved with locale `patch-<loc>[-N].MPQ` → lettered `patch-X.MPQ` (case-insensitive scan, `:1170-1201`). The last one wins.
  Base and numbered names are opened with fixed lower-case spellings (`FileExists`). UNVERIFIED: on a case-sensitive file system a
  `Patch-6.MPQ` would be skipped. On a WSL `/mnt/<drive>` (DrvFs, case-insensitive by default) it is found.

## Process
- Verification: `python -B tools/verify_all.py [--plan] [--stages …] [--skip …] [--base REF] [--harness …] [--scenario …] [--spell ID] [--quest ID] [--query T] [--settings F] [--output D] [--jobs N] [--gameplay-clock simulated|real] [--gameplay-jobs N] [--fresh-databases|--refresh-world]`
  (`tools/verify_all.py:1259-1292`). Stages: `source, build, unit, harness, gameplay` (`:41`). Final line `VERIFY ALL: PASSED|FAILED|INCOMPLETE <report>` (`:1154`).
  Only `PASSED` counts, and only for what ran. INCOMPLETE (exit 3) is not a pass.
- Settings: `conf/verify-all.json` (gitignored, `:44`). Unknown keys are an error (exit 2). Valid keys (`:45-49`): build_directory, worldserver,
  worldserver_config, mysql, mysqldump, database_client_config, server_modules_dir, modules_config_dir, dbc_directory, workspace_tools,
  datamine_directory, mysql_server_bin, client_lab, jobs, gameplay_jobs, gameplay_db_workers, gameplay_copy_workers, cmake_args.
- `server_modules_dir` = where the **test** worldserver reads module configs (default `<CONF_DIR of the verify build>/modules`, `:318`).
  The gameplay stage copies module `.conf` files into it and removes them afterwards, so it must contain no `*.conf`.
  If it does, or if it equals the module-config source, the stage is `unavailable` (`:954-966`).
  `modules_config_dir` = the source of those configs (default `modules/` beside `worldserver_config`).
  The default verify build uses `-DAPPS_BUILD=world-only -DBUILD_TESTING=ON -DCMAKE_INSTALL_PREFIX=<repo>/env/dist` (`docs/coa/verification.md:63-66`).
- The gameplay stage runs scenarios in a real worldserver on a simulated clock (`apps/coa-gameplay-test/`, catalog:
  `catalog.py --spell ID | --quest ID | --query TEXT | --check`). It creates and drops `coa_test_*` schemas, so the MySQL user needs those
  privileges, or set `database_client_config` (`apps/coa-gameplay-test/README.md:167-195`). Test servers use the module configs from
  `modules_config_dir`, not our `AC_*` env vars.
- SQL: new files only in `data/sql/updates/pending_db_{auth,characters,world}/`. `base/`, `archive/` and `updates/db_*/` are immutable
  (`.agents/rules/general.md:4-5`). Applied SQL hashes must not change (`docs/coa/README.md:24-25,35`).
- Remotes: AGENTS.md:82 says `origin` = CoA fork, `upstream` = AzerothCore. **Our checkout** (made by `10-fetch-source.sh`) names them
  `coa` (CoA, GitHub) and `upstream`, plus `bb` when SRC_DIR is not the bb clone.
- License: root `LICENSE` is GPL-2.0. Most CoA files keep a short "GNU AGPL v3" notice from the module template. Keep the notices
  (`docs/coa/README.md:17-21`). `docs/coa/README.md:30-31` calls this an "independent reconstruction"; the presence of code does not prove parity.
  (There is no root `README.md`.)

## Bronzebeard-relevant systems found in the tree
mod-coa-challenges (trials/hardcore), mod-coa-prestige, mod-worldforged-pickups/-upgrades, mod-coa-mythic-plus,
mod-coa-raid-difficulty, mod-cfbg (cross-faction BG), mod-dynamic-xp, mod-destiny-weaver (level scaling),
mod-woodworking + mod-portable-sawmill (Woodcutting/Woodworking), mod-book-of-artisans, mod-craftsmans-codex,
mod-item-recovery, mod-spellbook, mod-war-games, mod-hero-call-board, mod-treasure-keeper, mod-portablemail,
mod-scrolls-of-retreat, mod-teleport-actionbar, mod-path-to-ascension, mod-battlehorn, mod-coa-change-potions,
mod-coa-titan-scrolls, mod-ethereal-bazaar, mod-coa-lottery, mod-manastorm-endless. Also present but not classified:
mod-coa-legendary-items, mod-skinpeelerquest (`modules/mod-ascension` = historical SQL only). CoA core:
AscensionMysticEnchant*.cpp, AscensionHighRisk*.cpp, AscensionHeirloomWeaponStore.cpp, AscensionItemScaling*.cpp
(+ AscensionNativeItemScaling.cpp), AscensionQuestScaling.cpp. Client addon `client/AncientEnchantingAltars` (altar map POIs;
"Altars primarily serve Free Pick and Bronzebeard", `client/README.md:20`).
