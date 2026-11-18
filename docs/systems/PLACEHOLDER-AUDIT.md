# Placeholder and missing-content audit (2026-11-17)

Owner: "many stuff ingame are placeholder", "dive deep into all world missing stuff". Goal: nothing a Bronzebeard
player can see or reach looks like a placeholder, and nothing a player needs is missing.

Core branch `bb/placeholder-content` (worktree `E:\Bronzebeard\wt\core-placeholders`), SQL in
`data/sql/updates/pending_db_world/`:
- `rev_20261130_20_bb_placeholder_texts.sql`
- `rev_20261130_21_bb_placeholder_loot_and_quests.sql`
- `rev_20261130_22_bb_call_board_quest_item_drops.sql`

Scenario: `apps/coa-gameplay-test/scenarios/bb-placeholder-content-fixes.json`.

## Method

The audit read the live `bb_world` (SELECT only, exported to TSV) and the server DataDir DBCs (Map, CreatureDisplayInfo,
CreatureModelData, Item, Spell).

**Reachable** means all of the following:
- The content is on a map whose Map.dbc expansion is 0. Maps 929 (dev gallery) and 451 are excluded. Outland, Northrend
  and the TBC/WotLK instances are gated (D-022).
- The spawn is not tied only to a game event that never runs on Bronzebeard: 31 Arena Tournament (start = end), 194
  Darkmoon S10 Wildcard, or 195 CoA class trainers (that event starts only on non-Reborn realms).

The other reachable sets were built from that:
- **Obtainable items:** the loot of reachable creatures and GOs (references expanded), pickpocketing, skinning,
  fishing, mail and spell loot, vendor lists of reachable NPCs (nested lists followed), event vendors, starting items,
  quest rewards, and the contents of obtainable containers.
- **Available quests:** a reachable NPC or GO starts the quest, or an obtainable item does, or a RewardNextQuest chain
  leads to it. The quest is not disabled and has MinLevel ≤ 60. Quests in the CoA-class sorts −505…−531 and DK quests
  are N/A on Bronzebeard.

**Visible** means it shows on screen: the creature has no trigger flag (flags_extra 128) and is selectable (no unit_flags
0x02000000). For GOs, the tooltip types count (doodads, spell foci and doors show no name).

**Sources, in order of preference:**
1. The live Bronzebeard WDB caches (`refs-data/hertigservices__ascension-data`, mode `warcraft-reborn`).
2. The CoA public DB export 2026-09-13 (`refs-data/hertigservices__exiles-db-export`), only for loot.
3. Text and choices I wrote, marked INFERRED.

## Fixes

| Kind | Id | Before → after | Source |
|---|---|---|---|
| creature subname | 164562 The Family Fanatic | `ph` → empty | INFERRED (siblings 164310/164312 have none; not in the live cache) |
| quest text | 349 Stranglethorn Fever | log/detail "temp text 02 - log/description" → Unbagwa text (bring a Gorilla Fang so he summons Mokk) | INFERRED. Live had the same placeholder. Wording follows the quest's own request and reward text |
| quest text | 11442 / 11447 Welcome to Brewfest! | "[PH] Speak to…" → prefix removed; the Horde copy now says "outside of Orgrimmar" (it said Ironforge) | stock text minus the tag; the Orgrimmar wording is INFERRED |
| quest log | 175181 / 175182 The Congregation Grows | completion log "PH" → "Speak with Bishop Degarn / Patriarch Arbilun in Dun Kazad." | INFERRED from each quest's own ender (164421 / 164422) |
| quest text | 1311 / 1312 Arrows Are For Sissies (2000/10000) | empty detail, no request/reward text → text of the sibling 7342 | 7342 in the same DB; the objective line is INFERRED |
| quest text | 808246 Signets of the Zandalar | empty detail, no request/reward text → Rin'wosho text | INFERRED. Live was empty too |
| page text | 21028 (item 354660 Lost Page of the Codex) | page missing (live item points at 21028 too) → one page | INFERRED |
| loot | references 34005-34008, 978060 (Dragons of Nightmare, Treasures of Azeroth) | 31 "UNUSED…" items 20577-20639 → their live twins 17368-17646 | live item cache: the twins have the same name, slot, quality and ilvl 72; the 205xx ids are named UNUSED there too |
| loot | references 34002/34003 (Azuregos, Ragnaros, Gahz'ranka, the dragons) | 5 "[MISSING ITEM NAME]" items 24016-24019, 24034 → removed | stock placeholder rows |
| quest offer | call boards 402000/402001/412000/412001/422000/1804480 | 7 "Exquisite Crafts: … (Deprecated)" quests (80850 80859 80871 80893 80900 80913 80934) and 80835 (asks for "[DEPRECATED] Wrist Wraps of Fury") → no longer offered; the boards still end them | their required items have no source on Bronzebeard. The live cache had these titles too |
| quest ender | 7507 Foror's Compendium, 7508/7509 The Forging of Quel'Serrar | no ender → Lorekeeper Lydros 14368 (Dire Maul) | Classic quest chain. The CoA export lacks it as well. UNVERIFIED: wowhead blocked automated fetches |
| loot | 154 creature loot rows, 47 call-board items (sort −380) | items with no drop → drop for quest holders only (QuestRequired 1) at the exported chance | CoA export `creature_loot`, only creatures spawned here. 9 creatures with lootid 0 (Gorilla Poachers 254738-42, Claws of Zivarstria 254894-97) get lootid = entry |
| loot | 23 rows, 9 call-board items | Totems of Nourishment/Might/Power (Winterfall Shaman/Ursa/Den Watcher, 25%), Clam Meat (Spitelash Warrior/Serpent Guard/Myrmidon, 40%), Seaweed (Spitelash Screamer/Siren, 40%; its GO 4614 has no spawn source), Frostmaul Fragment (Frostmaul Giant/Preserver, 50%), Hederine Heart (Hederine Initiate/Manastalker/Slayer, 50%), Skeleton Soul (WPL Skeletal Flayer/Sorcerer/Terror/Executioner/Warlord/Acolyte, 50%), Blue Dragonkin Claws (Lake Mennar Blue Dragonspawn, Draconic Magelord/Mageweaver, Blue Scalebane, 75%) | INFERRED: no source has them. Creatures follow the zone and the creatures each quest text names |

Every statement passed `EXPLAIN` against `bb_world`, and `codestyle-sql.py` passes. Not applied, built or tested in
game: `verify_all.py` and the gameplay stage for the new scenario are pending.

## Left alone, and why

| Category | Count | Reason |
|---|---:|---|
| Creatures with DND/DNT/PH/Debug/TXT names, reachable | 37 | 32 have the trigger flag and 5 are not selectable (GONG BOY 15801, Ribbon Pole Debug Target 17066, Brewfest generator 23703, a Midsummer bunny, L70ETC drums 28206), so no name shows. All stock |
| Creatures with such names, unreachable | ~60 | Outland/Northrend, TAR pedestals (event 31), map 929 |
| Other creature-name regex hits (Old, zz, xx, Stalker…) | ~250 | real names |
| GO names with `Doodad_…`, empty, "Test", "TEST Circle of Flame", "… Coming Soon!", "Spell Focus (DND)" | ~340 | types 0/5/8/31 or non-interactive buttons with no tooltip. Stock |
| npc_text with placeholder words | 1 (17713 "<Placeholder>") | no menu, creature or GO uses it |
| npc_text 9990500 "This realm is for testing" | 1 | Level-boost NPC 9990500, which has no spawn (`CoA.LevelBoostNpc.Enable = 0`) |
| Quests with UNUSED/NYI/PH/DEPRECATED titles | ~400 | none is available: no starter, disabled, or gated |
| Available quests with an empty description | ~600 | stock repeatable turn-ins (donations, salves, E'ko, librams) that show request and reward text |
| Items named UNUSED/TDB PH | 2 | 40582 "[TDB PH] - unsused Scourgestone" is a DK start item (no DK on Bronzebeard). 44577 "UNUSED - Heroic Key…" drops only from Sapphiron (1), a gated Naxxramas difficulty |
| Item "Unused Scraping Vial", "High Test Eternium Fishing Line" | 2 | real names |
| Creature display ids missing from CreatureDisplayInfo.dbc / CreatureModelData.dbc | 0 | every reachable creature's model resolves |
| Reachable creature/GO/item text "Please do NOT use!" (page 1591, Jordan's anvil) | 1 | lore text |

## Missing content I could not fix

1. **Required items with no source, stock quests (about 70).** Most come from summoned bosses, scripted GOs or C++,
   which this static scan cannot follow. Examples: Heart of Mokk, Araj's Phylactery Shard, Morrowgrain, the
   Commendation Signets 21436/21438, AQ scepter shards, Frozen Rune. Each one needs a check in game.
2. **Profession call-board items with no source.**
   - 80840 and 80848 (Arms Dealer enchant scrolls).
   - 1038766-1038873 ("Short on Supplies: Scroll of Enchant …", QuestLevel 70; enchant scrolls need vellum
     crafting).
   - 967212 Essence of Blood.
   - The High-Risk world-boss items 1005011, 1005012 and 1005136.
   - These need the High-Risk and vellum systems (C01/Q4), not just loot rows.
3. **Starting-zone custom items with no source.** 558974 Full Dirgran's Pitcher (1660064) and 558972 Full Sanctuary
   Amphora (1660067) are probably filled by a spell on use at a water source. Check in game.
4. **Quest objective NPCs with no spawn, summon or kill credit:** 94 rows (`scan3` QO). Most are stock `[KC]` credit
   markers that spells grant (as in P19 item 3).
5. **Gossip menus that have no gossip_menu row.** These NPCs show the default "Greetings" text:
   - Winkey 7770 (menu 11876)
   - Lexlort 9080 (30200)
   - Vartrus the Ancient 14524 (30201)
   - No source has their text.
6. **Quests without an ender.** 1886 The Deathstalkers (rogue, Undercity) has none. Neither the live cache nor the
   CoA export lists one. The quest is not in the live cache, so live players likely never saw it.
7. **Temporal Contracts 6-9.** Sold in the Supply Officer's "Scrolls" list (vendor list 9990406). They are CoA TBC
   timeline items whose description starts "@The Burning Crusade@". Owner decision: keep or remove from the
   Bronzebeard pouch.
8. **TBC drops on the world bosses (34002/34003).** Living Rubies (level 70 gems), Elder Brown Bear Flank, Shadowrend
   Longblade and other level-85 items still drop. They are not placeholders; they are a progression question for the
   owner.

## Correction (2026-11-17)
Item 8 ("TBC drops on the world bosses") was wrong: rows 24016-24034 in references 34002/34003 are nested loot
references (Item = Reference), not the Living Ruby / Shadowrend Longblade items with the same ids. The world-boss loot
holds no item above level 60 (checked with Reference = 0 rows only). Nothing to remove.

## Batch 5 (2026-11-18)
- Item 7: Temporal Contracts 6-9 removed from Supply Officer list 9990406 (rev_20261213_03, 44 -> 40 rows; scenario `bb-vendor-supply-officer-no-tbc-contracts`).
- Item 6: quest 1886 The Deathstalkers has no starter, ender, item start, event or SmartAI row and 1885 leads to 14420: nobody can pick it up, left as is.
