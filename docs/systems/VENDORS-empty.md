# Vendors that open an empty list (2026-11-16)

Owner: every vendor players can reach must sell something ("empty shops like the one from challenges"). Owner rule: missing
stock is chosen by us, cosmetic or fitting first, marked INFERRED. Core branch `bb/atherion-ingame-names`, commit e44dd6bb3,
SQL `data/sql/updates/pending_db_world/rev_20261130_10_bb_empty_vendors.sql`.

Input: the controller's read-only query of spawned creatures with UNIT_NPC_FLAG_VENDOR (128) and no `npc_vendor` /
`game_event_npc_vendor` rows. Each was checked against its spawns, events, gossip and scripts (live `bb_world`, read-only).

| Entry | Name | Where | Reachable | Decision |
|---|---|---|---|---|
| 180888 | Darith Trophyvane <Trial Master's Rewards> | Stormwind (-8870, 573), Orgrimmar (1550, -4446) | yes | **Stocked**: Trial Master's Plate set for Trial Master's Trophies (D01.md). INFERRED |
| 2404 | Blacksmith Verringtan | Hillsbrad Fields (map 0, -548, 39), level 26 | yes (Alliance-friendly, repair works) | **Stocked**: Scalemail Vest/Pants/Boots/Gloves/Bracers/Belt (285, 286, 287, 718, 1852, 1853) for gold, the plain stock of Robert Aebischer 3543 (Southshore). AzerothCore ships him empty too. INFERRED |
| 15309 | Spoops | Orgrimmar outskirts (map 1, 2061, -4683), Hallow's End only (event 12) | yes, during Hallow's End | **Stocked**: the Hallow's End Treats list of Rachelle Gothena 15354 (7228, 18632, 18633, 18635, 20557) for gold. AzerothCore ships him empty too. INFERRED |
| 26309 + 26724-26765 | Weapons Vendor, "[DND] TAR Pedestal - ..." | 70 / ~1000 spawns in three test-arena areas | **no**: every spawn is in game event 31 "Arena Tournament", start = end = 2000-01-01, so it never starts (only a GM `.event start 31` shows them) | Left unchanged: test-realm (TAR) props, stock AzerothCore data |
| 30488 | Travis Day <Legacy Weaponsmith> | Dalaran, Northrend (map 571), phaseMask 128 | **no**: Northrend gated at cap 60 (D-022), and phase 128 | Left unchanged (stock AzerothCore, empty there too) |
| 48053, 49053 | Lieutenant Thorne / Captain Korgash <Honor Quartermaster> | Champion's Hall / Hall of Legends (event 198) | yes | **Not empty**: gossip menus 9948053/9949053 open vendor lists 9480531-9480535 / 9490531-9490535 (21-149 rows each, honor costs) through `GOSSIP_OPTION_VENDOR` + ActionMenuID (`PlayerGossip.cpp` `SendListInventory(guid, GossipActionMenuId)`) |
| 48066, 49066 | Vik "Angry" Smalls <Arena Equipment> | same halls (event 198) | yes | **Not empty**: gossip lists 9480661-9480664 / 9490661-9490664 |
| 666682, 666683 | Quartermaster Hadwin / Warbringer Krogash <PvP Set Vendor> | same halls (event 197) | yes | **Not empty**: gossip lists 9666821 / 9666831 (131 rows each) |
| 9780012 | Guardian of Time <Runes of Atherion> | Stormwind, Orgrimmar | yes | **Not empty**: `npc_worldforged_guardian` opens lists 9781000-9781030 (18-110 rows each) and the Worldforged store |

Scripted vendors named by the controller (`npc_coa_tier_token_vendor`, `npc_coa_mythic_items`, `npc_coa_mark_exchange`) were
not reported empty by the query and were not changed; Harrison Jones 179541 is fixed by rev_20261129_02.

## Tests

- `bb-D01-darith-trophyvane-sells-trial-rewards`: opens Darith's list (opcode 414), asserts 4 pieces at their ExtendedCost.
- `bb-empty-vendors-verringtan-spoops-stocked`: opens both lists, asserts Scalemail Vest 285 / Belt 1853 and Pumpkin Treat
  20557 / Riot Taffy 18632 at ExtendedCost 0 (a missing item reads -1).
- `bb-D01-challengers-every-starting-zone` (unchanged) still only asserts that Darith sends a vendor list.

## Status

Not verified: the release gate owned the build and verify slot, so `verify_all.py` (source, gameplay for the two
scenarios) and the in-game check are pending for the controller. UNVERIFIED: whether any CoA vendor filter hides the
quality-6 Trial Master's Plate pieces from the list; the scenario will show it.
