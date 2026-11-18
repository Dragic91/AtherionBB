# Game events audit (2026-11-18)

Owner: "nothing placeholder, nothing that does not work, nothing without a purpose".
Scope: `game_event` and its tables (holidays, seasonal and recurring world events, Darkmoon Faire, Fishing
Extravaganza, Call to Arms, CoA/Ascension custom events 191-199). Earlier audits are not repeated: vendors
(VENDOR-AUDIT.md, VENDORS-empty.md), quests (QUEST-COMPLETION-AUDIT.md), Blood Bowl 199 (E07.md), Call to Arms
(OWNER-DECISIONS P19-PVP-b/g), holiday boss levels (CA-9/CA-10).

Core branch `bb/game-events` (worktree `E:\Bronzebeard\wt\core-events`, base `bronzebeard/main` c435998f7e), commit
`ac02c1e156`. SQL in `data/sql/updates/pending_db_world/`:
- `rev_20261215_01_bb_events_clock_times.sql` (GE-1)
- `rev_20261215_02_bb_events_scourge_invasion_dangling_spawn.sql` (GE-2)

Scenarios: `apps/coa-gameplay-test/scenarios/bb-events-fishing-extravaganza-crew.json`,
`bb-events-scourge-invasion-sever-single.json`. `run.py validate` and `catalog.py --check` (4833 scenarios) pass;
`codestyle-sql.py --files` passes. All 38 GE-1 guards match exactly one live row (`SELECT COUNT(*)` per guard = 1),
the GE-2 row exists (count 1). **Not applied, built or run**: the gameplay slot is busy, `verify_all.py` is pending.

## Method

- Live `bb_world` (SELECT only). It lacks the pending SQL from rev_20261201 on; those files were read and
  cross-checked (rev_20261202_05, rev_20261205_04/05 already clean their own game-event rows; the creature deletes in
  rev_20261202_04, rev_20261206_01..03, rev_20261209_01 hit no `game_event_creature` row).
- Running worldserver: console `event activelist` (2026-11-18 12:4x CET), `Server.log` / `Errors.log` of the
  2026-11-18 11:24 start (`Loaded 191 Game Events`, `Loaded 100 Holiday Dates (100 dynamic, ...)`).
- Code: `GameEventMgr.cpp` (load, `SetHolidayEventTime`), `HolidayDateCalculator.cpp` (dynamic holiday dates),
  `go_scripts.cpp`, `npcs_special.cpp`, `zone_elwynn_forest.cpp`, smart_scripts with event_type 68/69.
- Sources for expected values: AzerothCore `data/sql/base/db_world/game_event.sql` (stock rows), the CoA world package
  `data/coa-world/coa-world-20260912.zip` (`game_event.sql`), server DataDir `LFGDungeons.dbc`,
  `refs/parity/P19-quests.tsv` (holiday quests seen in the live Warcraft Reborn quest cache: Darkmoon Faire,
  Midsummer, Brewfest, Hallow's End candy buckets, Pilgrim's Bounty, Noblegarden, so the holidays ran on live).
- Config: `Event.Announce = 0` (no event announcements reach players).

**Reachable** = on map 0/1 or a Classic instance; an event whose spawns are only on 530/571/580 shows players nothing.

## Findings by class

### Fixed (confirmed defects)

| Id | Finding | Evidence | Fix |
|---|---|---|---|
| GE-1 | Every fixed-date `game_event` row from the CoA package runs **3 hours early**. 38 recurring rows affected: 6, 14, 15, 16, 25, 33, 34-45, 52, 62, 63, 64, 67, 68, 69, 73, 74, 78, 79, 80, 81, 82, 85, 86, 87, 88, 89, 90 | Package and live rows = stock row - 3 h for all 158 dated stock rows (none differs otherwise) (e.g. 15 Fishing Pools `2016-10-30 11:00` vs stock `14:00`; 34-45 Brew of the Month start `21:01` on the last day of the previous month vs stock `00:01` on the 1st; 88 Evening 15:00 vs 18:00; 89 Leprithus 17:00 vs 20:00; 25 Pyrewood 18:00 vs 21:00). The worldserver reads `UNIX_TIMESTAMP(start_time)` in the MySQL SYSTEM zone (CET), the same zone the process uses | restore the stock times, each UPDATE guarded on the shifted value. Left alone: holiday-dated rows (start from Holidays.dbc, incl. CTA 18-21/53/54), rows that never run or run for good (13, 17, 22, 27-32, 46-49, 55-61, 65, 66, 75, 76, 101-190) and CoA/BB rows 191-199 (written by pending SQL in local time, not shifted) |
| GE-2 | Dangling `game_event_creature` (event 120, guid 248653) | `Errors.log`: "`game_event_creature` contains creature (GUID: 248653) not found"; rev_20261007_97 deleted Sever 14682's spawn 248653 and placed him permanently at guid 9970190 (SFK) | delete the row |

Scenarios: `bb-events-fishing-extravaganza-crew` (event 62 off: no Riggle Bassbait/Jang on the Booty Bay pier;
on: both stand there). The harness forces events regardless of date, so the GE-1 schedule itself is proven by the
SQL guards plus in-game check 1. `bb-events-scourge-invasion-sever-single` is a guard (one Sever in SFK with event
120 off and on); the dangling row could spawn nothing, so it is not a before/after discriminator.

### Working as designed (no change)

- **Holiday schedule**: holidays 1, 2, 7-12, 24, 26, 50, 51, 72 and the DMF/Brewfest building stages get dynamic
  dates (HolidayDateCalculator, 100 dates); no "Missing date" errors. Integrity: no event spawn without a template,
  no orphan GO/vendor/npcflag/quest rows, every `game_event_*_quest` giver exists; only GE-2 dangled.
- **Active now** (`event activelist`): 16 Gurubashi (2 h of 3, Short John Mithril SmartAI on event 16), 27 Gri'lek
  (permanent on purpose, rev_20261102_94, live captures), 35 Brew of the Month Nov, 60 Arena Season 8 (config),
  79 Diurnal fishing, 103-115/119 Sun's Reach / SWP world-event phases (map 530/580, invisible), 193 Prestige daily
  (A11), 196 Blackmarket Artisan rotation (pool 970000), 197/198 PvP vendors (release stage, PVP-AUDIT). None is
  active by mistake.
- **Vendors**: every event vendor on maps 0/1 has stock; 197/198 vendors use gossip lists (VENDORS-empty.md);
  TAR pedestals (event 31) and Argent vendors (17/130) never run.
- **Quests** (745 event quests checked: seasonal + event giver tables): every holiday quest a <= 60 player can take on
  maps 0/1 has a reachable ender, except stock patterns: Children's Week classic quests end at the summoned orphan,
  Lunar Festival 8862-8882 end at Valadar Starsong with no starter (stock AzerothCore has none either), old 2.x LitA
  quests are chained behind unobtainable ones. Outland/Northrend candy buckets, bonfires, elders and orphan chains
  stay unreachable with their maps. Pink Elekks 11118/11120 were disabled before (rev_20261203_02).
  Midsummer "Unusual Activity" 11886 is a Zoram Strand (Ashenvale) beacon quest: reachable, in-game check 4.
- **Holiday bosses**: LFGDungeons.dbc Headless Horseman 285 min 60, Direbrew 287 min 60, Crown Chemical 288 min 60
  (CA-9 keep); **Ahune 286 min 70, Slave Pens 547** - not queueable at 60, so Outland stays closed.
- **Fishing Extravaganza** 14/15/62/90: Riggle Bassbait (npc_riggle_bassbait), Jang, Fishbot, pools and the
  event-90 turn-in conditions are present.
- **Hallow's End candy buckets** (47 on maps 0/1) stand 1.7-7 yards from their innkeeper (Astranaar 25 yd), including
  the CoA Goldshire and Stormwind.
- **Darkmoon Faire Mulgore** (5/71): 31 NPCs, 136 GOs, all 20 turn-in quests, ticket redeemer and card decks spawned.

### Observations (no fix in this branch)

| Id | Observation | Why not fixed |
|---|---|---|
| GE-3 | Darkmoon Faire runs only in Mulgore (Jan/Apr/Jul/Oct). Elwynn 4/23 was turned off by CoA (rev_20260929_93: "its tents stand in the new town hall"); Terokkar 3/77 (Feb/May/Aug/Nov) is Outland-only | moving a faire would invent a site; owner decision candidate |
| GE-4 | `go_darkmoon_faire_music` (one GO per faire, Mulgore included) requires all three DMF holidays at once (`!A \|\| !B \|\| !C`), so the faire music never plays | C++ (`src/server/scripts/World/go_scripts.cpp` ~727), stock AzerothCore bug; outside this SQL-only branch. Fix: `&&` between the three checks |
| GE-5 | Outland/Northrend-only events: 3, 77 (DMF Terokkar), 33 Minigob, 47 BlizzCon, 48/49 Wintergrasp, 63/64 Kalu'ak derby, 65/66 Venture Bay, 67-69 AT, 82/86 Shattrath, 92 Cold Wind, 97, 98, 101-119 | invisible (no spawns on 0/1, no announcements, LFG gated); stock rows kept |
| GE-6 | Stock end dates 2029-12-31 / 2030-12-31 on the recurring events (Brew of the Month, Fishing, Gurubashi, Hourly Bells, Children of Goldshire, ...) | 4 years out; stock data. Extend before 2030 |
| GE-7 | Weekly/daily event windows are epoch-based, so in summer (CEST) they run one wall-clock hour later than in winter | stock GameEventMgr behaviour |
| GE-8 | Never-running stock events: 13 Elemental Invasions, 22 AQ War Effort (131-190), 17/120-130 Scourge Invasion (internal), 31 Arena Tournament, 28-30 Edge of Madness, 32/46/61 ended | kept; earlier audits already treat 17/31/130 as never |
| GE-9 | CoA events 194 (Darkmoon S10 Wildcard) and 195 (CoA class trainers) never start on wcr | intended; PLACEHOLDER-AUDIT / WORLD-OBJECTS-AUDIT |

## Decisions

- GE-1: restore the AzerothCore clock times (stock data is the expected value; the 3-hour shift is a dump time-zone
  artifact, identical on every row including ones CoA never edited). Not INFERRED: the values are the stock rows.
- GE-2: delete the dangling row.
- GE-3..GE-9: keep; GE-3 and GE-4 are listed for the owner.

## In-game checks (after deploy)

1. `.event info 15` / `.event info 34`: next Fishing Pools start is a Sunday 14:00, Brew of the Month December
   starts 2026-12-01 00:01 (before the fix: Sunday 11:00 and 2026-11-30 21:01).
2. Sunday 13:00-17:00 at Booty Bay pier: Riggle Bassbait, Jang, Fishbot 5000; pools 14:00-16:00; Master Angler
   turn-in until 17:00.
3. Restart: `Errors.log` no longer shows the GUID 248653 `game_event_creature` line.
4. Midsummer (or `.event start 1`): take "Unusual Activity" 11886 from an Earthen Ring Elder at a capital bonfire, use
   the beacon at Zoram Strand, the Earthen Ring Guide appears and accepts the turn-in; "Striking Back" follows.
5. Children of Goldshire (event 74, 07:00 daily after the fix): the children walk through the CoA Goldshire layout
   without sticking in walls.
6. Darkmoon Faire Mulgore (`.event start 5`): no faire music (GE-4 confirmed or refuted).

## Follow-up (2026-11-18)
- GE-4 fixed: `go_darkmoon_faire_music` now plays while any of the three faire holidays is active (`&&` of the negations; bb/game-events 409d0b6c40). No gameplay scenario can observe SMSG_PLAY_MUSIC; in-game check 6 covers it (the Mulgore faire plays its music).
- GE-3 decision: keep the Mulgore-only faire (no source for another site).
- Merged into batch 6 (bb/content-audit-6).
