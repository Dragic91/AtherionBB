# PvP audit: battlegrounds, rewards, vendors, ranks, world PvP (2026-11-18)

Owner: "no placeholders, no broken or purposeless stuff, everything fully perfect"; no questions while asleep. Goal: every
battleground a level 10-60 Atherion character can reach queues, pays its rewards, and every PvP vendor, quest and world
PvP objective in reach works or is consistently off. Battlemaster spawns (NPC-SERVICES-AUDIT.md), PvP reputation
(REPUTATION-AUDIT.md), quest completion (QUEST-COMPLETION-AUDIT.md) and general vendor stock (VENDOR-AUDIT.md) were
audited before and are not repeated; E06.md holds the earlier battleground work (EotS/SotA/IoC off, AV on Call to Arms
weekends only, Winter WSG/AB, Twin Peaks, Temple of Kotmogu, PvP vendor phase 2).

Core branch `bb/pvp-integrity` (worktree `E:\Bronzebeard\wt\core-pvp`, base `bronzebeard/main` 89fff69a0), commit
`bc961ac8e`. SQL in `data/sql/updates/pending_db_world/`:
- `rev_20261212_01_bb_pvp_battleground_reward_quests.sql`
- `rev_20261212_02_bb_pvp_battleground_spoils.sql`
- `rev_20261212_03_bb_pvp_battlemasters.sql`
- `rev_20261212_04_bb_pvp_mark_exchange_npcs.sql`

C++: `src/server/coa/AscensionBattlegroundRewardQuests.cpp` (bracket table) - **needs a build**.

Scenarios: `bb-pvp-battlemasters-and-mark-exchange`, `bb-pvp-battleground-spoils-open`,
`bb-pvp-level-60-battleground-rewards` (exclusive, in `clock_policy.json`). `run.py validate` and `catalog.py --check`
pass; `verify_all.py --stages source --base bronzebeard/main` PASSED (`.cache/verify-all/20261118-050155`). Build and
gameplay not run (the verify slot was held by another gate).

## Method

Live `bb_world`, SELECT only (the pending rev_202612* SQL is not applied there; rev_20261202_05 and rev_20261203_02
were read and taken into account). Server DBCs from `~/bb-runtime/run/data/dbc` (PvpDifficulty, BattlemasterList,
ItemExtendedCost, Spell). Config `~/bb-runtime/install/etc/worldserver.conf` and `modules/*.conf`. Live reference:
`ascension-data/cachedata/by-mode/warcraft-reborn` quest and item caches; the exiles CoA export for item rows.
Code paths: `BattleGroundHandler.cpp`, `BattlegroundMgr.cpp`, `PlayerGossip.cpp`, `Creature::isCanInteractWithBattleMaster`,
every `OnBattlegroundEndReward` hook (CoA, prestige, call board, Path to Ascension), OutdoorPvP EP/SI scripts.

## Check table

| Area | Checked | Defects | Fixed | Left |
|---|---|---|---|---|
| Brackets | battleground_template vs PvpDifficulty vs client BattlemasterList for WSG 489, AB 529, AV 30 (and 35/34/108/790) at 10-60 | AB: client BML min 10 and an Ascension 10-19 bracket (PvpDifficulty 136), server template MinLvl 20 | - | owner question 1 (E06-c recorded AB as 20 in the client; it is 10) |
| Queueing | `CMSG_BATTLEMASTER_JOIN` path: disables, AV weekend gate, bracket lookup, level access | none: WSG 10-60 (6 brackets), AB 20-60, AV 60 on CTA weekends; join works from the PvP frame anywhere | - | - |
| Battlemasters | 3.3 Battlemaster NPCs per capital, per-BG battlemasters (only during CTA events 18/19/20, stock), entrance-zone ones | TB Ruk Warstomper (npcflag 0) and Mosha Starhorn (gossip only) did nothing; Alliance Battlemasters (SW 2, IF 2, Darn 1) opened AV, so below 60 they showed no option and at 60 AV refused most of the week; Undercity has no Battlemaster at all (stock) | 2 + 7 templates | Undercity (owner question 2) |
| Entrance zones | WSG Gargok/Su'ura, AB Sir Maximus Adams/The Black Bride, AV Grumbol Grimhammer/Usha Eyegouge | none (spawned, phase 1, no event) | - | - |
| Honor | `Rate.Honor 1`, `hk_honor_at_level`, BG win/loss honor (30/5 kills' worth, first/last), `MaxHonorPoints 75000`, no CoA honor hooks | none (stock 3.3.5) | - | - |
| Battleground end rewards | `AscensionBattlegroundRewardQuests` + quests 90001-90012 | no level-60 bracket (live cache has 190005/190012 'Classic Battleground 60'); no 41-50 loss quest; every Battleground Spoils bag (10 items) unopenable and empty | 3 | - |
| Marks of Honor | code (`ITEM_*_MARK_OF_HONOR` unused), CoA config (no `*Mark*` key besides Bloodforged Marks of War), loot/vendor/quest/spell_dbc sources of 20558/20559/20560 | no source at all (stock 3.3.5: removed); 50+ mark quests have no giver (unreachable, consistent) | - | owner question 3 |
| Mark consumers | vendors whose ItemExtendedCost needs 20558-20560 | Horde Warbringer 15350 / Alliance Brigadier General 15351 (6 + 6 spawns): only stock = Commendation of Service for one mark | 2 (vendor + quest flags off) | - |
| PvP vendors | 45 spawned vendors with ExtendedCost + gossip lists of Thorne/Korgash/Vik Smalls/Hadwin/Krogash (1,566 rows): honor/arena/item costs, item exists, RequiredLevel <= 60 | none: all honor or arena points; 12135-12139 upgrade bases sold by Thorne/Korgash; no RequiredHonorRank item sold | - | - |
| Arena points | sources: rated solo queue wins, `RewardWinnerArenaFirst 25` (random BG), BG reward quests | none | - | - |
| PvP ranks/titles | `RequiredHonorRank`, `PLAYER_FIELD_..._PVP_RANK`, CoA/modules | no Classic rank system exists anywhere; no vendor item needs a rank; CoA rated titles only | - | War Veteran vendors (VENDOR-AUDIT) |
| BG quests | 218 quests in sort 2597/3277/3358/-25: givers, enders, spawns (AV NPCs spawned by `BG_AV_StaticCreatureInfo`), required items, disables | none newly broken: mark quests have no giver; AB crate/mark chain and AV Proving Grounds/insignia chain already disabled or gated by a disabled prerequisite (rev_20261203_02); AB/AV credit by battleground code | - | AV stock gaps (observation 2) |
| World PvP | outdoorpvp_template, EP towers (capture GOs 181899/182096-182098, banners, credit NPCs 17689-17698), SI (geysers 181598 x16, triggers 4162/4168, credit NPCs 17090/18199, quests 9419/9422) | none: both enabled, stock data intact | - | Wintergrasp (observation 4) |

## Fixes

| Id | What | Before -> after | Source |
|---|---|---|---|
| quests 190005, 190012 | 'Classic Battleground 60 (Win/Loss)' | missing -> present; reward table lists them for level 60 (C++) | warcraft-reborn questcache: MinLevel 60, Spoils 1175640/1675640, Arena Points 500/200, Runes 1000/400 |
| quest 90011 | 'Classic Battleground 41-50 (Loss)' | missing (bracket loss = 0) -> Spoils 1675639, 400 Runes, XP difficulty 3, no AP | **INFERRED**: the bag 1675639 (@40-49@) is in the live item cache; values from the neighbouring loss quests |
| items 1175636-1175640, 1675636-1675640 | Battleground Spoils | no openable flag, no contents (live filled them server side, unrecorded) -> openable, money only: win 2000/5500/11000/19500/25000, loss a third (667/1833/3667/6500/8333) | **INFERRED**: one Classic Mark of Honor turn-in per bracket (stock quests 8290/7788/7871/7872/7873); loss = 1 mark vs 3 |
| 34976 Ruk Warstomper, 34978 Mosha Starhorn (Thunder Bluff) | battlemaster | npcflag 0 / 1, no battlemaster_entry -> 1048577, menu 10605, Random Battleground 32 | **INFERRED** from Karg Skullgore 34955 (Orgrimmar) |
| 34986, 34988, 34989, 34991, 34997, 34998, 35007 (Alliance Battlemasters) | battlemaster_entry | AV 1 (level 60, CTA weekends only) -> Random Battleground 32 | **INFERRED** (Horde ones are 32 in stock) |
| 15350 Horde Warbringer, 15351 Alliance Brigadier General | npcflag | 131 (gossip, quest, vendor of marks-only stock) -> 1 (greeting); npc_vendor rows kept | **INFERRED**; no mark source exists |

## Observations (not changed)

1. 346 items carry the container trigger 93461 without the openable flag (other systems; only the 10 PvP bags fixed).
2. Alterac Valley stock AzerothCore gaps: no Frostwolf Stable Master 13616 / Wolf Rider Commander 13441 (Horde 'Empty
   Stables'/'Ram Hide Harnesses' unreachable while the Alliance ones work), wing commanders Jeztor/Mulverick/Vipore/
   Ichman, Teravaine/Garrick, Ryson, Zinfizzlex and the explosives experts are not spawned; their quests are simply not
   offered. No AV position source; E06-a keeps stock AV.
3. Battleground Spoils descriptions are the raw Ascension markers ("@10-29 Win@"), as the live cache sent them.
4. `Wintergrasp.Enable = 1` and the Outland/Northrend OutdoorPvP scripts run on the level-60 realm; nobody can reach
   them, harmless (config, not data).

## Owner questions

1. **Arathi Basin from level 10?** The client BattlemasterList says AB min level 10 and Ascension added a 10-19 AB bracket
   (PvpDifficulty 136), so the PvP frame offers AB at 10-19, but `battleground_template` 3 says 20 and the join is
   refused. E06-c assumed the client said 20. Lower MinLvl to 10 (live-like) or keep Classic 20?
2. **Undercity Battlemaster.** Deathstalker Fane 34983 / Misery 34985 exist as templates but are spawned nowhere (stock).
   Spawn one at an INFERRED post in the War Quarter, or keep the PvP frame route?
3. **Marks of Honor.** Nothing awards them (stock 3.3.5). Atherion's battleground gear costs honor/arena points only, so
   marks would only feed the 3.3.3 exchange (1 mark -> Commendation of Service -> 185 honor). Turning on the Classic
   rule (win 3, loss 1 of the battleground's mark) would add about +555/+185 honor per match at 60, more than the
   current win bonus. Keep them off (done: exchange NPCs closed), or enable marks as an honor/economy change?
4. **Battleground Spoils contents.** Money is a placeholder-free INFERRED choice; if a live source turns up (or you want
   gear/cosmetics), replace the money with loot rows.

## In-game checks for the owner

| What | Where | Correct |
|---|---|---|
| Ruk Warstomper / Mosha Starhorn | Thunder Bluff battlemaster post (-1384, -85) | "I would like to go to the battleground." opens the battleground list |
| Alison Devay | Stormwind (-8408, 227), level 10-59 character | the same option shows and opens the list |
| Horde Warbringer | Orgrimmar (1991, -4797) | greeting only, no mark exchange |
| A level-60 battleground | any | win: one Battleground Spoils + 500 Arena Points + 1000 Runes; loss: Spoils + 200 AP + 400 Runes; right-click opens the bag (2g 50s win, 83s loss) |

## Decisions taken while the owner slept (2026-11-18)
- Level-60 and 41-50-loss battleground reward quests added (cache / INFERRED); Battleground Spoils pay money (INFERRED).
- Thunder Bluff and Alliance Battlemasters made functional (Random Battleground), mark exchange closed.
- Marks of Honor stay unawarded (owner question 3); AB minimum level unchanged (owner question 1).

## Overnight decisions (2026-11-18, owner asleep, cautious choice)

- Arathi Basin stays at level 20 (server value; live minimum not proven).
- Undercity: no battlemaster spawn source; the PvP window queues for every battleground, left as is.
- Marks of Honor stay unawarded (stock 3.3.5; turning them on is an economy change).
- Battleground Spoils pay money (INFERRED amounts, see rev_20261212_02).
