# External data sources: live-server data published after the shutdown

Researched 2026-11-11. Covers public GitHub repos and a few web sources that hold data captured from Ascension's
live realms: WDB caches, SavedVariables, scrapes, DB exports and protocol notes. It does not cover client files, MPQs,
executables or client mirrors. Those were not downloaded or linked; see "Excluded" at the end.

Row IDs refer to `docs/feature-inventory.md`. **Realm scope** says which realm the data comes from:
**BB/WCR** = Bronzebeard - Warcraft Reborn, **Asc-other** = other Ascension realms (Area 52 Free-Pick, Elune S9,
Season 10, Wildcard...), **CoA** = Conquest of Azeroth (Rexxar/Vol'jin). Every source is a community snapshot, not
the live server. Under `.agents/rules/general.md` in the core, a value taken from one needs its source, its date and
the owner's approval before it goes into the core.

Local copies are in `E:\Bronzebeard\refs-data\<owner>__<repo>\`, outside the git repo. Only data files were
fetched. No code from them was run. My own scripts, kept outside those folders, checked the downloaded cache files
against the publisher's SHA-256 manifest.

## Best sources (ranked for Bronzebeard)

| # | Source | Why |
|---|---|---|
| 1 | **hertigservices/ascension-data, `cachedata/*/warcraft-reborn/`** | Real WDB caches from Bronzebeard clients, kept apart from other modes: 13,137 creatures, 10,867 gameobjects, 79,285 items, 2,849 quests, 921 NPC gossip texts and 100 page texts. 607 submitted files, captured 2025-10-30 → 2026-09-04 (shutdown day). Best source for C01–C05, B01/B02 (scroll items), F01, G04. **Downloaded.** |
| 2 | **hertigservices/ascension-data, `cachedata/lootcollector/`** | 3,117 pickup pins tagged `warcraft-reborn` (1,603 Worldforged items and 1,514 Mystic Scrolls), with zone, map and server X/Y. Read from players' LootCollector SavedVariables. Best source for C02, and for where B01/B02 scrolls are found. **Downloaded.** |
| 3 | **stumpergamer-jpg/bronzebeard-mystic-enchants-tracker** | Bronzebeard-only Mystic Enchant list: 491 ME name → spell-ID pairs (Reborn-range IDs such as 1180430 and 1398218), 379 tooltip texts, class and faction, zone, and video or map location hints. GPL-3.0. Best source for B01 and B03. **Downloaded.** |
| 4 | **Xurkon/Questie-X-AscensionDB, `Bronzebeard/`** | Bronzebeard custom NPCs with spawn coordinates per zone, objects, items and quests (about 190 NPC, 96 object, 80 item and 123 quest records). Includes the "Beginner's Book of Ascension" NPC 75118 (G03). Helps C01, G03, G04 and M01. **Downloaded.** |
| 5 | **hertigservices/Ascension_preservation, `reference/` + `docs/`** | Ascension opcode tables (custom opcodes 0x051E+, CA/Mystic/M+ requests), wire specs and a handler map. Same client for every realm, so it applies to BB too. Helps Z01, Z03 and A11, and checks the CoA extension-opcode handling. MIT. **Downloaded (text only).** |
| 6 | **ascension-data `cachedata/mapdata/` + `sources.tsv`** | Which server map IDs other operators extracted, with DBC row counts, and per-file provenance (realm, mode, date, build). Helps M05/M06 and shows which submissions are Bronzebeard. **Downloaded.** |
| 7 | **Tareksoh/Worldforged-data** (also republished as ascension-data `supplemental/worldforged/`) | 5,703 Worldforged pins and 1,973 items, plus the 7-tier upgrade ladder (Base, Lvl 60, ZG, MC, BWL, AQ40, Naxx). The ladder fits Bronzebeard's Classic+ progression, but the realm is not stated per row. C02 and F01. Not downloaded; WCR pins are already in #2. |
| 8 | **firstoni-dev/ascension-extensions-reconstruction** (fork: jealous-sound/…) | Rebuilds Extensions.dll function by function: 1,277 Lua natives, 530 packet handlers, `docs/DLL_REFERENCE.md`. Explains the client half of every custom system. Z03 and launcher (P16). MIT. Not downloaded (code). |
| 9 | **hertigservices/ascension-data `supplemental/exiles-db-export/`** (also DealsBeam/ascension-db SQL) | 6.19M-row PostgreSQL export of db.exil.es: spells, creatures, spawns, loot. **CoA, not BB.** Use it only to compare shared rows: stock creatures and spawns, Reborn spell rows present in the shared DBC. C03, C04 and C05 as a secondary check. |
| 10 | **azerothhub.com** ("Bronzebeard Maps", web, live) | Bronzebeard interactive map, Mystic Enchant database and Worldforge locations. Web only, no export found. Cross-check for B01/B03/C02. |

No public **packet captures or sniffs** of Bronzebeard were found. The only captured world-packet samples are the
tiny `reference/world-opcode-samples/*.bin` files in Ascension_preservation, which are unhandled-opcode probes from
a CoA client. No **db.ascension.gg scrape** that is Bronzebeard-specific was found either: `db.ascension.gg` no
longer resolves, and the only scraper (NotYourAverageGamer, achievements) is archived and holds no data.

---

## Per-source detail

### 1. hertigservices/ascension-data
| Field | Value |
|---|---|
| URL | https://github.com/hertigservices/ascension-data (search UI: https://ascension-db.ascension-archive.workers.dev/) |
| Owner | hertigservices (also maintains Ascension_preservation, azeroth-control, a CoA core fork) |
| Last updated | 2026-11-07 (cache release `data-cache-e42f13eae087d0d4f5c5`) |
| Data | Merged community WDB caches (5,902 submitted files), with views per mode and per locale, raw lossless packs, `sources.tsv` provenance, merged addon SavedVariables (`lua/`), LootCollector pins, map/DBC inventory, and supplements (Exiles DB mirror and export, BisBeard planner, CoA-Databank, Worldforged, client DBC diffs, NPC zone claims) |
| Realm(s) | **BB/WCR:** mode `warcraft-reborn`; `sources.tsv` lists 269 files from "Bronzebeard", 328 from "Unknown realm / Warcraft Reborn" and 10 more. Also CoA (alpha/beta/ptr/live), Free-Pick, S9, S10 Freepick/Wildcard, stress-test, unknown. Supplements are CoA. |
| WCR record counts | creaturecache 13,137 · gameobjectcache 10,867 · itemcache 79,285 · itemnamecache 1,784 · npccache 921 · pagetextcache 100 · questcache 2,849 |
| Size | Repo checkout about 4.9 GB with history; the full cache dataset is 349 MB in 243 release packs. The WCR subset downloaded is 28 MB. |
| Licence | MIT for the repo. Each supplement carries its own attribution and "publication review"; the BisBeard supplement says "no source license grant is asserted". |
| Helps rows | A03 (Reborn item and quest text), B01/B02 (Mystic Scroll items, reforge items), C01 (custom quests, NPC gossip), C02 (Worldforged items), C03 (creature type, family, rank, models), C04 (gear models via displays), C05 (world-boss names and ranks), D01 (trial-related quests and items, unverified), F01 (upgrade-kit items), G01/G04 (vanity and gadget items), M05 (mapdata) |
| Downloaded | **Yes**, to `E:\Bronzebeard\refs-data\hertigservices__ascension-data\`: `cache-manifest.json`; `cachedata/{README.md,FILE-GUIDE.md,sources.tsv}`; `cachedata/by-mode/warcraft-reborn/*.tsv.gz` (all locales merged); `cachedata/by-locale/{enUS,ruRU,zhCN}/by-mode/warcraft-reborn/*.tsv.gz`; `cachedata/wdb/warcraft-reborn/*.wdb.gz` and the `by-locale` versions; `cachedata/lootcollector/*`; `cachedata/mapdata/*`; `cachedata/lua/ADDONS-PROVENANCE.md`; `cachedata/lua/harvest/*`. All 39 files match their manifest SHA-256. |
| Not downloaded | Other modes, `union/`, `raw/`, `lua/AIO_Client.lua` and `lua/addons/` (server-pushed UI code, which is executable client code), `lua/stock-client/`, and all supplements. |
| Caveats | `lua/harvest/advancement.tsv` (CA nodes) and `byRealm.json` hold **no Bronzebeard rows**: only Darkmoon S10 Wildcard, Dawnrise S10 Freepick and unattributed. They are reference for the CA data model only (A05, Z03). A cache stores what the client was *sent* (names, stats, quest text), not spawns, loot tables or scripts. |
| Confidence | **High** for WCR identity and text: corroborated by many submissions and tagged per mode. **Medium** for stats, because the latest capture wins per mode and tuning changed between patches. |

### 2. stumpergamer-jpg/bronzebeard-mystic-enchants-tracker
| Field | Value |
|---|---|
| URL | https://github.com/stumpergamer-jpg/bronzebeard-mystic-enchants-tracker |
| Owner | stumpergamer-jpg ("Stumper_Gaming") |
| Last updated | 2026-01-29 (v1.6) |
| Data | Offline HTML tool. `js/data.js` maps ME name → spell ID (491 unique IDs) and holds class, faction and region tables. `js/spellDatabase.js` holds 379 tooltips. Location guides link to YouTube videos and map images (images not fetched). |
| Realm(s) | **BB/WCR** (explicitly Bronzebeard) |
| Size | Repo 32 MB, mostly icons and images. The data files fetched are 348 KB. |
| Licence | GPL-3.0 |
| Helps rows | B01 (which MEs exist per class, their spell IDs and tooltips), B03 (where each ME is obtained) |
| Downloaded | **Yes**: `E:\Bronzebeard\refs-data\stumpergamer-jpg__bronzebeard-mystic-enchants-tracker\` (`js/data.js`, `js/spellDatabase.js`, LICENSE, README, CHANGELOG) |
| Confidence | **Medium-high** for the ID and name list (made by a player in Jan 2026, before the final patches). Check the IDs against Spell.dbc. |

### 3. Xurkon/Questie-X-AscensionDB
| Field | Value |
|---|---|
| URL | https://github.com/Xurkon/Questie-X-AscensionDB |
| Owner | Xurkon |
| Last updated | 2026-06-13 (v1.0.4) |
| Data | Questie-format Lua tables in `Bronzebeard/`: custom NPCs (name, level, zone → coordinate lists, quest starts and ends, faction), objects, items and quests. `Zones/` maps Ascension uiMap IDs to area IDs. |
| Realm(s) | **BB/WCR** (folder named Bronzebeard; the README lists all classless realms as supported) |
| Size | 439 KB repo; data files 116 KB |
| Licence | README badge says MIT; there is no LICENSE file (GitHub: none). Treat as MIT-claimed. |
| Helps rows | C01 (custom quests and NPC spawn zones), G03 (Path to Ascension book NPC 75118), G04, M01 |
| Downloaded | **Yes**: `E:\Bronzebeard\refs-data\Xurkon__Questie-X-AscensionDB\` (Bronzebeard/*.lua without the `Split/` duplicates, Zones/*.lua, README, CHANGELOG) |
| Confidence | **Medium**: hand-curated and small. Coordinates are map percentages, not world XYZ. |

### 4. hertigservices/Ascension_preservation
| Field | Value |
|---|---|
| URL | https://github.com/hertigservices/Ascension_preservation |
| Owner | hertigservices |
| Last updated | 2026-09-19 |
| Data | Protocol reference: `reference/ascension_opcodes.json`, `ascension_custom_opcodes.json`, `opcode-handlers.txt`, `ca-lua-bindings.txt`, `docs/WIRE-SPEC.md`, `WORLD-WIRE-SPEC.md`, `docs/protocol/*`, and `ASCENSION-NOTES.md`. Also cache tools, a Bind My Soul character importer, an AuthGate, a Python test server, `data/ca-export/` (CharacterAdvancement table export, derived from client DBC) and handoff notes. |
| Realm(s) | Client protocol shared by all realms. The research and handoffs focus on **CoA** (Rexxar CA, 21 classes). Of the docs fetched, only WIRE-SPEC mentions Bronzebeard. |
| Size | 13.8 MB repo; text fetched 341 KB |
| Licence | MIT for original work (LICENSE, plus a scope notice in NOTICE.md; GitHub shows NOASSERTION) |
| Helps rows | Z01 (logon and auth path), Z03 (custom opcodes behind CA, Mystic, M+ and collections UI), A11, B02, E01 (opcode names), and the launcher (P16) |
| Downloaded | **Yes**, protocol text only: `E:\Bronzebeard\refs-data\hertigservices__Ascension_preservation\` |
| Not downloaded | Code, `data/ca-export/entries.json` (16.6 MB, client-DBC-derived and realm-agnostic; the client already holds it), screenshots |
| Confidence | **Medium-high** for opcode IDs (from RE of the shared client). The CoA core already uses its own table, so treat this as a cross-check. |

### 5. fuattatar/pfQuest-bronzebeard-turkish-translations (pfQuest-ascension)
| Field | Value |
|---|---|
| URL | https://github.com/fuattatar/pfQuest-bronzebeard-turkish-translations (upstream addon: Bennylavaa/pfQuest-ascension) |
| Owner | fuattatar |
| Last updated | 2026-05-27 |
| Data | `pfQuest-ascension/db/units-ascension.lua`: Ascension NPC position overrides (map %, zone). The other pfQuest-ascension tables are empty stubs. The rest of the repo is stock pfQuest plus Turkish translations. |
| Realm(s) | "All Ascension servers"; this fork is used on **BB** |
| Size | 52 MB repo; fetched 72 KB |
| Licence | MIT (Shagu) |
| Helps rows | C01 / M01 (moved or extra NPC positions; minor) |
| Downloaded | **Yes**: `E:\Bronzebeard\refs-data\fuattatar__pfQuest-bronzebeard-turkish-translations\` (units, minimap, LICENSE, READMEs) |
| Confidence | **Low-medium** (small, unattributed) |

### 6. Tareksoh/Worldforged-data
| Field | Value |
|---|---|
| URL | https://github.com/Tareksoh/Worldforged-data (republished with permission in ascension-data `supplemental/worldforged/`) |
| Owner | Tareksoh (SUNDERBORN project) |
| Last updated | 2026-09-11 |
| Data | `data/wf_pins_union.csv` (5,703 pins, 1,973 items), `wf_items_union.csv`, `exiles_wf_ladder.csv` (13,953 tier rows), LootCollector decodes, WorldMapArea bounds |
| Realm(s) | Mixed. LootCollector and Discord dumps from several realms; the ladder comes from the CoA db.exil.es. The 7-tier Classic raid ladder matches **BB** progression. The realm is not stated per pin. |
| Size | 699 KB |
| Licence | None stated (the README calls it a local repository; it is republished in ascension-data with the author's permission) |
| Helps rows | C02 (pickup locations and upgrade ladder), F01 |
| Downloaded | No. The WCR-tagged pins are already in ascension-data `lootcollector/`. |
| Confidence | **Medium** |

### 7. ERitzman/LootCollector (and Trollmingo/CoA-LootCollector)
| Field | Value |
|---|---|
| URL | https://github.com/ERitzman/LootCollector · https://github.com/Trollmingo/CoA-LootCollector |
| Last updated | 2026-06-19 (archived) · 2026-10-21 |
| Data | The LootCollector addon. `LootCollector_StarterDB/db.lua` (194 KB) is a LibDeflate-encoded starter DB with about 1,660 discoveries of Worldforged and ME scroll pickups. |
| Realm(s) | ERitzman: "for Ascension **Bronzebeard**". Trollmingo: CoA. |
| Licence | MIT (LICENSE.MD) |
| Helps rows | C02, B01/B03 |
| Downloaded | No. The data is encoded, and ascension-data `lootcollector/` already holds it decoded. |
| Confidence | Medium |

### 8. firstoni-dev/ascension-extensions-reconstruction
| Field | Value |
|---|---|
| URL | https://github.com/firstoni-dev/ascension-extensions-reconstruction (fork: https://github.com/jealous-sound/ascension-extensions-reconstruction) |
| Last updated | 2026-10-30 (fork 2026-10-04) |
| Data | Source rebuild of Extensions.dll with `docs/DLL_REFERENCE.md`: every Lua native, packet, event and CVar |
| Realm(s) | Client shared by all realms |
| Licence | MIT |
| Helps rows | Z03 (what the client expects for CA, Mystic, collections and Manastorm), Z01, launcher |
| Downloaded | No (code). Read DLL_REFERENCE.md online when needed. |
| Confidence | Medium-high |

### 9. Exiles DB (CoA): ascension-data supplements, DealsBeam/ascension-db, Duff-SPP mirror
| Field | Value |
|---|---|
| URL | https://github.com/hertigservices/ascension-data/tree/main/supplemental/exiles-db-export · https://github.com/DealsBeam/ascension-db · source mirror Duff-SPP/AcensionOfflineDatabase (not checked) · https://db.exil.es |
| Last updated | export 2026-09-13; DealsBeam 2026-09-10 |
| Data | PostgreSQL export: 97 tables, 6.19M rows (spells, creatures, spawns with raw coordinates, untruncated loot, quests). DealsBeam converts it to AzerothCore `pending_db_world` SQL (464,048 rows; only the columns the site rendered, never guessed). |
| Realm(s) | **CoA only** |
| Size | export 6.4 MB plus a 196 MB mirror; DealsBeam 12.5 MB |
| Licence | ascension-data MIT plus attribution; DealsBeam none stated |
| Helps rows | C03 / C04 / C05 / M01 as a **secondary** reference for stock creatures, spawns and loot that CoA and BB share. Never use it as BB truth. |
| Downloaded | No |
| Confidence | High for CoA; **low as a BB proxy** |

### 10. f3rr311/CoA-Databank
| Field | Value |
|---|---|
| URL | https://github.com/f3rr311/CoA-Databank |
| Last updated | 2026-09-12 |
| Data | coabuildhub scrape (21 classes, 3,612 talent nodes), MPQ-derived spell and asset indexes (238,888 spells), provenance |
| Realm(s) | **CoA** |
| Licence | None stated (republished with permission in ascension-data) |
| Helps rows | A03 only indirectly: the spell index covers the shared DBC, Reborn IDs included |
| Downloaded | No |
| Confidence | Medium (CoA) |

### 11. Other repos checked (low value for Bronzebeard)
| Repo | Last updated | What it holds | Realm | Licence | Rows | Downloaded / confidence |
|---|---|---|---|---|---|---|
| https://github.com/synthalorian/open_ascension | 2026-11-02 | `assets/data/mystic_enchants.json` (176 MEs with zone and how-to-get), M+ affixes, item affixes | **Asc-other: Area 52 only** (a "BoneBread" server entry exists but has 0 rows) | Apache-2.0 | B01 (cross-check only), E01 | No / low |
| https://github.com/Dreaxxx/Bronzebeard-builds-tool | 2025-12-02 | Next.js ME and BiS build manager. It queries db.ascension.gg at runtime and ships no data. | BB | none | B01 | No / low |
| https://github.com/mrjessecallaghan/Valuate | 2026-08-29 | Stat-weight addon for BB, with Ascension stats (PvE/PvP Power) | BB | TBD | B05 (stat names) | No / low |
| https://github.com/MHammad7/Ascension-Bronzebeard-DPS-Ranking | 2026-03-01 | AI Studio app, no dataset | BB | none | — | No / none |
| https://github.com/nerfalisk/BronzeBeardRE | 2025-09-30 | 9 screenshots of the ME/RE collection, one per class | BB | none | B01 (visual check) | No / low |
| https://github.com/RosemyneH/AscensionLogsCompanion | 2026-05-07 | Addon that serialises CA and ME state into combat logs; format only | Asc (all) | MIT | Z03 | No / low |
| https://github.com/v1cferr/ascension-coa-scraper | 2026-09-03 | ascension.gg talent-tree scraper plus a client-spell JSON extractor | CoA | none | A05 (method) | No / low |
| https://github.com/ArmandBahi/ascension-wow-database | 2026-09-03 | MkDocs docs for the 21 CoA classes | CoA | none | — | No / low |
| https://github.com/hertigservices/azeroth-control | 2026-09-12 | Launcher and control panel for an AC server | — | MIT-ish | launcher (P16) ideas | No |
| https://github.com/hertigservices/BindMySoul-Ascension-Importer | 2026-09-10 | Bind My Soul `.bmsr.zip` → AC character importer (moved into Ascension_preservation) | any | MIT | character import (optional) | No |
| https://github.com/Conquest-of-AzerothCore (org) | 2026-11-11 | Only azerothcore-wotlk-coa, coa-bug-report and .github; no data repo | CoA | GPL-2.0 | — | n/a |
| https://github.com/jealous-sound | 2026-11-11 | DLL reconstruction fork, coa-vfog, playerbots forks, an unrelated HoDA project; no Ascension data | — | various | Z02 (vfog, optional) | No |
| https://github.com/Ascensionpvp/ascension-pvp-history | 2026-09-27 | PvP community history links | Asc | none | — | No |
| https://github.com/NotYourAverageGamer/AscensionSiteScraper4Achievements | 2024-09-17 | Archived db.ascension.gg achievement scraper, no data | Asc | none | — | No |

### 12. Web sources (not GitHub)
| Site | Status 2026-11-11 | Data | Realm | Rows |
|---|---|---|---|---|
| https://azerothhub.com/ ("Bronzebeard Maps") | up (200) | Interactive Bronzebeard map, ME database, Worldforge locations, starter zones | **BB** | B01, B03, C02 |
| https://ascension-db.ascension-archive.workers.dev/ | up | Search UI over ascension-data | all | as #1 |
| https://ascensionsidekick.com/data.js | up | CoA class kits. It states "COA does NOT use the Bronzebeard Mystic Enchant system" (a useful negative). | CoA | B01 (scope) |
| https://bindmysoul.com/ | up | CoA talent JSON (`/conquest/talents.normalized.json`), character checkpoints | CoA | — |
| https://db.ascension.gg/ | **does not resolve** | — | — | — |
| https://db.exil.es/ | up | CoA DB site | CoA | see #9 |

## Gaps (not found anywhere public)

- Bronzebeard **packet captures or sniffs**: none.
- Bronzebeard **server DB dumps** (spawns, loot, SmartAI, trainers): none. Caches give identity and text only.
- Bronzebeard **Character Advancement / talent harvest**: the ascension-data harvest has S10 and unattributed rows only.
- Bronzebeard-tagged **addon SavedVariables** beyond LootCollector: the merged `lua/` files are not split by realm
  (FILE-GUIDE: "These cannot be split by game mode").
- Hardcore Trials (D01–D05), Blood Bowl (E07) and Trial Architect (D04): no data source found.

## Excluded on purpose (client files, mirrors, executables)

These were seen in search results but not followed, linked or downloaded, because they redistribute client content:
a repo of extracted character-customization client assets (about 2.8 GB); a re-upload of the Bronzebeard Ultra-HD MPQ
pack; repos mirroring the client's own Interface Lua/XML (for example a Character Advancement UI mirror); and the
server-pushed `AIO_Client.lua` and `lua/addons/` code inside ascension-data. If the owner wants any of these,
ask first (CLAUDE.md §1).
