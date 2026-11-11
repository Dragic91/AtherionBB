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
