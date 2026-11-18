# Travel services audit (2026-11-18)

Scope: what players on maps 0 and 1 use to travel and recover. That means flight paths, graveyards and spirit
healers, innkeepers and hearth binding, auction houses, banks and mailboxes. NPC-SERVICES-AUDIT.md and
WORLD-OBJECTS-AUDIT.md already covered the per-NPC flag and gossip checks. This audit does not repeat them. It goes
further on the taxi graph, on graveyard coverage per terrain cell, on tavern triggers and on town coverage.

Core branch `bb/travel-services` (worktree `E:\Bronzebeard\wt\core-travel`, base `bronzebeard/main` c435998f7e), commit
`57edf35149`:
- `data/sql/updates/pending_db_world/rev_20261214_01_bb_travel_ashenvale_4331_graveyards.sql`
- `apps/coa-gameplay-test/scenarios/bb-travel-ashenvale-4331-graveyard.json`

`run.py validate`, `catalog.py --check` and `codestyle-sql.py --files` pass. The SQL is **not applied**, and
`verify_all.py` / the gameplay stage did **not run**, because the release gate holds the slot.

## Method

- **DB:** live `bb_world`, SELECT only. Every `rev_202612*` pending file on `bronzebeard/main` (up to
  rev_20261212_04) is already in its `updates` table.
- **DBCs:** the server DataDir `~/bb-runtime/run/data/dbc`, read with a scratch WDBC reader: TaxiNodes, TaxiPath,
  TaxiPathNode, AreaTable, AreaTrigger, WorldSafeLocs, FactionTemplate, AuctionHouse and CreatureDisplayInfo.
- **Terrain areas:** I read the area grid of every server `.map` tile of maps 0 and 1 (`~/bb-runtime/run/data/maps`,
  1,709 tiles). I checked the reader against known points: the Stormwind, Orgrimmar, Booty Bay, Ironforge and
  Thunder Bluff nodes.
- **Code:**
  - `ObjectMgr::GetNearestTaxiNode`, `DBCStores` (taxi masks), `PlayerTaxi::InitTaxiNodesForLevel` and `TaxiHandler`;
  - `Graveyard::GetClosestGraveyard` / `GetDefaultGraveyard` and `Player::RepopAtGraveyard`;
  - `Player::PrepareGossipMenu` (an empty default menu falls back to menu 0) and
    `AuctionHouseMgr::GetAuctionHouseEntryFromFactionTemplate`;
  - in the CoA component, `AscensionFeatherOfAncients.cpp` and `AscensionFlightMasters.h`.
- **Team test:** "Friendly to a team" means that the FactionTemplate enemy group and enemy list exclude that team.
  This is the same test as the earlier audits.

## Findings

| Id | Area | Finding | Class | Action |
|---|---|---|---|---|
| T-F1 | Flight masters | 71 flight-master spawns on 0/1. Each one's team node (the core's nearest-node rule) is within 9 yd, except the two below. Every master's menu offers the taxi option: either its own option 4, or 4 empty menus (Grisha, Vhulgra, Georgia, Timothy Cunningham) that fall back to menu 0 option 2. No condition hides a taxi option | works | – |
| T-F2 | Taxi paths | I checked every TaxiPath from a node a master serves. All have TaxiPathNode points and stay on map 0/1, except the paths to Alterac Valley (map 30), Shattered Sun (530, needs level 68), Zul'Aman 205 and Acherus 315. No Atherion player can learn those destination nodes. The core flies only through known nodes (`TaxiHandler.cpp:186`) | works | – |
| T-F3 | Feather of Ancients | Item 977025 / 134989 (sold in the Atherion shop, `rev_20261120_02`) teaches every node in `sOldContinentsNodesMask` that has a master. That mask includes Silvermoon 82 and Tranquillien 83 (map 530). With 83 known, Georgia at Light's Hope (node 68) offers TaxiPath 766 to Tranquillien (cost 1020), plus Silvermoon through 83. The path crosses into map 530. An expansion-0 session (`Account.DefaultExpansion = 0`) is refused at that map switch (`Player::TeleportTo`, `Player.cpp:1511`), and that happens mid-flight in `HandleMoveSplineDoneOpcode`. Alliance learns Blood Watch 93 and Exodar 94, but no map 0/1 path reaches them | **confirmed defect** (Horde) | **Not fixed: needs C++** (see Decisions) |
| T-F4 | Scadeald | Gryphon Master Grisalda 164175 (faction 35) serves node 420 Graysky. TaxiNodes.dbc has no Horde mount for 420 or 421 Dun Kazad (Alliance mount 267749 only). A Horde player at Grisalda gets the quest node 419 and no flights | uncertain (client DBC; live used the same DBC) | none (already noted in NPC-SERVICES-AUDIT) |
| T-F5 | Grimwing 29480 | Stands at Acherus node 315 (DK mount 32981). No Atherion player can reach Acherus | works (unreachable) | – |
| T-F6 | Nodes without a master | Quest, flavour and "CC Prologue" nodes, the Moonglade druid paths, the EPL tower nodes 84-87 and the cost-0 starting hops 343-417 have no master | works (as NPC-SERVICES-AUDIT) | – |
| T-F7 | Taxi mounts | Every mount creature on 0/1 nodes has a model in CreatureDisplayInfo.dbc. This includes the Scadeald Riding Gryphon 267749 → 142836 | works | – |
| T-G1 | Graveyards | Ashenvale cells at x 2200-2266, y -66 to -34 (map 1) carry area **4331** "Ashenvale". That is a second AreaTable zone, not 331, and it had no `graveyard_zone` row. A ghost released there went to the default graveyard: Westfall 4 (Alliance) or Crossroads 10 (Horde) | **confirmed defect** | **Fixed**: rev_20261214_01 links 4331 to graveyards 92/512/1426/1427 (the links 331 already has) |
| T-G2 | Graveyards | Stormwind City cells around (-8370, 235) and a Valley of Heroes cell near (-9050, 383) carry areas **6292** and **7486**. Neither is in AreaTable.dbc. `LoadGraveyardZones` rejects a link to a zone missing from the DBC, so SQL cannot fix this. 24 spawns stand there (Stormwind guards and others). The Stormwind WMO may override the terrain area | uncertain (map/DBC data) | in-game check 2 |
| T-G3 | Graveyards | Inland terrain cells with area **0** on map 1: Palemane Rock in Mulgore (-2370, 450), Boulderslide Ravine in Stonetalon (-40, 400) and Marshal's Refuge in Un'Goro (-6030, -1020); on map 0, one at the Tainted Scar (-12628, -2319). There are 85 + 1 spawns, mostly cave interiors, where the WMO area probably applies. A death at area 0 / zone 0 uses the default graveyard | uncertain (map data, not SQL-fixable) | in-game check 3 |
| T-G4 | Graveyards | The Great Sea (214, 332), the Forbidding Sea (308), Gillijim's Isle (408), Hyjal (616) and the map-0 Quel'thalas (2037) have no link. Stock AzerothCore has none either. The seas send a drowned ghost to the default graveyard. Gillijim's Isle has no spawn. Hyjal and the map-0 Quel'thalas have 1 object each and are closed areas | works as stock / uncertain | – |
| T-G5 | Spirit healers | Every graveyard on 0/1 that a `graveyard_zone` row uses for a team has a Spirit Healer 6491 within 30 yd (176 spawns, all faction 35, npcflag 16385, menu 83 "Return me to life."). The exceptions are GM Island and the battleground exit points: WSG 809/810, AV 829/830 and AB 891/892, as in stock. Graveyard 829 (AV Alliance exit) is also linked to Western Plaguelands in stock data | works / stock | – |
| T-I1 | Innkeepers | 58 innkeepers on 0/1. Each has the inn option (its own option 8 or menu 0) and food/drink in `npc_vendor`, except Shakari | works | – |
| T-I2 | Tavern triggers | 122 `areatrigger_tavern` rows. Each one on 0/1 has a friendly innkeeper within its radius, except rest-only spots that have no inn in stock either: Nesingwary's camp 98, Strahnbrad 178 and the capital "backup rest" triggers 2786/3547/4769. All 8 Pale Reach inns have their own trigger (5851-5858) | works | – |
| T-I3 | Shakari the Innkeeper 161806 | Zeb'Goro (Valley of Trials, CoA content), npcflag 65537 (no vendor flag), so the "browse goods" option of menu 1290 is hidden. She has no stock and no tavern trigger. The CoA export (`exiles-db-export` 2026-09-13 `npc_vendor`) has no list for her either; the live BB cache has her | uncertain (CoA built her without goods) | not changed; Razor Hill's inn is close |
| T-I4 | Inn towns | Flight towns with no innkeeper (Thorium Point, Refuge Pointe, Morgan's Vigil, Bloodvenom Post, Moonglade, etc.) have no inn in stock data either | works | – |
| T-M1 | Mailboxes | 110 type-19 mailboxes on 0/1, all phase 1 and not event-gated. Every inn has one within 120 yd, except the three towns below | works | – |
| T-M2 | Mailboxes | **Nivelarn** (Pale Reach, Dalignir 164380: nearest mailbox 315 yd) and **Namarien Sanctuary** (Pale Reach, Innkeeper Aleorina 164295: 497 yd) have none. The other Pale Reach mailboxes were placed from the owner's `.gps` (rev_20261108_93/98/9903/9908). No source gives a position for these two | uncertain (no position source) | owner placement, in-game check 4 |
| T-M3 | Mailboxes | Tavern of Time (Alexston Chrome, Caverns of Time) and Zeb'Goro (Shakari) have no mailbox nearby | uncertain (TBC dungeon hub / CoA town) | – |
| T-B1 | Banks / AH | Every capital has a banker and an auctioneer within 350 yd of the inn: Stormwind 47/44, Ironforge 138/116, Darnassus 346/281, Orgrimmar 58/42, Thunder Bluff 40/106, Undercity 40/19. The goblin towns serve both teams: Booty Bay, Gadgetzan and Everlook have a bank and an AH; Ratchet has a bank and, as in stock, no AH. Every banker and auctioneer menu has option 9 / 13 or falls back to menu 0 | works | – |
| T-B2 | AH mapping | `AllowTwoSide.Interaction.Auction = 1` (E05), so every auctioneer opens the neutral house. AuctionHouse.dbc gives every house the same 8 % deposit and 5 % cut, so the shared house costs no more | works (by design) | – |

Totals: 2 confirmed defects (1 fixed by SQL, 1 needs C++), 8 uncertain, the rest works.

## Decisions taken while the owner slept (2026-11-18)

- **T-G1 fixed by SQL:** area 4331 links to the Ashenvale graveyards (same rows as zone 331, stock comments).
- **T-F3 not fixed:** the brief allows only SQL fixes, and no SQL row controls what the Feather teaches.
  `AscensionFlightMasters::Served()` takes any master spawned within 40 yd of a node, including the map-530 masters
  Skymaster Sunwing and Skymistress Gloaming. Removing those Outland spawns would damage Stage 2.
  - The CoA scenario `feather-of-ancients.json` asserts on purpose that the Feather teaches Tranquillien 83 ("sits on
    map 530 but belongs to Azeroth").
  - The fix this audit proposes is in `item_ascension_feather_of_ancients::OnUse`: skip a node whose
    `sMapStore` entry has `Expansion() > player->GetSession()->Expansion()`. That scenario would then become
    expansion-aware.
  - **Owner/controller decision.** Until then, a Horde Feather user must not take Light's Hope → Tranquillien.
- **T-I3 not changed:** CoA gave Shakari no goods and no rest trigger. Inventing a list is not needed for a working
  bind.
- **T-M2 left:** no position source exists for these two mailboxes, so neither is placed.

## Scenario for the focused verify

- `bb-travel-ashenvale-4331-graveyard`. An Alliance level-20 player at (2233, -50, 161) on map 1 has zone 4331
  (control). After death and release, the ghost stays on map 1 within 30 yd of Astranaar graveyard 92, beside
  Spirit Healer 40578.

## In-game checks (owner)

1. **Ashenvale, west of Astranaar** (2233, -50): die and release. The ghost appears at the Astranaar graveyard, not in
   Westfall or the Barrens.
2. **Stormwind** (-8370, 235) and **Valley of Heroes** (-9050, 383): die there with an Alliance character. Release
   should go to a Stormwind or Elwynn graveyard. Westfall means T-G2 is real.
3. **Boulderslide Ravine** (Stonetalon), **Palemane Rock** (Mulgore), **Marshal's Refuge** (Un'Goro): die inside and
   release. A local graveyard means T-G3 is a non-issue (the WMO area applies). Crossroads or Westfall means it is real.
4. **Pale Reach**, Nivelarn and Namarien Sanctuary: if live had a mailbox by the inn, stand on it and send `.gps`. It
   becomes a gameobject 2310437 row like rev_20261108_93.
5. **Light's Hope Chapel**, a Horde character: use a Feather of Ancients and talk to Georgia. Tranquillien and Silvermoon
   are listed: T-F3. Do not take the flight on a character you need.
6. **Scadeald, Graysky**, a Horde character: Grisalda shows no flights (T-F4, matches the DBC).

## Follow-up (2026-11-18)
- T-F3 fixed in C++ (bb/travel-services 8f3becfa89): `item_ascension_feather_of_ancients` skips a node whose TaxiNodes map needs a higher expansion than the session (`MapEntry::Expansion() <= WorldSession::Expansion()`, the same rule `Player::TeleportTo` applies). A Classic account no longer learns Silvermoon 82 / Tranquillien 83; the CoA `feather-of-ancients` scenario (WotLK test account) is unchanged. Scenario `bb-travel-feather-of-ancients-classic-account`.
- Batch 6 = bb/content-audit-6 (batch 5 + travel-services), focused verify unit fv-audit6 queued after gate 26.
