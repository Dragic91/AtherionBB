#!/usr/bin/env python3
"""Manastorm S1 walk: every Manastorm-related ID in CoA's database and source, against the parity checklist.

The IDs come from manastorm_extract.py's TSVs (docs/manastorm/data/), CoA's source at the read commit
and the server DBCs, by kind:

  table      every table the module SQL, the core SQL naming Manastorm or the closure touches
  stage      manastorm_segment / Manastorm.dbc segment ids
  map        the segments' maps
  npc        creatures in the closure (objectives, helpers, hub NPCs, route and map spawns' templates)
  gameobject gameobjects in the closure
  spell      spells in the closure, in spell_script_names, cast by closure SmartAI, or named SPELL_* in the C++
  item       items in the closure (caches, currencies, gadgets, vendor and reward items)
  teleport   game_tele ids (segment starts, hub pads, module teleports)
  areatrigger areatrigger_teleport rows into segment maps
  affix      manastorm_affix_catalog ids
  unlock     manastorm_unlock ids
  message    manastorm_unlock_message / ManastormMessages.dbc ids
  reward     reward rules, cache brackets, potential rewards, material cache categories, treasure keeper and
             greedy demon rules, group multipliers, floor experience rows
  config     config keys (conf files and C++ reads)
  opcode     the native opcodes (ManastormNativeProtocol.h, AscensionManastormProtocol.h)
  script     every script class the module registers, and every Manastorm ScriptName in the database
  command    the GM commands of ManastormCommands.cpp
  state      the run states (ManastormRunState)
  mechanic   the mechanics named in MANASTORM_MECHANICS below, each anchored to a symbol that must exist
             in the source (a missing anchor fails the walk too)
  source     every source file of the module and every core file naming Manastorm

Route and map spawns, loot rows, gossip rows and SmartAI rows are covered through their owner (the
segment, the item, the creature): the walk checks that owner's row.

  python -I pipeline/tools/manastorm_walk.py                 check the checklist; exit 1 if an ID is missing
  python -I pipeline/tools/manastorm_walk.py --write         (re)write the checklist, keeping set statuses
  python -I pipeline/tools/manastorm_walk.py --list ids.tsv  write the collected IDs
  python -I pipeline/tools/manastorm_walk.py --mutate N      check a copy with the Nth ID row removed (must fail)
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE.parents[2]
WORKSPACE = REPO.parent if REPO.parent.name != 'lanes' else REPO.parent.parent
DEFAULT_REF = WORKSPACE / 'manastorm-ref' / 'coa-029d5025e'
DEFAULT_COA_DBC = Path('E:/WOW COA COMPILE SOURCE AND GAME/CoA-MOJ-SERVER/Data/dbc')
DEFAULT_OUR_DBC = WORKSPACE / 'server' / 'dbc'
DEFAULT_OUR_CORE = WORKSPACE / 'azerothcore-wotlk'
DATA = REPO / 'docs' / 'manastorm' / 'data'
CHECKLIST = REPO / 'docs' / 'manastorm' / 'MANASTORM_PARITY_CHECKLIST.md'
MODULE = 'modules/mod-manastorm-endless'
csv.field_size_limit(1 << 30)

KIND_ORDER = ['stage', 'map', 'mechanic', 'affix', 'npc', 'boss_hunk', 'gameobject', 'teleport', 'areatrigger', 'spell', 'sound',
              'item', 'reward', 'unlock', 'message', 'opcode', 'config', 'script', 'command', 'state', 'table',
              'source', 'ui_frame', 'ui_button', 'ui_transition', 'ui_sound', 'ui_native']

# Mechanics: (id, name, anchor symbol, anchor file, disposition)
MANASTORM_MECHANICS = [
    ('run_lifecycle', 'Run lifecycle: created, preparing, active, stage complete, transitioning, failed, finished, awaiting exit',
     'enum class ManastormRunState', 'ManastormDefines.h', 'adjusted: the run framework\'s lifecycle (section 6), states kept 1:1'),
    ('private_instance', 'Private per-run instance of the segment map (owner GUID + member allowlist, no binds)',
     'PrepareScriptedPrivateInstance', 'ManastormMgr.cpp', 'kept: needs the core private-instance patch (see architecture, core patches)'),
    ('segment_selection', 'Weighted seeded segment choice per depth, track, unlocks, recent-objective protection (3)',
     'ManastormGenerator::SelectSegment', 'ManastormGenerator.cpp', 'kept: stage graph "random by weight" in the framework'),
    ('checkpoints', 'Enterable start depths (checkpoints) from progression', 'IsDepthEnterable', 'ManastormMgr.cpp',
     'kept'),
    ('endgame_track', 'Two tracks: normal (difficulty 0) and endgame (difficulty 2, any member at max level)',
     'endgameLevel', 'ManastormMgr.cpp', 'adjusted: endgame threshold is our level cap 80 (CoA: max(60, cap)); same rule'),
    ('modes', 'Progress kept per mode: solo, duo, trio, group (4-15)', 'ManastormModeForMemberCount', 'ManastormDefines.h', 'kept'),
    ('preparation_protection', 'Preparation: safety bubble 93306/93307, 120 s protection, start on leaving 8 yd or Begin',
     'PreparationProtectionMs', 'ManastormRun.h', 'kept'),
    ('stage_activation', 'Activation: clear bubble, player affixes, creature health scaling, creature affixes, Chaotic Link aura',
     'ManastormRunState::Active', 'ManastormMgr.cpp', 'kept'),
    ('chaotic_link', 'Chaotic Link: boss +25% health / +10% damage per living linked guard; kills consume stacks; 0x67F',
     'CHAOTIC_LINK_HEALTH_PER_STACK', 'ManastormMgr.cpp', 'kept'),
    ('objective_skull', 'Objective boss marked with raid skull (index 7)', 'ENDLESS_OBJECTIVE_SKULL_INDEX', 'ManastormMgr.cpp', 'kept'),
    ('native_highlight', 'Optional native objective highlight via Lua transport', 'SendObjectiveHighlight', 'ManastormClientUIFixes.cpp',
     'replaced: our client draws it natively (no Lua injection)'),
    ('stage_completion', 'Objective death: progression transaction, toasts, stage portal, 5 s transition timer',
     'STAGE_TRANSITION_DELAY_MS', 'ManastormMgr.cpp', 'kept'),
    ('stage_portal', 'Stage portal NPC 80910 (spell 93305) at the defeated objective; gossip/walk-in continues',
     'NPC_STAGE_PORTAL', 'ManastormMgr.cpp', 'kept'),
    ('cogsley', 'Cogsley 80919: mail, upgrades, repair/sell, Begin, Continue', 'NPC_COGSLEY', 'ManastormMgr.cpp', 'kept'),
    ('stage_transition', 'Next stage: new private instance, members transferred, old instance unloaded',
     'TransitionToNextStage', 'ManastormMgr.cpp', 'kept'),
    ('death_and_wipe', 'Death: run continues while a member lives; wipe -> awaiting exit -> release -> faction hub',
     'HandlePlayerDeath', 'ManastormMgr.cpp', 'kept'),
    ('resurrection_charges', 'Five shared resurrection charges a floor (Regeneration Matrix)', 'MaxCharges = 5', 'ManastormDefines.h', 'kept'),
    ('leave_and_fail', 'Leave (0x665) or fail: return to saved location or faction hub pad, resurrect, clean up',
     'ManastormMgr::FailRun', 'ManastormMgr.cpp', 'adjusted: faction hub pads placed in our world (section 1b)'),
    ('reconnect', 'Reconnect to a surviving private instance; expired instance fails cleanly', 'OnPlayerLogin', 'ManastormMgr.cpp', 'kept'),
    ('stage_departure', 'Any outside departure from the stage fails the run: hearth, class teleports, GM .tele, a dungeon exit portal, '
     'a battleground, the dungeon finder or a summon, each a map transfer OnPlayerEnterMap sees; FailRun leaves that player where '
     'they went', 'left the active Endless stage', 'ManastormMgr.cpp',
     "kept: CoA's rule (ManastormMgr.cpp:5794-5856, OnPlayerEnterAll at Manastorm.cpp:1215-1223); ours clears the private instance "
     "id and the difficulty in the same transaction (design section 4)"),
    ('stage_transfer_window', "A map change while the run is Transitioning or Preparing is the run's own stage movement: the tools "
     'go, the potion charges stay', 'Server-authorized stage movement must not be', 'ManastormMgr.cpp',
     'kept (ManastormMgr.cpp:5803-5821: RemoveBaselineRunItems(player, false))'),
    ('baseline_items_grant', 'Arrival on the owned stage grants the three tools once, duplicate-safe; the potion charges are kept '
     'across depths (try_emplace)', 'GrantBaselineRunItems(player);', 'ManastormMgr.cpp',
     'kept (GrantBaselineRunItems, ManastormMgr.cpp:4554-4621, called at 5883 on the exact owned map and instance)'),
    ('baseline_items_removal', 'The tools are destroyed when the run fails or stops, at a login with no run, and on entering any '
     'map with no run or a finished run; only those this server process granted', 'void ManastormMgr::RemoveBaselineRunItems(',
     'ManastormMgr.cpp',
     "adjusted (main's decision, S3 review 4): ours removes the three by item id, every copy in bags and bank, at login and on "
     "every map entry whenever the player is not in a live run on its own stage instance (Preparing, Active or StageComplete, "
     "the states IsPlayerInUsableEndlessStage accepts); a player moving between stages loses them as in CoA (5818) and gets "
     "them back on arrival (5883). CoA (RemoveBaselineRunItems, ManastormMgr.cpp:4623-4672, called from FailRun "
     "4152, StopRun 9771, OnPlayerLogin 5728 and OnPlayerEnterMap 5781 / 5793 / 5818) destroys only what its in-memory "
     "_grantedBaselineItems records (4641-4664), so after a restart its tools stay in the bags (no duration or flag on 254041, "
     "97895, 254042): a CoA fault. Their spells stay usable only in a run either way: 254440, 93309 and 93311 are bound to "
     "spell_manastorm_baseline_tool (65_manastorm_baseline_bindings_keeper_metadata.sql:13-15), whose CheckCast refuses "
     "outside IsPlayerInUsableEndlessStage (Manastorm.cpp:134-138, ManastormMgr.cpp:3779-3807)"),
    ('release_by_floor', 'A dead member releases while others live: on a dungeon floor the ghost leaves the map and the run fails; '
     'on a native floor it stays on the map, where the spirit healer or the corpse brings it back', 'HandleReleaseAfterWipe',
     'ManastormMgr.cpp',
     "adjusted: CoA blocks a release only in AwaitingExit (OnPlayerCanRepopAtGraveyard, Manastorm.cpp:781-788 -> "
     "HandleReleaseAfterWipe, ManastormMgr.cpp:9673-9681). Otherwise RepopAtGraveyard (our Player.cpp:5022-5060) takes the zone's "
     "closest graveyard (GameGraveyard.cpp:165-275, a same-map one first). A dungeon zone's links name continent graveyards, so "
     "the far teleport is a departure and fails the run (OnPlayerEnterMap 5842-5856), as in CoA. On a native floor ours adds no "
     "graveyard_zone link (main's decision, S3 review 5): in a run instance OnPlayerBeforeChooseGraveyard (PlayerScript.h:678, "
     "GameGraveyard.cpp:96-103) picks a graveyard copy on the map from floor_graveyards.tsv, per zone and team (both teams in "
     "every zone; CoA's other team in three zones was sent off the map): a near teleport, no map entry, the run goes on. No "
     "automatic release in either (PlayerUpdates.cpp:365: not on an instanceable map)"),
    ('flex_health', "Flex health: mod-coa-raid-difficulty's FlexHealth sets a raid creature's health by the players in the map at "
     'its level selection and again at the pull', 'class coa_flex_health_unit', 'FlexHealth.cpp',
     "adjusted (design section 5): no flex health inside a run, so Manastorm's depth and group multipliers hold; CoA re-applies "
     'flex at the pull (OnUnitEnterCombat) and drops them'),
    ('minimum_range_lift', "Minimum-range lift: the Ascension client's patch and the SpellRange rows' flags let a ranged attack be "
     'cast inside its minimum range while in Manastorm', '0x80DB37', 'MANASTORM_ASSET_INVENTORY.md',
     "adjusted (design section 7): kept as Ascension's floor rule, scoped to a run, on client and realm; CoA's realm refuses the "
     'casts its client allows (agent 2\'s read; client_range_readers.tsv)'),
    ('arugal_curse', "Arugal's curse in a run: the curse's charm on a run member, scripted for the private instance",
     'class spell_manastorm_arugals_curse', 'ManastormShadowfangKeepCompat.cpp',
     'adjusted: CoA full-heals Arugal when the charm takes the only attacker (CoA #8345, #10356); ours answers the charm on '
     'the last attacker with our stock AI, as on Ascension, with no heal'),
    ('jammalan_hex', "Jammal'an's Hex in a run: the hex's charm on a run member, scripted for the private instance",
     'class spell_manastorm_hex_of_jammalan_charm', 'ManastormSunkenTempleCompat.cpp',
     "adjusted: CoA full-heals Jammal'an when the hex takes the only attacker (CoA #8129); ours answers it as Arugal's"),
    ('destructo_possession', 'Destructo-Bot: the tinker gadget summons a puppet the player possesses',
     'DestructoBot = ', 'AscensionTinkerSummons.cpp',
     'adjusted: CoA leaves the possession after the run moves on; ours ends it on every state change out of Active and on '
     'leaving (design section 5)'),
    ('cogsworth_rank_display', "Cogsworth's gadget vendor list: each rank shown by conditions on the ranks the player knows",
     'Cogsworth <Manastorm Gadget Vendor>', '11_manastorm_hub_vendors.sql',
     "adjusted: CoA shows the next rank before it is earned; ours shows only what the account has (design section 9)"),
    ('difficulty_restore', "Each member's dungeon and raid difficulty saved at the run's start and restored when it ends or at "
     'the next login', 'void ManastormMgr::RestoreOriginalDifficulties', 'ManastormMgr.cpp',
     'adjusted: CoA keeps the saved difficulties in memory and restores them once; ours never writes a difficulty outside '
     'the run instance (design section 3)'),
    ('doc_drift', "CoA's documents describe the module beside its code (experience policy, cache mappings, unlocks)",
     'Floor XP is a configurable reconstruction', 'EXPERIENCE_POLICY.md',
     "adjusted: CoA's documents drift from its code (A 16.6); ours are generated or cited from the data "
     '(manastorm_docs.py --check)'),
    ('crash_baseline', "CoA's worldserver and authserver assertion failures in its crash folder, with no symbols",
     '**Crashes**', 'MANASTORM_REFERENCE_ARCHITECTURE.md',
     "adjusted: CoA's crashes are not read to a cause (A 16.10, Manastorm's part UNVERIFIED); ours counts crashes against "
     'the baseline (S9.7)'),
    ('addon_keybind', "The add-on's keybind: ToggleLFDParentFrame opens Manastorm's frame, and an active run member can "
     'reopen it', 'function ToggleLFDParentFrame()', 'UIParent.lua',
     "kept: the binding in the 3.3.5 scope's bindings, saved per character (design section 9); CoA's test: "
     'tests/keybind_regression.py'),
    ('ironaya_bootstrap', "Ironaya's encounter in a private instance: the stage bootstraps her (flags cleared, the instance's "
     'state set), once', 'bool BootstrapUldamanIronayaEncounter(', 'ManastormMgr.cpp',
     "kept as a scenario (S6.15); CoA's test: tests/test_manastorm_ironaya.py"),
    ('rend_stadium_guard', "Rend's stadium: the area trigger starts the event unless the creature is a summon, Rend is done or "
     'Gyth is in progress', 'if (type == AREATRIGGER && data == AREATRIGGER_BLACKROCK_STADIUM)', 'boss_rend_blackhand.cpp',
     "kept as a scenario (S6.16); CoA's test: tests/test_manastorm_rend_merge.py"),
    ('deleted_character_rows', "A deleted character's run rows deleted with it: CoA's older built-in cleanup, which its enabled "
     'module dropped', 'void OnPlayerDeleteFromDB(CharacterDatabaseTransaction transaction, uint32 guid) override',
     'AscensionManastorm.cpp',
     "adjusted: CoA's enabled module keeps the rows; ours empties every character run table in OnPlayerDeleteFromDB's "
     "transaction (the account's pending currency kept, paid at the run's end to an online character of the account, else "
     "at the account's next login) and, at start (OnLoadCustomDatabaseTable) before the engine loads "
     "its runs, deletes orphaned rows, markers without a mail and keystones without an item "
     "(design section 3, 'When a character is deleted'; patch 28's deletes and sweeps)"),
    ('dual_realm', "CoA's realm card override by realm id, with a global fallback (two realms on one database)",
     'def test_card_override_follows_realm_id_with_global_fallback', 'test_manastorm_dual_realm.py',
     'not ported: this realm is one realm (design section 1), recorded'),
    ('creature_replacement', "CoA's creature replacement: pools of creature entries per segment, the replacement itself disabled",
     'The actual creature replacement algorithm remains disabled', 'README.md',
     "adjusted: CoA's open item (A 16.11); ours needs no replacement: the run's creatures come through the template copies "
     'and run-only spawns (design section 5)'),
    ('record_0x9bd', "The client's record message: CoA found no serializer for the whole record",
     'No existing serializer was found for the complete `0x9BD` record', 'README.md',
     "not ported: Ascension's SMSG_GAME_EVENT_INFO, a game-event state store whose only Manastorm reader is the toasts' word 3 "
     "(agent 2's reading, MANASTORM_ASSET_INVENTORY.md); no 0x9BD is sent or handled (design section 9, decided 2026-11-08)"),
    ('messages_word3', "ManastormMessages' third word: its conditions depend on game events",
     'Nonzero Messages word3 conditions remain dependent on generic GameEvent state.', 'README.md',
     "adjusted: CoA's open item (A 16.11); a row with word 3 set is never shown (design section 9, decided 2026-11-08), "
     "and each such Messages row says so"),
    ('stage_cooldowns_reset', "Arrival on a new floor resets each member's gadget cooldowns once (not the potion 254440, 992090 or "
     "762608) and the pet's", 'MarkStageCooldownsReset', 'ManastormMgr.cpp', 'kept (ManastormMgr.cpp:5884-5897)'),
    ('heart_drop', 'Manastorm Heart: 75% per trash creature, boss thresholds 90..10%, projectile 991507 / impact 991509 / heal 991510',
     'HEART_TRASH_CHANCE_PCT', 'ManastormMgr.cpp', 'kept'),
    ('potion_charges', 'Manastorm Potion: 3 charges, 5 s recharge, resource regen 254462', 'PotionRechargeMs', 'ManastormDefines.h', 'kept'),
    ('baseline_items', 'Starter tools granted in a run: Potion 254041, Regeneration Matrix 97895, Magical Escape 254042',
     'ItemMagicalEscape', 'ManastormDefines.h', 'kept'),
    ('gadget_loadout', 'Four loadout slots (0x688-0x68B), validated outside a run', 'GadgetSlotCount', 'ManastormRun.h', 'kept'),
    ('gadget_upgrades', 'Gadget upgrade ranks sold by Cogsworth at Ascension\'s extended costs: rank 1 10000 to rank 8 640000 Bonzo Bolts',
     'Gadgets', 'AscensionManastormGadgets.h', 'kept: the vendor rows and their ItemExtendedCost (identical in CoA\'s and Ascension\'s DBC)'),
    ('mobility_mixtures', 'Mobility Mixtures: moving casts for 36 class spell families inside private instances',
     'ManastormMobilityClient', 'ManastormMobilityClient.cpp',
     'adjusted: the family list is mapped to 3.3.5 class spells (Ascension classless families do not exist here)'),
    ('affix_engine', 'Affix engine: creature, boss, player and environment affixes by depth policy and unlocks',
     'ManastormAffixEngine::InitializeStage', 'ManastormAffixEngine.cpp', 'kept: the framework\'s modifier slot (Mythic+ affixes reuse it)'),
    ('depth_scaling', 'Depth scaling curve (health, damage, melee, spell) and endgame curve', 'GetScalingForDepth', 'ManastormDataStore.cpp',
     'adjusted: numbers re-checked against 3.3.5 gear in S6 (section 1b, NPCs)'),
    ('group_scaling', 'Group scaling by member count (AutoBalance curve)', 'manastorm_group_scaling', 'ManastormDataStore.cpp', 'adjusted: as above'),
    ('creature_level', 'Creature level from the members\' levels each floor', 'ResolveCreatureLevel', 'ManastormMgr.cpp', 'kept'),
    ('floor_experience', 'Floor XP: the repeatable reward quest of LFG dungeon 258 (Random Classic Dungeon) at the member\'s level, '
     'times the multiplier 1; kill XP bonus 0.3% per depth',
     'GetRandomDungeonReward', 'ManastormExperience.cpp',
     "adjusted: the random dungeon by the member's level at completion (258 to 60, 259 to 70, 261 to 79: A 25.4, "
     'floor_xp_by_level.tsv); at the level cap a floor gives no XP and nothing in its place, as CoA (review 7 finding 9)'),
    ('progression_unlocks', 'Unlocks: introduction (forced next segment) and direct (affix) grants by depth', 'RecordStageCompletion',
     'ManastormProgression.cpp', 'kept'),
    ('unlock_toasts', 'Unlock toasts from ManastormMessages.dbc after 0x65E', 'SendUnlockToast', 'ManastormMgr.cpp', 'kept'),
    ('rewards', 'Per-floor rewards: Bonzo Bolts, Bedlam Bullion, gold, caches with accumulated chance',
     'ManastormRewards', 'ManastormRewards.cpp', 'adjusted: through the framework reward service; exceeded by section 7'),
    ('weekly_cache_lockout', 'Weekly cap on endgame caches (default 5)', 'WeeklyCacheLockout', 'ManastormModuleConfig.cpp', 'kept'),
    ('release_stage', 'Cache tiers follow Ascension raid release stages', 'RaidCacheStages', 'ManastormReleaseStage.h',
     "not ported: Ascension's raid release stages (design section 6's not-ported table); the cache tiers are the reward "
     "catalogue's depth/track tiers (section 7), and the test plan's C13 checks that no reward row names a stage"),
    ('cache_delivery', 'Caches delivered into bags in one transaction, pending when bags are full', 'SettlePendingCurrency',
     'ManastormRewards.cpp', 'kept'),
    ('treasure_keeper', 'Treasure Keeper: 0.5% + 0.01% per depth + 0.1% per trash kill, max 10%, one a floor; killed: 2 bonus caches '
     'and 1 ability or talent case',
     'IsActiveTreasureKeeper', 'ManastormRewards.cpp', 'adjusted: its ability/talent case items are classless rewards -> replaced (section 1b)'),
    ('greedy_demon', 'Greedy Demon: rare spawn that flees, shifts, shocks and confuses; drops gold and gear', 'ManastormGreedyDemon',
     'ManastormGreedyDemon.cpp', 'kept'),
    ('voice_of_millhouse', 'Voice of Millhouse: announcer lines by run event', 'ManastormVoiceOfMillhouse', 'ManastormVoiceOfMillhouse.cpp', 'kept'),
    ('cache_loot', 'Cache items open through native loot with level/proficiency selection', 'item_manastorm_cache', 'ManastormCacheLoot.cpp',
     'kept: pools rebuilt from our loot; raid-tier pools adjusted (section 1b)'),
    ('hub', 'Hub: Millhouse, Cogsworth, teleport pads in Stormwind and Orgrimmar', 'manastorm_hub_return', 'ManastormDataStore.cpp',
     'adjusted: hub placed in our world where it fits our routes (section 1b, maps)'),
    ('special_encounters', 'Per-dungeon private-instance fixes (doors, gongs, gates, bootstraps)', 'BootstrapSpecialEncounter',
     'ManastormMgr.cpp', 'kept: each compat script ported against our dungeon scripts'),
    ('client_ui_fixes', 'Lua UI fixes pushed at login (bitmask)', 'ManastormClientUIFixes', 'ManastormClientUIFixes.cpp',
     'replaced: our client ships the corrected UI natively'),
    ('mode1_addon_transport', 'Mode 1: reconstructed addon transport (MANASTORM prefix)', 'CLIENT_ADDON_PREFIX', 'Manastorm.cpp',
     'replaced: not ported (main\'s decision): our client speaks the native protocol (Mode 2) only'),
    ('native_protocol', 'Mode 2: native Ascension opcodes', 'ManastormNativeOpcode', 'ManastormNativeProtocol.h', 'kept: our client implements them natively'),
    ('stage_companions', 'Pets/companions captured and restored between floors', 'CaptureStageCompanions', 'ManastormMgr.cpp', 'kept'),
    ('cooldown_reset', 'Gadget cooldowns reset once per stage on entry', 'MarkStageCooldownsReset', 'ManastormMgr.cpp', 'kept'),
    ('no_normal_loot', 'Private stages give no normal kill loot, reputation or quest kill credit', 'OnPlayerPassedQuestKilledMonsterCredit',
     'Manastorm.cpp', 'kept'),
]


UNESC = re.compile(r'\\(.)')
UNESC_MAP = {'t': '\t', 'n': '\n', 'r': '\r', '\\': '\\'}


def unesc(s):
    """undo manastorm_extract.write_tsv's escaping; \\N (NULL) reads as ''."""
    if s == '\\N':
        return ''
    return UNESC.sub(lambda m: UNESC_MAP.get(m.group(1), m.group(1)), s) if '\\' in s else s


MECHANIC_FACTS = {
    # mechanic id: [(the number as the row shows it, kind, where, what must hold)]
    'segment_selection': [('3', 'src', 'ManastormRun.h', r'RecentObjectiveHistoryLimit\s*=\s*3\b')],
    'endgame_track': [('0', 'src', 'ManastormGenerator.cpp', r'expectedDifficulty\s*=\s*endgame\s*\?\s*uint8\(2\)\s*:\s*uint8\(0\)'),
                      ('2', 'src', 'ManastormDataStore.cpp', r'segment\.Difficulty\s*==\s*2')],
    'modes': [('4', 'src', 'ManastormDefines.h', r'memberCount\s*==\s*3\)\s*return ManastormMode::Trio;\s*return ManastormMode::Group'),
              ('15', 'src', 'ManastormDefines.h', r'MaxMembers\s*=\s*15\b')],
    'preparation_protection': [('93306', 'src', 'ManastormMgr.cpp', r'SPELL_SAFETY_BUBBLE\s*=\s*93306\b'),
                               ('93307', 'src', 'ManastormMgr.cpp', r'SPELL_SAFETY_BUBBLE_HELPER\s*=\s*93307\b'),
                               ('120', 'src', 'ManastormRun.h', r'PreparationProtectionMs\s*=\s*120000\b'),
                               ('8', 'src', 'ManastormMgr.cpp', r'GetExactDist\(\s*entrance->position_x,\s*entrance->position_y,\s*entrance->position_z\s*\)\s*>\s*8\.0f')],
    'chaotic_link': [('25', 'src', 'ManastormMgr.cpp', r'CHAOTIC_LINK_HEALTH_PER_STACK\s*=\s*0\.25\b'),
                     ('10', 'src', 'ManastormMgr.cpp', r'CHAOTIC_LINK_DAMAGE_PER_STACK\s*=\s*0\.10?\b'),
                     ('0x67F', 'src', 'ManastormNativeProtocol.h', r'ChaoticLink\s*=\s*0x67F\b')],
    'objective_skull': [('7', 'src', 'ManastormMgr.cpp', r'ENDLESS_OBJECTIVE_SKULL_INDEX\s*=\s*7\b')],
    'stage_completion': [('5', 'src', 'ManastormMgr.cpp', r'STAGE_TRANSITION_DELAY_MS\s*=\s*5000\b')],
    'stage_portal': [('80910', 'src', 'ManastormMgr.cpp', r'NPC_STAGE_PORTAL\s*=\s*80910\b'),
                     ('93305', 'src', 'ManastormMgr.cpp', r'SPELL_STAGE_PORTAL\s*=\s*93305\b')],
    'cogsley': [('80919', 'src', 'ManastormMgr.cpp', r'NPC_COGSLEY\s*=\s*80919\b')],
    'leave_and_fail': [('0x665', 'src', 'ManastormNativeProtocol.h', r'Leave\s*=\s*0x665\b')],
    'heart_drop': [('75', 'src', 'ManastormMgr.cpp', r'HEART_TRASH_CHANCE_PCT\s*=\s*75\b'),
                   ('90', 'src', 'ManastormMgr.cpp', r'threshold\s*=\s*90;\s*threshold\s*>=\s*10;\s*threshold\s*-=\s*10'),
                   ('10', 'src', 'ManastormMgr.cpp', r'threshold\s*>=\s*10;'),
                   ('991507', 'src', 'ManastormMgr.cpp', r'SPELL_MANASTORM_HEART_PROJECTILE\s*=\s*991507\b'),
                   ('991509', 'src', 'ManastormMgr.cpp', r'991507 -> 991509 -> 900025'),
                   ('991510', 'src', 'ManastormMgr.cpp', r'SPELL_MANASTORM_HEART_HEALING\s*=\s*991510\b')],
    'potion_charges': [('3', 'src', 'ManastormDefines.h', r'PotionMaxCharges\s*=\s*3\b'),
                       ('5', 'src', 'ManastormDefines.h', r'PotionRechargeMs\s*=\s*5000\b'),
                       ('254462', 'src', 'ManastormDefines.h', r'SpellPotionResourceRegen\s*=\s*254462\b')],
    'stage_cooldowns_reset': [('254440', 'src', 'ManastormMgr.cpp', r'gadget\.spell == 254440'),
                              ('992090', 'src', 'ManastormMgr.cpp', r'gadget\.spell == 992090'),
                              ('762608', 'src', 'ManastormMgr.cpp', r'gadget\.spell == 762608')],
    'baseline_items': [('254041', 'src', 'ManastormDefines.h', r'ItemPotion\s*=\s*254041\b'),
                       ('97895', 'src', 'ManastormDefines.h', r'ItemRegenerationMatrix\s*=\s*97895\b'),
                       ('254042', 'src', 'ManastormDefines.h', r'ItemMagicalEscape\s*=\s*254042\b')],
    'gadget_loadout': [('0x688', 'src', 'ManastormNativeProtocol.h', r'FullLoadout\s*=\s*0x688\b'),
                       ('0x68B', 'src', 'ManastormNativeProtocol.h', r'LoadoutUpdate\s*=\s*0x68B\b')],
    'gadget_upgrades': [('1', 'src', 'AscensionManastormGadgets.h', r'\{\d+, \d+, 0, \d+, 1, '),
                        ('8', 'src', 'AscensionManastormGadgets.h', r'\{\d+, \d+, \d+, \d+, 8, '),
                        ('10000', 'extcost', 4208, (1297308, 10000)),
                        ('640000', 'extcost', 4399, (1297308, 640000))],
    'mobility_mixtures': [('36', 'src', 'ManastormMobilityClient.cpp', r'std::array<uint32,\s*36>\s*FAMILIES')],
    'floor_experience': [('258', 'tsv', 'custom_manastorm_floor_experience.tsv', ('rdf_dungeon_id', '258')),
                         ('1', 'tsv', 'custom_manastorm_floor_experience.tsv', ('multiplier', '1')),
                         ('0.3', 'src', 'ManastormMgr.cpp', r'ENDLESS_XP_BONUS_PER_DEPTH\s*=\s*0\.003\b')],
    'unlock_toasts': [('0x65E', 'src', 'ManastormNativeProtocol.h', r'LevelCompleted\s*=\s*0x65E\b')],
    'weekly_cache_lockout': [('5', 'src', 'ManastormModuleConfig.cpp', r'"Manastorm\.WeeklyCacheLockout\.Limit",\s*5\)')],
    'treasure_keeper': [('0.5', 'tsv', 'custom_manastorm_treasure_keeper_rule.tsv', ('base_chance_bp', '50')),
                        ('0.01', 'tsv', 'custom_manastorm_treasure_keeper_rule.tsv', ('chance_per_depth_bp', '1')),
                        ('0.1', 'tsv', 'custom_manastorm_treasure_keeper_rule.tsv', ('chance_per_kill_bp', '10')),
                        ('10', 'tsv', 'custom_manastorm_treasure_keeper_rule.tsv', ('max_chance_bp', '1000')),
                        ('2', 'tsv', 'custom_manastorm_treasure_keeper_rule.tsv', ('bonus_cache_count', '2')),
                        ('1', 'tsv', 'custom_manastorm_treasure_keeper_rule.tsv', ('case_count', '1'))],
    'mode1_addon_transport': [('1', 'src', 'ManastormModuleConfig.cpp', r'requestedMode\s*==\s*2\s*\?\s*ManastormClientMode::Ascension\s*:\s*ManastormClientMode::Reconstructed')],
    'native_protocol': [('2', 'src', 'ManastormModuleConfig.cpp', r'"Manastorm\.ClientMode",\s*2\)')],
}
NAME_NUMBER = re.compile(r'0x[0-9A-Fa-f]+|\d+(?:\.\d+)?')


def check_mechanic_facts(src_text, data, coa_dbc, mutate=False):
    """Every number a mechanic row shows is a fact the reference holds: in its source, CoA's DBC or the extract."""
    import struct as st
    fails = []
    ext = {}
    p = coa_dbc / 'ItemExtendedCost.dbc'
    if p.exists():
        b = p.read_bytes()
        _, n, f, rs, ss = st.unpack('<4s4I', b[:20])
        for i in range(n):
            u = st.unpack_from(f'<{f}I', b, 20 + i * rs)
            ext[u[0]] = [(u[4 + k], u[9 + k]) for k in range(5) if u[4 + k]]
    names = {m[0]: m[1] for m in MANASTORM_MECHANICS}
    if mutate:
        mid = 'preparation_protection'
        names[mid] = names[mid].replace('120 s', '90 s')
        print(f'mutation: mechanic {mid} shown as "{names[mid]}"')
    for mid, nm in names.items():
        facts = MECHANIC_FACTS.get(mid, [])
        shown = {f[0] for f in facts}
        for tok in NAME_NUMBER.findall(nm):
            if tok not in shown and not re.fullmatch(r'0x[0-9A-Fa-f]+', tok) and tok not in shown:
                fails.append(f'mechanic {mid}: the row shows {tok}, which no fact backs')
        for tok, kind, where, what in facts:
            if tok not in NAME_NUMBER.findall(nm):
                fails.append(f'mechanic {mid}: fact {tok} not shown in the row')
            if kind == 'src':
                if not re.search(what, src_text.get(where, ''), re.S):
                    fails.append(f'mechanic {mid}: {tok} not in {where} ({what})')
            elif kind == 'tsv':
                col, val = what
                rows = [r for r in read_tsv(data / where) if r.get('final') == 'module']
                if not rows or any(r.get(col) != val for r in rows):
                    fails.append(f'mechanic {mid}: {where} {col} is not {val}')
            elif kind == 'extcost':
                if what not in ext.get(where, []):
                    fails.append(f'mechanic {mid}: ItemExtendedCost {where} is not {what}')
    return fails


def read_tsv(path):
    if not path.exists():
        return []
    with open(path, encoding='utf-8', newline='') as f:
        r = csv.reader(f, delimiter='\t', quoting=csv.QUOTE_NONE)
        head = next(r, None)
        rows = [dict(zip(head, (unesc(c) for c in row))) for row in r]
    # a custom table keeps every authored version of a record: the module's final one first, then the repack's
    if head and 'final' in head:
        rows.sort(key=lambda d: (d.get('final') != 'module', 'db' not in (d.get('sources') or '').split(';')))
    return rows


def git(ref, *args):
    return subprocess.run(['git', '-C', str(ref), *args], capture_output=True, text=True, encoding='utf-8',
                          errors='replace').stdout


def dbc_ids(path, name_field=None):
    """id -> enUS name (or '') of a WDBC file."""
    if not path.exists():
        return {}
    b = path.read_bytes()
    _, n, f, rs, ss = struct.unpack('<4s4I', b[:20])
    sb = b[20 + n * rs:]
    out = {}
    for i in range(n):
        o = 20 + i * rs
        rid = struct.unpack_from('<I', b, o)[0]
        nm = ''
        if name_field is not None:
            so = struct.unpack_from('<I', b, o + 4 * name_field)[0]
            if 0 < so < len(sb):
                nm = sb[so:sb.index(bytes(1), so)].decode('utf-8', 'replace')
        out[rid] = nm
    return out


def stock_ids(core, table):
    """entry ids in our AzerothCore base dump of a table (first column of each tuple)."""
    p = core / 'data' / 'sql' / 'base' / 'db_world' / f'{table}.sql'
    ids = set()
    if p.exists():
        for m in re.finditer(r'^\((\d+),', p.read_text(encoding='utf-8', errors='replace'), re.M):
            ids.add(int(m.group(1)))
    return ids


class Ids:
    def __init__(self):
        self.rows = collections.OrderedDict()   # (kind, id) -> dict(name, source, disposition)

    def add(self, kind, ident, name='', source='', disposition=''):
        name = re.sub(r'[\x00-\x1f]+', ' ', name or '').strip()
        key = (kind, str(ident))
        if key not in self.rows:
            self.rows[key] = {'name': name, 'source': source, 'disposition': disposition}
        else:
            r = self.rows[key]
            if name and not r['name']:
                r['name'] = name
            if source and source not in r['source'] and len(r['source']) < 160:
                r['source'] = (r['source'] + '; ' + source) if r['source'] else source
            if disposition and not r['disposition']:
                r['disposition'] = disposition


def table_index(data):
    cols = {}
    for r in read_tsv(data / 'table_columns.tsv'):
        cols[r['table'].lower()] = r['columns'].split(',') if r['columns'] else []
    return cols


REF_TEXT = re.compile(r'field (\d+) \(([^)]*)\) (-?\d+) -> (-?\d+) \((\w+) moved on client and realm\)')


def walk_summary(ids):
    """the walk's counts for summary_server.tsv (S3 review 5, finding 7)"""
    per = collections.Counter(k for k, _ in ids.rows)
    req = collections.Counter(st.split(' as ')[0].split(' (')[0] for _, st in ids.required.values())
    out = [('walk.checklist.rows', len(ids.rows)), ('walk.spell_set.appended', len(ids.appended)),
           ('walk.spell_set.renumbered', sum(1 for t in ids.appended.values() if isinstance(t[3], int))),
           ('walk.spell_set.adjusted', len(ids.adjusted)), ('walk.spell_required', len(ids.required))]
    out += [(f'walk.spell_required.{k.replace(" ", "_")}', n) for k, n in sorted(req.items())]
    out += [(f'walk.checklist.{k}', n) for k, n in sorted(per.items())]
    return out


def write_summary(data, rows):
    """merge the walk's keys into summary_server.tsv, keeping the load checks' (load.*) as they are"""
    p = data / 'summary_server.tsv'
    keep = [(r['key'], r['value']) for r in read_tsv(p) if not r['key'].startswith('walk.')] if p.exists() else []
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write('key\tvalue\n')
        for k, v in sorted(rows) + keep:
            f.write(f'{k}\t{v}\n')


def append_text(ids):
    return ('spell\tname\tsource (why the port needs it)\ton agent 2\'s client list (assets_dbc_rows.tsv)\t'
            'old id (renumbered: spell_renumber.tsv)\tclient row\trealm row\n' +
            ''.join('\t'.join(str(x).replace('\t', ' ') for x in (sid,) + tuple(ids.appended[sid])) + '\n'
                    for sid in sorted(ids.appended)))


def plan_moves(data):
    """Agent 2's plan: (table, CoA id) -> the id the plan gives it (assets_dbc_collisions.tsv proposed_id, a collision that
    moves), and table -> (range start, range end) of its moved block (assets_id_ranges.tsv). Read at every run, never kept."""
    moves = {}
    for r in read_tsv(data / 'assets_dbc_collisions.tsv'):
        if r['status'].startswith('collision') and r['proposed_id'] and r['proposed_id'] != r['id']:
            moves[(r['table'], int(r['id']))] = int(r['proposed_id'])
    ranges = {}
    for r in read_tsv(data / 'assets_id_ranges.tsv'):
        if r.get('range_start', '').lstrip('-').isdigit() and r.get('range_end', '').lstrip('-').isdigit():
            ranges[r['table']] = (int(r['range_start']), int(r['range_end']))
    return moves, ranges


def plan_ref_fails(rows, moves, ranges, coa_rows=None):
    """S3 review 4 follow-up: every moved index id an appended spell's client or realm row names is the plan's own, inside the
    plan's block for its table; and (given CoA's rows) every index field the plan moves is rewritten. rows: (spell, side, text)."""
    fails = []
    for sid, side, text in rows:
        named = {}
        for m in REF_TEXT.finditer(text or ''):
            f, old, new, tb = int(m.group(1)), int(m.group(3)), int(m.group(4)), m.group(5)
            named[f] = (tb, old, new)
            want = moves.get((tb, old))
            if want is None:
                fails.append(f'spell {sid} {side}: field {f} names {tb} {old} -> {new}, a move the plan does not make')
            elif new != want:
                fails.append(f'spell {sid} {side}: field {f} names {tb} {old} -> {new}; the plan gives {want}')
            lo_hi = ranges.get(tb)
            if lo_hi and not lo_hi[0] <= new <= lo_hi[1]:
                fails.append(f'spell {sid} {side}: field {f} names {tb} {new}, outside the plan\'s block {lo_hi[0]}-{lo_hi[1]}')
        v = (coa_rows or {}).get(sid)
        if v:
            for f, tb in INDEX_FIELDS.items():
                if (tb, v[f]) in moves and f not in named:
                    fails.append(f'spell {sid} {side}: field {f} is {tb} {v[f]}, which the plan moves to {moves[(tb, v[f])]}, '
                                 f'and the row does not rewrite it')
    return fails


def mechanic_spells(data, coa_dbc, src_text):
    """S3 review 6, suggestion 10: a mechanic row's spells with their numbers from CoA's Spell.dbc and index DBCs: cast time,
    cooldown (RecoveryTime / CategoryRecoveryTime), duration, radius, base points and triggers. A mechanic's spells are the
    spell IDs its name shows and the Manastorm spell constants of its anchor file (cpp_spell_constants.tsv)."""
    def dbc(name, fmt):
        p = coa_dbc / name
        if not p.exists():
            return {}
        b = p.read_bytes()
        _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
        return {struct.unpack_from('<I', b, 20 + i * rs)[0]: struct.unpack_from(fmt, b, 20 + i * rs + 4) for i in range(n)}
    dur, rad, cast = dbc('SpellDuration.dbc', '<iii'), dbc('SpellRadius.dbc', '<fff'), dbc('SpellCastTimes.dbc', '<iii')
    const_by_file = collections.defaultdict(set)
    for r in read_tsv(data / 'cpp_spell_constants.tsv'):
        if r['verdict'] == 'Manastorm spell':
            v = int(r['value'], 16) if r['value'].lower().startswith('0x') else int(r['value'])
            const_by_file[r['file'].split('/')[-1]].add(v)
    coa_ids = dbc_ids(coa_dbc / 'Spell.dbc', 136) if (coa_dbc / 'Spell.dbc').exists() else {}
    cache = {}
    # a number in a mechanic's name is its spell only if it is a Manastorm spell (appended, or a Manastorm constant)
    valid = {int(r['spell']) for r in read_tsv(data / 'spell_append.tsv')} | {v for vs in const_by_file.values() for v in vs}

    def numbers(nm, fname):
        named_ = {int(x) for x in re.findall(r'\b(\d{4,8})\b', nm)}
        # a file's constants count only for a file of that one mechanic: never ManastormMgr.cpp's or ManastormDefines.h's
        cand = sorted(named_ | (const_by_file.get(fname, set()) if fname not in ('ManastormMgr.cpp', 'ManastormDefines.h') and not named_ else set()))
        cand = [c for c in cand if c in coa_ids and c in valid][:8]
        if not cand:
            return ''
        want = [c for c in cand if c not in cache]
        if want:
            cache.update(spell_rows(coa_dbc / 'Spell.dbc', want))
        out = []
        for c in cand:
            v = cache.get(c)
            if not v:
                continue
            d = dur.get(v[40], (0,))[0] if v[40] else 0
            r_ = sorted({round(rad.get(v[f], (0.0,))[0], 1) for f in (92, 93, 94) if v[f]})
            ct = cast.get(v[28], (0,))[0] if v[28] else 0
            bp = [struct.unpack('<i', struct.pack('<I', v[f]))[0] + 1 for f in (80, 81, 82) if v[71 + f - 80]]
            tr = [v[f] for f in (116, 117, 118) if v[f]]
            out.append(f'{c} {coa_ids.get(c, "")}: cast {ct} ms, cooldown {v[29]} ms (category {v[30]} ms), duration {d} ms'
                       + (f', radius {"/".join(map(str, r_))} yd' if r_ else '') + (f', base points {"/".join(map(str, bp))}' if bp else '')
                       + (f', triggers {"/".join(map(str, tr))}' if tr else ''))
        return '; '.join(out)
    return numbers


# Section 19 of the design (MANASTORM_SERVER_PORT.md, "better than CoA"): each row's checklist rows, whose Better column it fills
BETTER_MAP = {
    'run_restart': [('mechanic', 'run_lifecycle'), ('mechanic', 'reconnect')],
    'double_grant': [('mechanic', 'rewards'), ('mechanic', 'stage_completion'), ('mechanic', 'cache_delivery')],
    'xp_cap_money_withdrawn': [('mechanic', 'floor_experience')],
    'deferred_persist': [('mechanic', 'floor_experience'), ('table', 'character_manastorm_pending_experience')],
    'baseline_items': [('mechanic', 'baseline_items_removal')],
    'flex_health': [('mechanic', 'flex_health')],
    'minimum_range_lift': [('mechanic', 'minimum_range_lift')],
    'greedy_pool': [('mechanic', 'greedy_demon')],
    'data_faults': [('mechanic', 'hub'), ('mechanic', 'depth_scaling'), ('mechanic', 'special_encounters')],
    'graveyards': [('mechanic', 'release_by_floor')],
    'store_isolation': [('table', 'smart_scripts'), ('table', 'creature_template')],
    'carried_frames': [('ui_frame', '*')],
    'scale': [('ui_frame', '*'), ('ui_native', '*')],
    'visuals_native': [('map', '*')],
    'perf_floor': [('mechanic', 'private_instance'), ('mechanic', 'stage_transition')],
    'reuse_framework': [('mechanic', 'run_lifecycle'), ('state', '*')],
    'fault_arugal': [('mechanic', 'arugal_curse')],
    'fault_jammalan': [('mechanic', 'jammalan_hex')],
    'fault_starter_items': [('mechanic', 'baseline_items_removal')],
    'fault_companions': [('mechanic', 'stage_companions')],
    'fault_destructo': [('mechanic', 'destructo_possession')],
    'fault_cogsworth': [('mechanic', 'cogsworth_rank_display')],
    'fault_prep_protection': [('mechanic', 'preparation_protection')],
    'fault_config_missing': [('config', '*')],
    'fault_script_unassigned': [('mechanic', 'cache_loot'), ('script', '*')],
    'fault_doc_drift': [('mechanic', 'doc_drift')],
    'fault_potion': [('mechanic', 'potion_charges')],
    'theme_floor_safety': [('mechanic', 'stage_departure'), ('mechanic', 'segment_selection')],
    'theme_ui_fixes': [('mechanic', 'client_ui_fixes')],
    'theme_difficulty_restore': [('mechanic', 'difficulty_restore')],
    'theme_offline_restart': [('mechanic', 'reconnect'), ('mechanic', 'run_lifecycle')],
    'theme_activation_failure': [('mechanic', 'stage_activation')],
    'theme_spawn_loops': [('mechanic', 'special_encounters')],
    'theme_multiplayer': [('mechanic', 'modes')],
    'fault_crashes': [('mechanic', 'crash_baseline')],
    'theme_cache_delivery': [('mechanic', 'cache_delivery')],
    'theme_heart_effects': [('mechanic', 'heart_drop')],
    'theme_keybind': [('mechanic', 'addon_keybind')],
    'theme_voice_millhouse': [('mechanic', 'voice_of_millhouse')],
    'theme_ironaya': [('mechanic', 'ironaya_bootstrap')],
    'theme_rend_merge': [('mechanic', 'rend_stadium_guard')],
    'theme_dual_realm': [('mechanic', 'dual_realm')],
    'deleted_character_rows': [('mechanic', 'deleted_character_rows')],
    'theme_interface': [('ui_frame', '*'), ('ui_button', '*'), ('ui_transition', '*')],
    'theme_release': [('mechanic', 'release_stage')],
    'theme_rewards': [('mechanic', 'rewards')],
    'theme_integration': [('table', '*')],
    'coa_open_creature_replacement': [('mechanic', 'creature_replacement')],
    'coa_open_0x9bd': [('mechanic', 'record_0x9bd')],
    'coa_open_messages_word3': [('mechanic', 'messages_word3'), ('message', '*')],
    'coa_open_restart': [('mechanic', 'run_lifecycle'), ('mechanic', 'reconnect')],
    'coa_open_eventless': [('mechanic', 'stage_completion')],
    'coa_client_tables': [('stage', "~adjusted: Ascension's values win"), ('message', "~adjusted: Ascension's values win")],
}
# a withdrawn row (its key ends in _withdrawn): no checklist row may still claim what it withdrew
WITHDRAWN = {'xp_cap_money_withdrawn': re.compile(r"max-level money|RewardMoneyMaxLevel|XP past the cap pays|paid as (its|the) "
                                                  r"quest|converted? (in)?to (that )?money|money at the (level )?cap", re.I)}


def section19(port_md):
    """the rows of design section 19's table: (key, better, where, measured by). The key (its first column) is how the walk
    matches a row to its checklist rows, so a row's wording may change freely."""
    t = port_md.read_text(encoding='utf-8') if port_md.exists() else ''
    m = re.search(r'^## 19\..*?(?=^## )', t, re.M | re.S)
    rows = []
    for ln in (m.group(0) if m else '').splitlines():
        c = [x.strip() for x in ln.strip().strip('|').split('|')]
        if ln.startswith('|') and c and c[0] not in ('Key', 'Better') and not set(c[0]) <= set('-: '):
            rows.append(tuple([c[0].strip('`')] + c[1:]))
    return rows


# ScriptNames that are a marker another CoA module reads, not a script: their rows are CoA's own world content, not ported
NOT_PORTED_MARKERS = {'worldforged_pickup': "CoA's Worldforged pickups: mod-worldforged-pickups reads the name as a marker "
                                            "(WorldforgedPickups.cpp:19); CoA's own world content, not Manastorm's (section 1b)"}

def script_registry(roots, base):
    """script name -> its file, over every .cpp under the roots (ScriptObject constructors, Register* macros, new X())"""
    out = {}
    rx = re.compile(r'Register\w*WithArgs\(\s*\w+\s*,\s*"(\w+)"|(?:Script|Loader|AI|ScriptPair|>)\(\s*"(\w+)"|'
                    r'Register\w*\(\s*(\w+)\s*[,)]|new\s+(\w+)\s*\(\s*\)')
    for root in roots:
        if not root.exists():
            continue
        for f in sorted(root.rglob('*.cpp')):
            tx = f.read_text(encoding='utf-8', errors='replace')
            for m in rx.finditer(tx):
                nm = m.group(1) or m.group(2) or m.group(3) or m.group(4)
                out.setdefault(nm, f'{f.relative_to(base).as_posix()}:{tx.count(chr(10), 0, m.start()) + 1}')
    return out


def port_script_names(data, ref, our_core):
    """ScriptName -> (the port rows naming it, where it is defined): 'ours: <file>' when our core registers it, CoA's file
    otherwise, None when neither does. The port rows are those manastorm_load_checks.script_owners reads."""
    named = collections.defaultdict(list)
    for table, kfile, key in (('creature_template', 'creatures.tsv', 'entry'), ('gameobject_template', 'gameobjects.tsv', 'entry'),
                              ('item_template', 'quests_loot_vendors.tsv', 'entry'), ('creature', 'spawns.tsv', 'guid'),
                              ('gameobject', 'gameobjects.tsv', 'guid')):
        stock = stock_ids(our_core, table)
        for d in rows_of(data, kfile, table):
            if 'db' not in (d.get('_sources') or '').split(';'):
                continue   # the repack's row is CoA's current state (as the load checks read it)
            if d.get('ScriptName') and str(d.get(key, '')).isdigit() and int(d[key]) not in stock:
                named[d['ScriptName']].append(f'{table} {d[key]}')
    copied = {(r['kind'], r["CoA's guid (continent)"]) for r in read_tsv(data / 'floor_spawn_remap.tsv') if r['disposition'] == 'copied'}
    for r in read_tsv(data / 'floor_coa_spawns.tsv'):
        d = json.loads(r['row'])
        if d.get('ScriptName') and (r['kind'], str(d.get('guid'))) in copied:
            named[d['ScriptName']].append(f'{r["kind"]} {d.get("guid")} (native floor copy)')
    for r in read_tsv(data / 'overlay_diffs.tsv'):
        if r['field'] == 'ScriptName' and r['class'] in ('kept', 'adjusted') and r["CoA's (repack)"]:
            named[r["CoA's (repack)"]].append(f'overlay creature_template {r["key"]}')
    for r in read_tsv(data / 'spell_script_coa_bindings.tsv'):
        named[r['ScriptName']].append(f'spell_script_names {r["spell_id"]}')
    for d in rows_of(data, 'spells.tsv', 'spell_script_names'):
        if 'db' in (d.get('_sources') or '').split(';'):
            named[d['ScriptName']].append(f'spell_script_names {d.get("spell_id")} (the module)')
    for r in read_tsv(data / 'spell_index_coa_rows.tsv'):
        if r.get('ScriptName (owed rows)'):
            named[r['ScriptName (owed rows)']].append(f'creature_template {r["entry"]} (owed)')
    ours = script_registry([our_core / 'src' / 'server', our_core / 'modules'], our_core)
    coa = script_registry([ref / 'src', ref / 'modules'], ref)
    return {nm: (sorted(set(u)), f'ours: {ours[nm]}' if nm in ours else coa.get(nm)) for nm, u in sorted(named.items())}


def hub_return(data):
    """S3 review 4, finding 7: the hub return pad per team, decided. Team 1 has two rows: the module's snapshot (1, 6901536)
    and CoA's core update rev_20261028_10_manastorm_orgrimmar_hub_pad.sql (1, 6901539). Main's decision: the module's row.
    In CoA's replay the core's Basalthane updates delete gameobject 6901536 (rev_20260924_01 / rev_20260925_35 reuse
    6901536-6901538 for pillars on map 249), so the pad's own row is 6901539's, identical but for its GUID: it is taken as
    6901536's, and 6901539 is not ported (it would stand a second pad on the first)."""
    rows, fails = [], []
    hub = read_tsv(data / 'custom_manastorm_hub_return.tsv')
    gos = {}
    for r in read_tsv(data / 'gameobjects.tsv'):
        if r['table'] == 'gameobject':
            gos.setdefault(int(r['key']), []).append(r)
    by_team = collections.defaultdict(list)
    for r in hub:
        by_team[int(r['team_id'])].append(r)
    for team in (0, 1):
        mod = [r for r in by_team.get(team, []) if r.get('final') == 'module']
        if len(mod) != 1:
            fails.append(f'hub return team {team}: {len(mod)} module rows (one is needed)')
            continue
        g = int(mod[0]['gameobject_guid'])
        others = [int(r['gameobject_guid']) for r in by_team[team] if r is not mod[0]]
        own = gos.get(g, [])
        pad, how = None, ''
        if own:
            pad = json.loads(own[0]['data'])
            how = f'its own row (gameobjects.tsv {g}: {own[0]["sources"]})'
            for o in others:
                for r in gos.get(o, []):
                    if json.loads(r['data'])[1:] == pad[1:]:
                        how += (f'; {o} is the same pad under another GUID (CoA\'s replay deletes {g}: the core\'s Basalthane '
                                f'updates reuse it), not ported')
        else:
            mine = json.loads(gos[g][0]['data']) if gos.get(g) else None
            for o in others:
                for r in gos.get(o, []):
                    d = json.loads(r['data'])
                    if r.get('final') == 'module' and mine and d[1:] == mine[1:]:
                        pad, how = [g] + d[1:], (f'{o}\'s row, identical but for its GUID (CoA\'s replay deletes {g}: the core\'s '
                                                 f'Basalthane updates reuse it); {o} is not ported')
        if pad is None:
            fails.append(f'hub return team {team}: no pad row for gameobject {g}')
            continue
        rows.append([team, g, mod[0]['z_offset'], mod[0]['sources'], ','.join(map(str, others)) or '',
                     "main's decision (S3 review 4): the module's row" if others else 'one row', how,
                     json.dumps(pad, separators=(',', ':'))])
    return rows, fails


def rows_of(data, kind_file, table):
    """decoded rows of one table in a kind TSV: dicts of column -> value."""
    cols = table_index(data).get(table.lower(), [])
    out = []
    for r in read_tsv(data / kind_file):
        if r['table'].lower() != table.lower():
            continue
        d = json.loads(r['data'])
        if isinstance(d, list):
            d = dict(zip(cols, d))
        d['_sources'] = r['sources']
        d['_via'] = r['via']
        out.append(d)
    return out


RAID_WORDS = re.compile(r'molten core|blackwing|ahn.?qiraj|naxxramas|zul.?gurub|onyxia|ascended|black temple|hyjal|sunwell|'
                        r'karazhan|gruul|magtheridon|serpentshrine|tempest keep|zul.?aman|\braid\b|\bmc\b|\bbwl\b|\baq\d*\b', re.I)


# The renumbered spells (spell_renumber.tsv: old -> new, who chose the new id and why). 9336100: AzerothCore sizes
# SpellMgr::mSpellInfoMap and the DBC store by the highest id (SpellMgr.cpp:3064). 388090: our client's toys appendix
# holds it (agent 2's collision plan). Every reference is in spell_renumber_refs.tsv. 2100261 stays (main's reversal:
# 252 checklist spells lie above it already).
def renumber_table(data):
    out = {}
    for r in read_tsv(data / 'spell_renumber.tsv'):
        if r['spell'].isdigit() and r['new id'].isdigit():
            out[int(r['spell'])] = int(r['new id'])
    return out


INDEX_FIELDS = {1: 'SpellCategory', 18: 'SpellFocusObject', 28: 'SpellCastTimes', 40: 'SpellDuration', 46: 'SpellRange',
                92: 'SpellRadius', 93: 'SpellRadius', 94: 'SpellRadius', 222: 'TotemCategory', 223: 'TotemCategory',
                224: 'AreaGroup', 226: 'SpellRuneCost', 131: 'SpellVisual', 132: 'SpellVisual', 133: 'SpellIcon', 134: 'SpellIcon'}
INDEX_FIELD_NAMES = {1: 'Category', 18: 'RequiresSpellFocus', 28: 'CastingTimeIndex', 40: 'DurationIndex', 46: 'RangeIndex',
                     92: 'EffectRadiusIndex[0]', 93: 'EffectRadiusIndex[1]', 94: 'EffectRadiusIndex[2]', 222: 'TotemCategory[0]',
                     223: 'TotemCategory[1]', 224: 'AreaGroupId', 226: 'RuneCostID', 131: 'SpellVisual[0]', 132: 'SpellVisual[1]',
                     133: 'SpellIconID', 134: 'ActiveIconID'}


def tsv_text(v):
    """a cell's text, every byte kept: backslash, tab, line feed and carriage return escaped as \\\\, \\t, \\n, \\r"""
    return str(v).replace('\\', '\\\\').replace('\t', '\\t').replace('\n', '\\n').replace('\r', '\\r')


def spell_rows(path, wanted):
    """spell id -> its 234 fields (strings decoded) from a 3.3.5-layout Spell.dbc, for the wanted ids."""
    b = Path(path).read_bytes()
    _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
    sb = b[20 + n * rs:]
    wanted = set(wanted)
    strings = {1 + i for i in ()} | set(range(136, 204)) - {152, 169, 186, 203}
    out = {}
    for i in range(n):
        sid = struct.unpack_from('<I', b, 20 + i * rs)[0]
        if sid in wanted:
            v = list(struct.unpack_from(f'<{f}I', b, 20 + i * rs))
            for c in strings:
                v[c] = sb[v[c]:sb.index(b'\0', v[c])].decode('utf-8', 'replace') if v[c] < len(sb) else ''
            out[sid] = v
    return out


def stock_script_constant(our_core, why, sid):
    """'boss script NAME (entry) src/...:LINE' for a constant our core's same file defines with the same value: its path:line"""
    m = re.search(r' (src/\S+):(\d+)$', why or '')
    if not m:
        return None
    f = Path(our_core) / m.group(1)
    if not f.exists():
        return None
    lines = f.read_text(encoding='utf-8', errors='replace').splitlines()
    i = int(m.group(2)) - 1
    return f'{m.group(1)}:{m.group(2)}' if 0 <= i < len(lines) and re.search(rf'=\s*{sid}\b', lines[i]) else None


def spell_triggers(path):
    """spell id -> its three EffectTriggerSpell values, from a 3.3.5-layout Spell.dbc."""
    if not path.exists():
        return {}
    b = path.read_bytes()
    _, n, f, rs, ss = struct.unpack('<4s4I', b[:20])
    out = {}
    for i in range(n):
        o = 20 + i * rs
        tr = struct.unpack_from('<3I', b, o + 116 * 4)
        if any(tr):
            out[struct.unpack_from('<I', b, o)[0]] = tr
    return out


def collect(data, ref, coa_dbc, our_dbc, our_core, inject_nonspell=False, inject_missing_script=False, mutate_mechanic=False,
            inject_missing_store_spell=False, mutate_renumber=False, mutate_required=False, mutate_adjusted=False,
            mutate_index_ref=False, mutate_better=False, mutate_withdrawn=False, mutate_none_test=False, mutate_word3=False):
    ids = Ids()
    appended = {}   # spell -> (name, source, on agent 2's client list): the spells the migrations append
    ids.appended = appended
    client_list = {int(r['id']) for r in read_tsv(data / 'assets_dbc_rows.tsv') if r['table'] == 'Spell'}
    collision = {int(r['id']): (r['status'], r['ours_at'], r['proposed_id']) for r in read_tsv(data / 'assets_dbc_collisions.tsv')
                 if r['table'] == 'Spell'}
    renumber = renumber_table(data)
    coa_rows = spell_rows(coa_dbc / 'Spell.dbc', range(1300179, 1300186))
    mobility_rows = ids.mobility_rows = {}
    if mutate_renumber:
        renumber[9336100] = 2100004
        print('mutation: spell 9336100 renumbered to 2100004, an appended spell of its own')
    our_spells = dbc_ids(our_dbc / 'Spell.dbc')
    coa_spells = dbc_ids(coa_dbc / 'Spell.dbc', 136)
    our_maps = dbc_ids(our_dbc / 'Map.dbc', 5)
    coa_maps = dbc_ids(coa_dbc / 'Map.dbc', 5)
    stock_ct = stock_ids(our_core, 'creature_template')
    stock_go = stock_ids(our_core, 'gameobject_template')
    stock_it = stock_ids(our_core, 'item_template')
    stock_tele = stock_ids(our_core, 'game_tele')
    closure = collections.defaultdict(dict)
    for r in read_tsv(data / 'closure.tsv'):
        closure[r['kind']][int(r['id'])] = r['first_reason']

    # names from the extracted templates
    def names(kind_file, table, idcol, namecol):
        out = {}
        for d in rows_of(data, kind_file, table):
            try:
                out[int(d.get(idcol))] = d.get(namecol) or ''
            except (TypeError, ValueError):
                pass
        return out
    ct_names = names('creatures.tsv', 'creature_template', 'entry', 'name')
    go_names = names('gameobjects.tsv', 'gameobject_template', 'entry', 'name')
    it_names = names('quests_loot_vendors.tsv', 'item_template', 'entry', 'name')
    tele = {}
    for d in rows_of(data, 'areatriggers_teleports.tsv', 'game_tele'):
        try:
            tele[int(d['id'])] = (d.get('name') or '', int(d.get('map') or 0))
        except (TypeError, ValueError, KeyError):
            pass

    # stages and maps
    segs = read_tsv(data / 'custom_manastorm_segment.tsv')
    seg_ids = set()
    for s in segs:
        if s['sources'] == '' or not s.get('segment_id'):
            continue
        sid = int(s['segment_id'])
        if sid in seg_ids:
            continue
        seg_ids.add(sid)
        mp = int(s['runtime_map_id'] or 0) or int(s['map_id'] or 0)
        obj = int(s['runtime_objective_creature_entry'] or 0) or int(s['objective_creature_entry'] or 0)
        track = 'endgame' if s['difficulty'] == '2' else 'normal' if s['difficulty'] == '0' else f'difficulty {s["difficulty"]}'
        mname = coa_maps.get(mp, '')
        nm = f'{mname or "map " + str(mp)}: {ct_names.get(obj, "creature " + str(obj))} ({track}, depth {s["min_depth"]}-{"any" if s["max_depth"] in ("", "0") else s["max_depth"]}, weight {s["weight"]}, enabled {s["enabled"]})'
        if mp not in our_maps:
            disp = f'adjusted: map {mp} is not in our Map.dbc; brought by agent 2, row to main'
        elif s['enabled'] != '1':
            disp = 'kept as CoA has it: disabled in CoA (enabled 0); ported disabled'
        else:
            disp = 'kept: floor on a 3.3.5 map, private instance, framework stage'
        ids.add('stage', sid, nm, 'manastorm_segment', disp)
    for r in read_tsv(data / 'dbc_Manastorm.tsv'):
        ids.add('stage', int(r['segment_id']), '', 'Manastorm.dbc', 'kept')
    for mp, why in closure.get('map', {}).items():
        disp = 'kept: 3.3.5 map' if mp in our_maps else 'adjusted: not in our Map.dbc (agent 2 / main)'
        ids.add('map', mp, coa_maps.get(mp, ''), why, disp)

    # mechanics (anchored)
    src_text = {}
    for p in sorted((ref / MODULE / 'src').glob('*')):
        src_text[p.name] = p.read_text(encoding='utf-8', errors='replace')
    for n in git(ref, 'grep', '-il', 'manastorm', 'HEAD', '--', 'src').split('\n'):
        n = n.strip().split(':', 1)[-1]
        if n:
            src_text[Path(n).name] = (ref / n).read_text(encoding='utf-8', errors='replace')
    # the raid difficulty module (flex health) and agent 2's client read (the minimum-range patch), for their anchors
    for p_ in sorted((ref / 'modules' / 'mod-coa-raid-difficulty' / 'src').glob('*.cpp')):
        src_text.setdefault(p_.name, p_.read_text(encoding='utf-8', errors='replace'))
    for rel_ in ('src/server/coa/AscensionTinkerSummons.cpp', f'{MODULE}/data/sql/db-world/base/11_manastorm_hub_vendors.sql'):
        if (ref / rel_).exists():
            src_text.setdefault(Path(rel_).name, (ref / rel_).read_text(encoding='utf-8', errors='replace'))
    for rel_ in (f'{MODULE}/docs/EXPERIENCE_POLICY.md', f'{MODULE}/README.md', f'{MODULE}/tests/test_manastorm_dual_realm.py',
                 f'{MODULE}/client/overlay/Interface/FrameXML/UIParent.lua',
                 'src/server/scripts/EasternKingdoms/BlackrockMountain/BlackrockSpire/boss_rend_blackhand.cpp',
                 'src/server/coa/AscensionManastorm.cpp'):
        if (ref / rel_).exists():
            src_text.setdefault(Path(rel_).name, (ref / rel_).read_text(encoding='utf-8', errors='replace'))
    arch_ = data.parent / 'MANASTORM_REFERENCE_ARCHITECTURE.md'
    if arch_.exists():
        src_text['MANASTORM_REFERENCE_ARCHITECTURE.md'] = arch_.read_text(encoding='utf-8', errors='replace')
    inv = data.parent / 'MANASTORM_ASSET_INVENTORY.md'
    if inv.exists():
        src_text['MANASTORM_ASSET_INVENTORY.md'] = inv.read_text(encoding='utf-8', errors='replace')
    missing_anchor = []
    mech_spells = mechanic_spells(data, coa_dbc, src_text)
    for mid, nm, anchor, fname, disp in MANASTORM_MECHANICS:
        t = src_text.get(fname, '')
        if anchor not in t:
            missing_anchor.append(f'{mid}: anchor {anchor!r} not in {fname}')
        line = t[:t.find(anchor)].count('\n') + 1 if anchor in t else 0
        nums = mech_spells(nm, fname)
        ids.add('mechanic', mid, nm, f'{fname}:{line}', disp + (f'; numbers (CoA Spell.dbc): {nums}' if nums else ''))

    # affixes, unlocks, messages, rewards
    for r in read_tsv(data / 'custom_manastorm_affix_catalog.tsv'):
        disp = 'kept: Manastorm affix, as CoA has it' + ('' if r['enabled'] == '1' else ' (disabled in CoA)')
        if int(r['affix_id'] or 0) in renumber or int(r['root_spell_id'] or 0) in renumber:
            disp = 'adjusted: its root spell is renumbered into our dense block (S3), every reference rewritten (spell_renumber_refs.tsv)'
        ids.add('affix', r['affix_id'], r['name'], 'manastorm_affix_catalog', disp)
    for r in read_tsv(data / 'custom_manastorm_unlock.tsv'):
        ids.add('unlock', r['unlock_id'], f'kind {r["unlock_kind"]} at depth {r["trigger_depth"]}', 'manastorm_unlock', 'kept')
    for r in read_tsv(data / 'custom_manastorm_unlock_message.tsv'):
        ids.add('message', r['message_id'], r['title'], 'manastorm_unlock_message', 'kept')
    for r in read_tsv(data / 'dbc_ManastormMessages.tsv'):
        ids.add('message', r['id'], r['title_enUS'], 'ManastormMessages.dbc', 'kept')
    # the reward catalogue (MANASTORM_REWARDS.md): an item a row of it replaces is not ported, and every checklist row of that
    # item or of a reward naming it says so (main's S5 decision; manastorm_catalogue.py, manastorm_s5_migrate.py --check)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import manastorm_catalogue as mcat
    cat_rows = mcat.rows()
    adjusted_text = {int(r['key']): r['checklist disposition'] for r in read_tsv(data / 's5_adjusted_text.tsv')
                     if r['table'] == 'item_template'} if (data / 's5_adjusted_text.tsv').exists() else {}
    cat_items = mcat.replaced_items(set(closure.get('item', {})) | set(it_names))

    def cat_disp(item, what):
        rows_ = cat_items.get(item) or ([mcat.LEGACY[item][0]] if item in mcat.LEGACY else None)
        if not rows_:
            return None

        def said(r_):
            t_ = re.sub(r'\*\*', '', cat_rows[r_]['status']).split(' Ours:')[0]
            return re.sub(r'^replaced( \([^)]*\))?:\s*', '', t_).split('. ')[0][:200].rstrip('. ')
        why = said(rows_[0]) if len(rows_) == 1 else '; '.join(f'{r_}: {said(r_)}' for r_ in rows_)
        legacy = f' ({mcat.LEGACY[item][1]})' if item in mcat.LEGACY else ''
        return (f'replaced: MANASTORM_REWARDS.md {", ".join(rows_)}{legacy}: {why}; {what}; its place is the catalogue\'s own '
                'reward (S8), and S5 writes no row of it (counts.tsv)')
    for r in read_tsv(data / 'custom_manastorm_reward_rule.tsv'):
        disp = cat_disp(int(r['item_entry']), f'the rule pays item {r["item_entry"]}') or 'kept: through the framework reward service'
        ids.add('reward', 'rule:' + r['reward_key'], f'item {r["item_entry"]}, base {r["base_amount"]}', 'manastorm_reward_rule', disp)
    for r in read_tsv(data / 'custom_manastorm_cache_bracket.tsv'):
        nm = f'{r["comment"]} (track {r["track"]}, {r["min_value"]}-{r["max_value"]}, item {r["cache_item_entry"]})'
        disp = ('adjusted: Ascension raid pointer; replaced by a section 7 catalogue tier for the same depth range'
                if RAID_WORDS.search(r['comment'] or '') else 'kept: cache tier, pool rebuilt from our loot (3.3.5 budgets)')
        ids.add('reward', 'cache_bracket:' + r['bracket_id'], nm, 'manastorm_cache_bracket', disp)
    for r in read_tsv(data / 'custom_manastorm_potential_reward.tsv'):
        ids.add('reward', 'potential:' + r['display_order'], f'item {r["item_entry"]}', 'manastorm_potential_reward',
                cat_disp(int(r['item_entry']), f'the queue frame shows item {r["item_entry"]}') or 'kept')
    cats = sorted({r['category'] for r in read_tsv(data / 'custom_manastorm_material_cache_pool.tsv')})
    for c in cats:
        ids.add('reward', 'material_cache:' + c, 'material cache category', 'manastorm_material_cache_pool', 'kept')
    for r in read_tsv(data / 'custom_manastorm_treasure_keeper_rule.tsv'):
        ids.add('reward', 'treasure_keeper:' + r['rule_id'], f'creature {r["creature_entry"]}, cases {r["ability_case_item"]}/{r["talent_case_item"]}',
                'manastorm_treasure_keeper_rule', 'adjusted: MANASTORM_REWARDS.md K6: the Treasure Keeper and its odds are kept; its '
                'ability/talent Cases are classless rewards, replaced by class-neutral catalogue rewards')
    for r in read_tsv(data / 'custom_manastorm_greedy_demon_rule.tsv'):
        ids.add('reward', 'greedy_demon:' + r['rule_id'], f'creature {r["creature_entry"]}', 'manastorm_greedy_demon_rule', 'kept')
    for r in read_tsv(data / 'custom_manastorm_reward_group_multiplier.tsv'):
        ids.add('reward', f'group_multiplier:{r["min_members"]}-{r["max_members"]}', r['multiplier'], 'manastorm_reward_group_multiplier', 'kept')
    for r in read_tsv(data / 'custom_manastorm_floor_experience.tsv'):
        ids.add('reward', 'floor_experience:' + r['id'], f'rdf dungeon {r["rdf_dungeon_id"]}, x{r["multiplier"]}', 'manastorm_floor_experience', 'kept')

    # creatures, gameobjects, items, teleports
    # S5.2 (main's decision): an objective entry CoA's database holds no template for is carried by no row; the segments naming
    # it are disabled in CoA, or enabled native floors that count their stock runtime objective instead
    obj_use = collections.defaultdict(collections.Counter)
    for s_ in segs:
        if s_.get('objective_creature_entry', '').isdigit():
            ro = s_.get('runtime_objective_creature_entry') or '0'
            obj_use[int(s_['objective_creature_entry'])]['enabled, counting a stock runtime objective' if s_.get('enabled') == '1'
                                                         and ro != '0' and int(ro) in stock_ct else
                                                         'disabled in CoA' if s_.get('enabled') != '1' else 'enabled'] += 1
    for e, why in closure.get('creature', {}).items():
        if e in stock_ct:
            disp = 'kept: stock 3.3.5 creature; Manastorm scaling by the framework'
        elif e not in ct_names and why.startswith('manastorm_segment.objective_creature_entry') and obj_use.get(e) \
                and not obj_use[e].get('enabled'):
            disp = ("adjusted: CoA's database holds no creature_template for this objective entry (Ascension's), so S5 writes no "
                    'row (counts.tsv); the segments naming it: ' + ', '.join(f'{n} {k}' for k, n in sorted(obj_use[e].items())))
        else:
            disp = 'kept: CoA/Ascension creature added to our creature_template (S5); model must load (S2)'
        ids.add('npc', e, ct_names.get(e, ''), why, disp)
    # closure's creature_ref (difficulty_entry_1..3, KillCredit1..2 of closure templates) is left out on purpose:
    # a Manastorm stage always runs at runtime difficulty 0 (ManastormDataStore.cpp:490: the endgame track
    # loads the base population), so difficulty variants never spawn, and private stages give no quest
    # kill credit (manastorm_playerscript OnPlayerPassedQuestKilledMonsterCredit).
    go_scripts = {}
    for d in rows_of(data, 'gameobjects.tsv', 'gameobject_template'):
        try:
            go_scripts[int(d.get('entry'))] = d.get('ScriptName') or ''
        except (TypeError, ValueError):
            pass
    for e, why in closure.get('gameobject', {}).items():
        cat_go = mcat.replaced_objects().get(e)
        if cat_go:   # an object a replaced catalogue row's item places (V1f's Mystic Altar)
            disp = (f'replaced: MANASTORM_REWARDS.md {", ".join(cat_go)}: the object its replaced item places (Mystic Enchanting, '
                    'no such system here, 1b); its place is the catalogue\'s own reward (S8), and S5 writes no row of it (counts.tsv)')
        elif e not in stock_go and go_scripts.get(e) in NOT_PORTED_MARKERS:
            disp = ("dropped: CoA's own world content (architecture 31.2): its ScriptName " + go_scripts[e] + ' is '
                    + NOT_PORTED_MARKERS[go_scripts[e]] + '; S5 writes neither the template nor its spawn (counts.tsv)')
        else:
            disp = 'kept: stock 3.3.5 gameobject' if e in stock_go else 'kept: CoA gameobject added (S5)'
        ids.add('gameobject', e, go_names.get(e, ''), why, disp)
    for e, why in closure.get('item', {}).items():
        nm = it_names.get(e, '')
        cd = cat_disp(e, 'the item')
        if cd:
            ids.add('item', e, nm, why, cd)
            continue
        if e in adjusted_text:   # main's decision: a text of ours where CoA's does not fit (data/s5_adjusted_text.tsv)
            ids.add('item', e, nm, why, adjusted_text[e])
            continue
        if RAID_WORDS.search(nm):
            disp = 'adjusted: Ascension raid-tier cache; replaced by a section 7 catalogue reward'
        elif e in stock_it:
            disp = 'kept: stock 3.3.5 item'
        else:
            disp = 'kept: Manastorm item added to our item_template (S5); gear inside 3.3.5 budgets'
        ids.add('item', e, nm, why, disp)
    for e, why in closure.get('tele', {}).items():
        nm, mp = tele.get(e, ('', 0))
        disp = ('adjusted: hub or pad placed in our world (section 1b)' if mp in (0, 1, 530, 571) and 'manastorm' in nm.lower()
                else 'kept: segment start position')
        ids.add('teleport', e, nm, why, disp)
    for d in rows_of(data, 'areatriggers_teleports.tsv', 'areatrigger_teleport'):
        ids.add('areatrigger', d.get('ID') or d.get('id'), d.get('Name') or '', 'areatrigger_teleport', 'kept: stock 3.3.5 entrance (outside the run)')

    # the gadget upgrade ranks (core table the module uses): their items and spells
    gadget_spells = {}
    for r in read_tsv(data / 'core_gadgets.tsv'):
        ids.add('item', int(r['item']), it_names.get(int(r['item']), ''), f'gadget family {r["family"]} rank {r["rank"]} (AscensionManastormGadgets.h:{r["line"]})',
                'kept: Manastorm gadget upgrade item added to our item_template (S5)')
        gadget_spells[int(r['spell'])] = f'gadget family {r["family"]} rank {r["rank"]} (AscensionManastormGadgets.h:{r["line"]})'

    # spells
    spell_set = dict(gadget_spells)
    # the spells each objective boss's own script defines (boss_mechanics.tsv: its C++ file or mod-coa-raid-difficulty)
    for r in read_tsv(data / 'boss_mechanics.tsv'):
        if r['kind'] == 'spell':
            m = re.search(r'=\s*(\d+)', r['detail'])
            if m and int(m.group(1)) > 0:
                spell_set.setdefault(int(m.group(1)), f'boss script {r["name"]} ({r["entry"]}) {r["source"]}:{r["line_or_id"]}')
    for e, why in closure.get('spell', {}).items():
        spell_set[e] = why
    # S3 review 4, findings 6 and 7: a template the port owes (spell_index_coa_rows.tsv) brings its C++ AI, and the spells
    # that AI casts. The AI's body (from its struct to the next top-level one) names constants of its file's enums.
    owed_ai = {}
    if (data / 'spell_index_coa_rows.tsv').exists():
        for r in read_tsv(data / 'spell_index_coa_rows.tsv'):
            sn = r.get('ScriptName (owed rows)') or ''
            if r['table'] != 'creature_template' or not sn:
                continue
            hit = None
            for f in sorted((ref / 'src').rglob('*.cpp')) + sorted((ref / 'modules').rglob('*.cpp')):
                t = f.read_text(encoding='utf-8', errors='replace')
                m = re.search(rf'^(?:struct|class)\s+{sn}\b', t, re.M)
                if m:
                    hit = (f, t, m)
                    break
            if not hit:
                missing_anchor.append(f'creature {r["entry"]}: the port owes its AI {sn}, and CoA\'s tree does not define it')
                continue
            f, t, m = hit
            nxt = re.search(r'^(?:struct|class|void AddSC_)\w*', t[m.end():], re.M)
            body = t[m.start(): m.end() + (nxt.start() if nxt else len(t))]
            consts = {k: int(v) for k, v in re.findall(r'\b(SPELL_\w+)\s*=\s*(\d+)', t)}
            line = t.count('\n', 0, m.start()) + 1
            rel = f.relative_to(ref).as_posix()
            ids.add('script', sn, f'creature {r["entry"]} ({r["name"]})', f'{rel}:{line}',
                    f'kept: CoA\'s own AI of a template the port owes (spell_index_coa_rows.tsv: {r["the SQL that adds it (owed rows)"]}); '
                    f'ported with it in S5')
            for k in sorted(set(re.findall(r'\b(SPELL_\w+)\b', body))):
                if k in consts and consts[k] > 0:
                    owed_ai[consts[k]] = f'C++ AI {sn} ({rel}:{line}) of the owed template {r["entry"]}: {k}'
                    spell_set.setdefault(consts[k], owed_ai[consts[k]])
    ids.owed_ai = owed_ai
    ids.hub_rows, hub_fails = hub_return(data)
    missing_anchor += hub_fails
    # S3 review 6, suggestion 10: the client half of section 7c, each row with its numbers (agent 2's ui_*.tsv)
    ui = 'kept: agent 2\'s client half of section 7c; S6.3 and S9.5 measure it'
    for r in read_tsv(data / 'ui_frames.tsv'):
        nums = ', '.join(f'{k} {r[k]}' for k in ('size', 'anchors', 'strata', 'level', 'layer', 'scale', 'alpha') if r.get(k))
        ids.add('ui_frame', f'{r["object"]} @ {r["origin"]}', f'{r["type"]}: {nums}', 'ui_frames.tsv (agent 2)', ui)
    for r in read_tsv(data / 'ui_buttons.tsv'):
        nums = ', '.join(f'{k} {r[k]}' for k in ('NormalTexture', 'HighlightTexture', 'click_sound', 'hit_rect', 'registerForClicks') if r.get(k))
        ids.add('ui_button', r['button'], nums, f'ui_buttons.tsv (agent 2): {r["origin"]}', ui)
    for k_, r in enumerate(read_tsv(data / 'ui_transitions.tsv'), 1):
        ids.add('ui_transition', f'{r["where"]} #{k_}', f'{r["what"]}({r["args"][:80]}) in {r["function"]}, duration {r.get("duration_ms") or "none"} ms',
                'ui_transitions.tsv (agent 2)', ui)
    snd = collections.OrderedDict()
    for r in read_tsv(data / 'ui_sounds.tsv'):
        snd.setdefault((r['sound'], r['trigger']), []).append(r)
    for (sk, trig), rs_ in snd.items():
        nums = '; '.join(f'entry {r["sound_entry"]} {r["name"]}: volume {r["volume"]}, distance {r["min_distance"]}-{r["distance_cutoff"]}, '
                         f'channel {r["channel"]}, loop {r["loop"]}, duration {r.get("duration_ms") or "?"} ms' for r in rs_)
        ids.add('ui_sound', f'{sk} on {trig}', nums, f'ui_sounds.tsv (agent 2): {rs_[0]["where"]}', ui)
    for r in read_tsv(data / 'ui_natives.tsv'):
        ids.add('ui_native', r['name'], f'{r["kind"]} at {r["address"]}: arguments {r["arguments"]}, returns {r["returns"]}; {r["state_read_or_sent"]}',
                'ui_natives.tsv (agent 2)', ui)
    for d in rows_of(data, 'spells.tsv', 'spell_script_names'):
        try:
            spell_set.setdefault(abs(int(d['spell_id'])), f'spell_script_names {d.get("ScriptName")}')
        except (TypeError, ValueError, KeyError):
            pass
    # A SmartAI cast is needed only if a row the port ports casts it (review 3): a row of the run store, a row of a
    # creature the port adds (an entry not in AzerothCore's 3.3.5 base dump), or a GUID row. A row of a stock creature
    # outside the store stays CoA's: our realm runs our own script for that creature.
    before_smart = set(spell_set)
    store_keys = {(r['entryorguid'], r['id']) for r in read_tsv(data / 'run_smart_scripts.tsv')}
    smart_ported = collections.defaultdict(bool)
    smart_casters = collections.defaultdict(list)
    for d in rows_of(data, 'scripted.tsv', 'smart_scripts'):
        if d.get('action_type') == '11' and d.get('action_param1') not in (None, '0'):
            sp_, e_ = int(d['action_param1']), d.get('entryorguid')
            spell_set.setdefault(sp_, f'SmartAI cast of {e_}')
            ported = int(e_) < 0 or int(e_) not in stock_ct or (e_, d.get('id')) in store_keys
            smart_ported[sp_] |= ported
            smart_casters[sp_].append(f'{e_} row {d.get("id")}')
    smart_only = {sp_ for sp_ in smart_casters if sp_ not in before_smart}
    for d in rows_of(data, 'creatures.tsv', 'creature_template_spell'):
        try:
            spell_set.setdefault(int(d['Spell']), f'creature_template_spell of {d.get("CreatureID")}')
        except (TypeError, ValueError, KeyError):
            pass
    # C++ constants are spells only by use (cpp_spell_constants.tsv, the extract's classifier): verdict
    # "Manastorm spell". Field indexes, counts, opcodes, unused constants and spells of core files that only
    # mention Manastorm are not Manastorm spell IDs.
    not_spell_consts = {}
    for r in read_tsv(data / 'cpp_spell_constants.tsv'):
        v = int(r['value'], 16) if r['value'].lower().startswith('0x') else int(r['value'])
        if r['verdict'] == 'Manastorm spell':
            spell_set.setdefault(v, f'C++ {r["file"].split("/")[-1]}:{r["line"]} {r["name"]} (use: {r["evidence"][:90]})')
        else:
            not_spell_consts.setdefault(v, []).append(f'{r["name"]} ({r["verdict"][:40]})')
    if inject_nonspell:
        bad = next(r for r in read_tsv(data / 'cpp_spell_constants.tsv') if r['verdict'].startswith('not a spell'))
        spell_set[int(bad['value'], 16) if bad['value'].lower().startswith('0x') else int(bad['value'])] = f'C++ {bad["file"]}:{bad["line"]} {bad["name"]} (INJECTED)'
        print(f'mutation: injected the non-spell constant {bad["name"]} = {bad["value"]} as a spell')
    # The run-only SmartAI store (manastorm_overlay.py, review 2 finding 4): every spell a kept boss kit's row casts or
    # applies in a run. Each names its kit, its boss and the commit that made the kit; a store spell in neither Spell.dbc
    # fails the walk.
    store_spells = {}
    sp = data / 'run_smart_scripts.tsv'
    if sp.exists():
        names = {}
        for r in read_tsv(data / 'overlay_coa_rows.tsv'):
            if r['table'] == 'creature_template':
                d = json.loads(r['data'] if 'data' in r else r['row'])
                names[int(d['entry'])] = d.get('name') or ''
        kit_commits = collections.defaultdict(set)
        for r in read_tsv(data / 'overlay_diffs.tsv'):
            if r['table'] == 'smart_scripts' and r['class'] in ('kept', 'adjusted'):
                m = re.search(r'\(#(\d+)\)\s*$', r['commit (git blame of that line)'] or '')
                kit_commits[int(r['key'].split('|')[0])].add(f'#{m.group(1)}' if m else (r['commit (git blame of that line)'] or '')[:9])
        acts = {'11': 'cast', '85': 'self cast', '86': 'cross cast', '134': 'invoker cast', '75': 'add aura', '28': 'remove aura'}
        rows = read_tsv(sp)
        if inject_missing_store_spell:
            rows = rows + [dict(rows[0], action_type='11', action_param1='99999990', id='9999')]
            print(f'mutation: a store row of {rows[0]["entryorguid"]} casts spell 99999990, which no Spell.dbc holds')
        for r in rows:
            if r['action_type'] in acts and r['action_param1'] not in (None, '', '0'):
                s, e = int(r['action_param1']), int(r['entryorguid'])
                store_spells.setdefault(s, []).append(
                    f'run store: kit of {names.get(e, "?")} ({e}), row {r["id"]} ({acts[r["action_type"]]}); kit commit '
                    f'{",".join(sorted(kit_commits.get(e, []))) or "?"}')
        for s, uses in store_spells.items():
            spell_set[s] = '; '.join(uses[:2]) + (f'; and {len(uses) - 2} more rows' if len(uses) > 2 else '')
    # Mobility (design section 9: appended statically). CoA keeps seven mixture ranks in its Spell.dbc
    # (FIRST_MOBILITY_SPELL, MOBILITY_SPELL_COUNT: ManastormMobilityClient.cpp:29-30) and builds one support row per
    # class family at run time (FIRST_SUPPORT_SPELL, FAMILIES: :32-37; Load :120-190): a copy of the first rank with
    # its id, its family (field 208), DO_NOT_DISPLAY | NO_AURA_CANCEL on its attributes (field 4), no aura interrupt,
    # proc flags or proc charges (fields 32, 34, 36), no rank text; the realm's copy turns aura 313 into
    # SPELL_AURA_DUMMY (:166-167), the client's keeps 313 (:177-187). Ours appends both, built the same way.
    mob = src_text.get('ManastormMobilityClient.cpp', '')
    m = re.search(r'FIRST_SUPPORT_SPELL\s*=\s*(\d+)', mob)
    m1 = re.search(r'FIRST_MOBILITY_SPELL\s*=\s*(\d+)', mob)
    mc_ = re.search(r'MOBILITY_SPELL_COUNT\s*=\s*(\d+)', mob)
    fam = re.search(r'std::array<uint32,\s*\d+>\s*FAMILIES\s*=\s*\{(.*?)\};', mob, re.S)
    families = [int(x) for x in re.findall(r'\d+', fam.group(1))] if fam else []
    runtime_spells = {}
    mobility_rows.clear()
    first_rank = int(m1.group(1)) if m1 else 0
    for k in range(int(mc_.group(1)) if mc_ else 0):
        spell_set[first_rank + k] = f'ManastormMobilityClient.cpp:29-30 Mobility Mixture rank {k + 1} (CoA Spell.dbc row, aura 313)'
        row = coa_rows.get(first_rank + k)
        if row:
            mobility_rows[(first_rank + k, 'client and realm')] = row
    proto = coa_rows.get(first_rank)
    if m and proto:
        for i, family in enumerate(families):
            sid = int(m.group(1)) + i
            runtime_spells[sid] = family
            spell_set[sid] = f'ManastormMobilityClient.cpp:150-188 support row {i} (family {family}), a copy of {first_rank}'
            client = list(proto)
            client[0], client[208] = sid, family
            client[4] = proto[4] | 0x80 | 0x80000000          # SPELL_ATTR0_DO_NOT_DISPLAY | SPELL_ATTR0_NO_AURA_CANCEL
            client[32] = client[34] = client[36] = 0          # AuraInterruptFlags, procFlags, procCharges
            client[153:170] = [''] * 17                       # the rank text (Strings[2], field 153)
            realm = list(client)
            realm[95] = 4                                     # EffectApplyAuraName[0]: SPELL_AURA_DUMMY on the realm
            mobility_rows[(sid, 'client')] = client
            mobility_rows[(sid, 'realm')] = realm
    # spells a Manastorm spell triggers (CoA Spell.dbc EffectTriggerSpell, fields 116-118), followed through
    # every spell that is not 3.3.5's own; a 3.3.5 spell's chain stays 3.3.5's
    triggers = spell_triggers(coa_dbc / 'Spell.dbc')
    # the SmartAI-only spells no ported row casts, unless another source names them (a later source re-set them)
    later = set(store_spells) | set(runtime_spells) | {s_ for s_ in spell_set if not spell_set[s_].startswith('SmartAI cast of')}
    for d in rows_of(data, 'creatures.tsv', 'creature_template_spell'):   # the sources that add with setdefault after the casts
        if str(d.get('Spell', '')).isdigit():
            later.add(int(d['Spell']))
    for r in read_tsv(data / 'cpp_spell_constants.tsv'):
        if r['verdict'] == 'Manastorm spell':
            later.add(int(r['value'], 16) if r['value'].lower().startswith('0x') else int(r['value']))
    unneeded = {sp_ for sp_ in smart_only if not smart_ported[sp_] and sp_ not in later}
    todo = [s for s in spell_set if s not in our_spells and s not in unneeded]
    while todo:
        sid = todo.pop()
        for k, tr in enumerate(triggers.get(sid, ())):
            if tr and tr in unneeded:
                unneeded.discard(tr)   # a needed spell triggers it
                todo.append(tr)
            elif tr and tr not in spell_set:
                spell_set[tr] = f'triggered by {sid} effect {k} (CoA Spell.dbc EffectTriggerSpell)'
                if tr not in our_spells:
                    todo.append(tr)
    ids.unneeded = unneeded
    for sid, why in spell_set.items():
        if sid in unneeded and sid not in our_spells:
            ids.add('spell', sid, coa_spells.get(sid, ''), why,
                    'not appended: no row the port ports casts it; its casters (' + ', '.join(smart_casters[sid][:3]) +
                    ') are CoA\'s rows of stock creatures outside the run store, and our realm runs our own scripts there')
            continue
        if sid in renumber:
            ids.add('spell', sid, coa_spells.get(sid, ''), why,
                    f'adjusted: renumbered to {renumber[sid]} (spell_renumber.tsv), every reference rewritten (spell_renumber_refs.tsv)')
            appended[renumber[sid]] = (coa_spells.get(sid, ''), why, 'yes' if sid in client_list else 'no: main adds it', sid,
                                       f"CoA's Spell.dbc row {sid} with its id {renumber[sid]}", f"CoA's Spell.dbc row {sid} with its id {renumber[sid]}")
            continue
        if sid in runtime_spells:
            ids.add('spell', sid, 'Mobility support aura', why,
                    f'kept: appended statically (design section 9), built as CoA builds it: the client row keeps aura 313, the realm row '
                    f'has SPELL_AURA_DUMMY, family {runtime_spells[sid]} (mobility_rows.tsv); CoA builds it at run time (RegisterRuntimeSpell + '
                    f'0x092A), ours does not')
            appended[sid] = ('Millhouse Mobility Mixture (support)', why, 'yes' if sid in client_list else 'no: main adds it', '',
                             'mobility_rows.tsv: client (aura 313)', 'mobility_rows.tsv: realm (SPELL_AURA_DUMMY)')
            continue
        if sid in our_spells:
            disp = 'kept: existing 3.3.5 spell, unchanged (section 1b, rule 1)'
        elif sid in coa_spells and sid in store_spells:
            disp = ('kept: an Ascension kit spell a kept boss kit casts in a run; its row is appended to our Spell.dbc and spell_dbc as '
                    'authored (spell_append.tsv)' + ('' if sid in client_list else '; not on agent 2\'s client list yet, so main adds it there'))
        elif sid in coa_spells:
            disp = 'kept: Manastorm/Ascension spell row added to our Spell.dbc as authored (main merges)'
        else:
            disp = 'UNVERIFIED: in neither our nor CoA\'s Spell.dbc; settle against the Ascension DBCs (S2)'
            st_ = stock_script_constant(our_core, spell_set[sid], sid)
            if st_:
                disp = (f'not appended: AzerothCore\'s own constant ({st_}, the same in our core); neither Spell.dbc holds the spell, so '
                        'the stock script\'s cast fails there as it does today: nothing to append')
            if sid in store_spells:
                missing_anchor.append(f'store spell {sid}: a kept kit row casts it ({spell_set[sid][:90]}), and neither Spell.dbc holds it')
        ids.add('spell', sid, coa_spells.get(sid, ''), why, disp)
        if disp.startswith('kept: ') and sid not in our_spells:
            appended[sid] = (coa_spells.get(sid, ''), why, 'yes' if sid in client_list else 'no: main adds it', '',
                             "CoA's Spell.dbc row as authored", "CoA's Spell.dbc row as authored")
            # an appended spell our tables already use for another spell keeps no id of its own: it must be renumbered
            if collision.get(sid, (None,))[0] == 'collision':
                missing_anchor.append(f'spell {sid} collides with ours ({collision[sid][1][:60]}) and is appended under its own id: '
                                      f'renumber it to {collision[sid][2]} (spell_renumber.tsv)')
    # The index rows that move (main's decision, MANASTORM_DATABASE_MIGRATIONS.md "Spell index rows"): agent 2's collision
    # plan moves an index row whose id ours uses for another row (SpellDuration 10 -> 2000), and the realm moves it the same
    # way, so the client and the realm name one id. Every appended spell naming a moved row names its new id, in both its
    # client and its realm row (and in mobility_rows.tsv).
    plan, plan_ranges = plan_moves(data)
    moves = {k: v for k, v in plan.items() if k[0] in set(INDEX_FIELDS.values())}
    srcs = {}
    for sid, t in appended.items():
        srcs[sid] = 1300179 if 1300400 <= sid <= 1300435 else (t[3] or sid)
    allrows = spell_rows(coa_dbc / 'Spell.dbc', set(srcs.values()))
    ids.index_moves = {}
    for sid, t in list(appended.items()):
        v = allrows.get(srcs[sid])
        if not v:
            continue
        rew = [(f, INDEX_FIELDS[f], v[f], moves[(INDEX_FIELDS[f], v[f])]) for f in sorted(INDEX_FIELDS) if (INDEX_FIELDS[f], v[f]) in moves]
        if not rew:
            continue
        ids.index_moves[sid] = rew
        txt = '; '.join(f'field {f} ({INDEX_FIELD_NAMES[f]}) {o} -> {n} ({tb} moved on client and realm)' for f, tb, o, n in rew)
        appended[sid] = tuple(t[:4]) + (t[4] + '; ' + txt, t[5] + '; ' + txt)
        for side in ('client', 'realm', 'client and realm'):
            row = mobility_rows.get((sid, side))
            if row:
                for f, tb, o, n in rew:
                    row[f] = n
    # Every appended row that differs from CoA's Spell.dbc row says what changes (S3 review 4, finding 4): the index rows it
    # names that move, the renumbered spells it names (93360's trigger 9336100 -> 2000073), the mobility support rows CoA builds
    # at run time. Its checklist row is "adjusted: <what changes>", and its client and realm rows name each change. An appended
    # spell whose row differs and whose checklist row is not "adjusted" fails (--mutate-adjusted).
    str_fields = set(range(136, 204))
    ids.adjusted = {}
    for sid, t in list(appended.items()):
        old = t[3] if isinstance(t[3], int) else None
        v = allrows.get(srcs[sid])
        changes = []
        if v:
            for f in range(len(v)):
                if f not in str_fields and f != 0 and isinstance(v[f], int) and v[f] in renumber:
                    changes.append(f'field {f} {v[f]} -> {renumber[v[f]]} (spell {v[f]} renumbered, spell_renumber.tsv)')
        rw_text = [f'field {f} ({INDEX_FIELD_NAMES[f]}) {o} -> {n} ({tb} moved on client and realm)' for f, tb, o, n in ids.index_moves.get(sid, ())]
        if changes:
            appended[sid] = tuple(appended[sid][:4]) + (appended[sid][4] + '; ' + '; '.join(changes), appended[sid][5] + '; ' + '; '.join(changes))
            for side in ('client', 'realm', 'client and realm'):
                row = mobility_rows.get((sid, side))
                if row:
                    for f in range(len(row)):
                        if f not in str_fields and f != 0 and isinstance(row[f], int) and row[f] in renumber:
                            row[f] = renumber[row[f]]
        what = rw_text + changes
        if sid in runtime_spells:
            what = ['appended statically where CoA builds it at run time (RegisterRuntimeSpell + 0x092A), a copy of 1300179 '
                    f'with family {runtime_spells[sid]}; the realm row has SPELL_AURA_DUMMY'] + what
        if old is not None:
            what = [f'renumbered from {old} (spell_renumber.tsv)'] + what
        if what:
            ids.adjusted[sid] = what
    for sid, what in ids.adjusted.items():
        key = ('spell', str(appended[sid][3] if isinstance(appended[sid][3], int) else sid))
        r = ids.rows.get(key)
        if r is None:
            continue
        d = r['disposition']
        if d.startswith('kept: ') and int(key[1]) in runtime_spells:
            r['disposition'] = 'adjusted: ' + d[len('kept: '):] + ''.join('; ' + w for w in what[1:])
        elif d.startswith('kept: '):
            r['disposition'] = 'adjusted: ' + '; '.join(what) + '; otherwise ' + d[len('kept: '):]
        elif not d.startswith('adjusted: '):
            missing_anchor.append(f'spell {key[1]}: its row changes ({what[0][:80]}) and its disposition is "{d[:60]}"')
    # every moved id the rows name is the plan's (read from agent 2's tables at this run), in the plan's block
    if mutate_index_ref:
        for sid in sorted(appended):
            t = appended[sid]
            m = re.search(r'field 13[34] \(\w+\) (\d+) -> (\d+) \(SpellIcon', t[4])
            if m:
                bad = int(m.group(2)) - 2000
                appended[sid] = tuple(t[:4]) + (t[4].replace(f'-> {m.group(2)} (SpellIcon', f'-> {bad} (SpellIcon', 1), t[5])
                print(f'mutation: spell {sid}\'s client row names SpellIcon {m.group(1)} -> {bad}; the plan gives {m.group(2)}')
                break
    rows_ = [(sid, side, appended[sid][4 + k]) for sid in appended for k, side in enumerate(('client row', 'realm row'))]
    missing_anchor += plan_ref_fails(rows_, moves, plan_ranges, {sid: allrows.get(srcs[sid]) for sid in appended})
    ids.plan = (moves, plan_ranges)
    if mutate_adjusted:
        r = ids.rows[('spell', '2090153')]
        r['disposition'] = 'kept: Manastorm/Ascension spell row added to our Spell.dbc as authored (main merges)'
        print('mutation: spell 2090153\'s checklist row says "kept as authored" though its DurationIndex moves')
    for sid, what in ids.adjusted.items():
        key = ('spell', str(appended[sid][3] if isinstance(appended[sid][3], int) else sid))
        d = ids.rows.get(key, {}).get('disposition', '')
        if not d.startswith('adjusted: '):
            missing_anchor.append(f'spell {key[1]}: appended with a row that differs from CoA\'s ({"; ".join(what)[:100]}), '
                                  f'and its checklist row is not "adjusted"')

    # every renumbered spell: its new id is agent 2's plan where the spell collides, its references are listed, and no
    # appended row names its old id
    refs = {int(r['spell']) for r in read_tsv(data / 'spell_renumber_refs.tsv') if r['spell'].isdigit()}
    for old, new in renumber.items():
        if new in our_spells or (new in spell_set and new != old):   # a spell of ours, or another Manastorm spell's own id
            missing_anchor.append(f'spell {old}: its new id {new} is ' + ('a spell of ours' if new in our_spells else "another Manastorm spell's own id"))
        if old not in refs:
            missing_anchor.append(f'spell {old}: renumbered to {new} but spell_renumber_refs.tsv lists no reference')
        st, _, prop = collision.get(old, (None, None, None))
        if st == 'collision' and prop and int(prop) != new:
            missing_anchor.append(f'spell {old}: renumbered to {new}, but agent 2\'s collision plan gives it {prop}')
        if old in appended:
            missing_anchor.append(f'spell {old}: spell_append.tsv still names the old id as Manastorm\'s')

    # The spells the design or the architecture names as appended (spell_required.tsv): each must be in the append set,
    # under its new id where it is renumbered, unless it is a stock spell of ours
    required = ids.required = {}
    for sid, src in ((254440, 'MANASTORM_SERVER_PORT.md section 9: the potion, 3 charges'),
                     (254462, 'MANASTORM_REFERENCE_ARCHITECTURE.md 7.2: the potion\'s resource regen'),
                     (93305, 'MANASTORM_REFERENCE_ARCHITECTURE.md 3.6: the stage portal'),
                     (93459, 'MANASTORM_SERVER_PORT.md section 5: Chaotic Link'),
                     (9336100, 'MANASTORM_SERVER_PORT.md section 6 and MANASTORM_DATABASE_MIGRATIONS.md: renumbered'),
                     (2100261, 'MANASTORM_DATABASE_MIGRATIONS.md: kept under its own id'),
                     ):
        required[sid] = src
    for k in range(7):
        required[1300179 + k] = 'MANASTORM_SERVER_PORT.md section 9: the seven mobility ranks, appended statically'
    for k in range(36):
        required[1300400 + k] = 'MANASTORM_SERVER_PORT.md section 9: the 36 support rows (1300400 on), appended statically'
    for r in read_tsv(data / 'custom_manastorm_affix_rank_spell.tsv'):
        if r.get('spell_id') not in (None, '', '0'):
            required.setdefault(int(r['spell_id']), 'MANASTORM_SERVER_PORT.md section 6: an affix rank spell (atherion_run_modifier_rank)')
    for r in read_tsv(data / 'custom_manastorm_affix_catalog.tsv'):
        for c in ('root_spell_id', 'death_trigger_spell_id', 'secondary_death_trigger_spell_id'):
            if r.get(c) not in (None, '', '0'):
                required.setdefault(int(r[c]), f'MANASTORM_SERVER_PORT.md section 6: an affix\'s {c} (atherion_run_modifier)')
    for sid in gadget_spells:
        required.setdefault(sid, 'MANASTORM_SERVER_PORT.md section 5: a gadget rank (manastorm_gadget, 149 ranks)')
    for sid in store_spells:
        required.setdefault(sid, 'MANASTORM_REFERENCE_ARCHITECTURE.md 25.3: cast by a kept boss kit in the run store')
    # S3 review 4, finding 6: the baseline items' spells, Cogsley, every spell a kept mechanic's C++ names, the raid AI's
    # schedule and the objective bosses' scripts
    for r in read_tsv(data / 'baseline_items.tsv'):
        if r.get('spellid_1', '').isdigit() and int(r['spellid_1']) > 0:
            required.setdefault(int(r['spellid_1']), f'baseline_items.tsv: the spell of item {r["item"]} ({r["name"]}), granted in a run')
    required.setdefault(93418, 'Manastorm.cpp:113: Cogsley, the companion the baseline tool script allows in a run')
    replaced_files = {m[3] for m in MANASTORM_MECHANICS if m[4].startswith('replaced')} - \
        {m[3] for m in MANASTORM_MECHANICS if not m[4].startswith('replaced')}
    for r in read_tsv(data / 'cpp_spell_constants.tsv'):
        if r['verdict'] == 'Manastorm spell' and r['file'].split('/')[-1] not in replaced_files:
            v = int(r['value'], 16) if r['value'].lower().startswith('0x') else int(r['value'])
            required.setdefault(v, f'{r["file"].split("/")[-1]}:{r["line"]} {r["name"]}: a kept mechanic\'s C++ names it')
    for sid, why in ids.owed_ai.items():
        required.setdefault(sid, why)
    for sid, why in spell_set.items():
        if why.startswith('coa_boss_schedule.'):
            required.setdefault(sid, f'the raid AI\'s schedule ({why[:70]})')
        elif why.startswith('boss script ') and not stock_script_constant(our_core, why, sid):
            required.setdefault(sid, f'an objective boss\'s script casts it ({why[:90]})')
    if mutate_required:
        for sid_ in (1300182, 93311, 760302, 2102564):
            appended.pop(sid_, None)
        print('mutation: mobility rank 1300182, Magical Escape 93311, Greedy Demon spell 760302 and saw blade spell 2102564 '
              'dropped from the append set')
    for sid, src in sorted(required.items()):
        target = renumber.get(sid, sid)
        if sid in our_spells and sid not in renumber:
            st = 'ours (a stock spell): not appended'
        elif target in appended:
            st = 'appended' + (f' as {target}' if target != sid else '')
        elif sid in renumber or sid in appended:
            st = 'appended'
        else:
            st = 'MISSING from the append set'
            missing_anchor.append(f'spell {sid}: the design names it ({src[:70]}), and spell_append.tsv lacks it')
        required[sid] = (src, st)

    # the objective bosses' script files that differ from our core, hunk by hunk (boss_script_hunks.tsv)
    for r in read_tsv(data / 'boss_script_hunks.tsv'):
        ids.add('boss_hunk', f'{r["file"].split("/")[-1]}:{r["coa_lines"]}', f'{r["boss"]}: {r["class"][:80]}',
                f'{r["file"]} ours {r["our_lines"]}; {r["blamed CoA commits"][:80]}', r['disposition (section 1b)'])

    # config, opcodes, scripts, commands, states, tables, sources
    for r in read_tsv(data / 'config.tsv'):
        k = r['key']
        disp = {'Manastorm.ClientMode': 'adjusted: our client speaks the native protocol; the framework protocol (section 6) carries it',
                'Manastorm.ClientUIFixes': 'replaced: our client ships the corrected UI natively',
                'Manastorm.FollowReleaseStage': 'adjusted: no Ascension raid release stages; reward catalogue tiers instead',
                'Ascension.Manastorm.Enable': 'replaced: the zip-era core-built Manastorm; superseded by the module',
                'DataDir': 'kept: core key read for the DBC path'}.get(k, 'kept')
        ids.add('config', k, f'default {r["default"]}', f'{r["source"].split("/")[-1]}:{r["line"]}', disp)
    for fname, rx in (('ManastormMobilityClient.cpp', r'(PATCH_SPELL_OPCODE)\s*=\s*(0x[0-9A-Fa-f]+)'),
                      ('ManastormPotionClient.cpp', r'(PATCH_CHARGE_\w+|SET_SPELL_CHARGES)\s*=\s*(0x[0-9A-Fa-f]+)')):
        for m in re.finditer(rx, src_text.get(fname, '')):
            ids.add('opcode', m.group(2).lower(), m.group(1), fname,
                    'kept: Ascension extension opcode our client implements natively (main, client); no collision with our 0x0700-0x0736')
    # Voice of Millhouse: the sound kits the server plays, by event and by dungeon
    vom = src_text.get('ManastormVoiceOfMillhouse.cpp', '')
    for m in re.finditer(r'std::array<uint32,\s*\d+>\s+(\w+)\s*=\s*\{\{(.*?)\}\};', vom, re.S):
        ln = vom[:m.start()].count('\n') + 1
        for sm in re.finditer(r'(\d{5,})\s*,?\s*(?://\s*(\S+))?', m.group(2)):
            ids.add('sound', sm.group(1), f'{m.group(1)} {sm.group(2) or ""}'.strip(), f'ManastormVoiceOfMillhouse.cpp:{ln}',
                    'kept: SoundKit played as CoA plays it (agent 2 brings the sound files)')
    for m in re.finditer(r'constexpr uint32 (INTRO_FIRST_TIME|EmitterCreatureEntry)\s*=\s*(\d+)', vom + src_text.get('ManastormVoiceOfMillhouse.h', '')):
        if m.group(1) == 'INTRO_FIRST_TIME':
            ids.add('sound', m.group(2), 'INTRO_FIRST_TIME', 'ManastormVoiceOfMillhouse.cpp', 'kept: SoundKit (agent 2 brings the file)')
        else:
            ids.add('npc', m.group(2), 'Voice of Millhouse emitter', 'ManastormVoiceOfMillhouse.h', 'kept: invisible emitter creature (S5)')
    for fname in ('ManastormNativeProtocol.h', 'AscensionManastormProtocol.h'):
        t = src_text.get(fname, '')
        for m in re.finditer(r'(\w+)\s*=\s*(0x[0-9A-Fa-f]+)', t):
            ids.add('opcode', m.group(2).lower(), m.group(1), fname,
                    'kept: implemented natively in our client; no collision with our 0x0700-0x0736')
    for fname, t in sorted(src_text.items()):
        if not fname.startswith(('Manastorm', 'mod_manastorm')) and 'Manastorm' not in fname:
            continue
        for m in re.finditer(r'\bnew (\w+)\(\)', t):
            ids.add('script', m.group(1), 'registered script', fname, 'kept: ported into mod-atherion-runs content')
        for m in re.finditer(r'Register(?:SpellScript|SpellAndAuraScriptPair|CreatureAI)\(\s*(\w+)', t):
            ids.add('script', m.group(1), 'registered script', fname, 'kept: ported into mod-atherion-runs content')
    ssn = rows_of(data, 'spells.tsv', 'spell_script_names')
    in_db = {d['ScriptName'] for d in ssn if 'db' in (d.get('_sources') or '').split(';')}
    for d in ssn:
        if 'manastorm' in (d.get('ScriptName') or '').lower():
            disp = 'kept'
            if d['ScriptName'] not in in_db:
                bound = sorted({x['ScriptName'] for x in ssn if x.get('spell_id') == d.get('spell_id') and x['ScriptName'] in in_db})
                disp = (f"dropped: CoA's database no longer binds it (only module SQL {d.get('_sources')} wrote it); CoA's database "
                        f"binds spell {d.get('spell_id')} to {', '.join(bound) or 'no script'}, so S5 writes no row (counts.tsv)")
            ids.add('script', d['ScriptName'], f'spell {d.get("spell_id")}', 'spell_script_names', disp)
    for d in rows_of(data, 'creatures.tsv', 'creature_template'):
        sn = d.get('ScriptName') or ''
        if 'manastorm' in sn.lower():
            ids.add('script', sn, f'creature {d.get("entry")}', 'creature_template.ScriptName', 'kept')
    # S3 review 8, S5.6: every ScriptName a port row names that our core does not register is a script the port writes, so
    # it is a checklist script row, defined in CoA's tree (a name CoA does not define either fails here)
    for nm, (users, where) in port_script_names(data, ref, our_core).items():
        if nm in NOT_PORTED_MARKERS:
            continue
        if where is None:
            missing_anchor.append(f'script {nm} ({users[0]}): a port row names it, and neither our core nor CoA\'s tree defines it')
            continue
        if where.startswith('ours:'):
            continue
        ids.add('script', nm, f'named by {users[0]}' + (f' and {len(users) - 1} more' if len(users) > 1 else ''), where,
                "kept: CoA's own script a port row names; ported with that row (S4 / S6)")
    t = src_text.get('ManastormCommands.cpp', '')
    for m in re.finditer(r'\{\s*"([\w ]+)"\s*,\s*(\w+)', t):
        ids.add('command', m.group(1), m.group(2), 'ManastormCommands.cpp',
                'adjusted: framework GM commands (section 6) keep these names under .manastorm')
    t = src_text.get('ManastormDefines.h', '')
    blk = t[t.find('enum class ManastormRunState'):]
    blk = blk[:blk.find('};')]
    for m in re.finditer(r'(\w+)\s*=\s*(\d+)', blk):
        ids.add('state', m.group(1), f'value {m.group(2)}', 'ManastormDefines.h', 'kept: framework run state')
    # ours, no CoA value (review 8 suggestion 9): the run waits here from a completion's enqueue until its callback
    ids.add('state', 'Committing', 'ours (CoA has no such state)', 'MANASTORM_SERVER_PORT.md section 3',
            'adjusted: our framework\'s state between Active and StageComplete while the completion commits; a transition '
            'asked meanwhile is held and applied after the callback, in arrival order (design section 3)')
    for r in read_tsv(data / 'table_columns.tsv'):
        tl = r['table']
        low = tl.lower()
        if low.startswith('tmp_ms_') or low in ('manastorm_tele_owner', 'manastorm_tele_guard', 'manastorm_tele_conflict'):
            disp = 'replaced: temporary table of CoA\'s build SQL; its result rows are what is ported'
        elif low.startswith('ascension_manastorm_'):
            disp = 'replaced: the zip-era core-built version\'s character tables; superseded by character_manastorm_*'
        elif low.startswith('character_manastorm_') or low == 'manastorm_weekly_cache_lockout':
            disp = 'adjusted: saved in the framework\'s character tables (section 6: score, progression, rewards)'
        elif 'manastorm' in low:
            disp = 'adjusted: carried into mod-atherion-runs as framework data tables, content kept row for row'
        else:
            disp = 'kept: core table; Manastorm rows added by migration (S5), ID ranges checked'
        ids.add('table', tl, r['kind'], 'table_columns.tsv', disp)
    if (data / 'floor_coa_related.tsv').exists() and any(r['table'] == 'custom_emote_marks' for r in read_tsv(data / 'floor_coa_related.tsv')):
        ids.add('table', 'custom_emote_marks', 'floors', 'floor_coa_related.tsv; rev_20260930_99_ASC_northshire_revamp.sql:2353',
                "adjusted: custom_emote_marks -> creature_addon (main's S5 decision). No code of CoA's reads the table: it is the "
                'audit record of an import (northshire_full_apply_fixed_animations.sql) whose emote and stand state the same SQL '
                "writes into creature_addon (emote, bytes1). Each copied spawn it lists carries them in its own copied creature_addon "
                'row; manastorm_s5_migrate.py checks every one (counts.tsv) and writes no row of the table')
    for p in sorted((ref / MODULE / 'src').glob('*')):
        ids.add('source', f'{MODULE}/src/{p.name}', '', 'module source', 'kept: read and ported (role in the architecture)')
    for n in git(ref, 'grep', '-il', 'manastorm', 'HEAD', '--', 'src', 'apps', 'modules/mod-coa-challenges',
                 'modules/mod-coa-prestige', 'modules/mod-path-to-ascension', 'modules/mod-coa-mythic-plus').split('\n'):
        n = n.strip().split(':', 1)[-1]
        if n:
            ids.add('source', n, '', 'names Manastorm', 'kept: read; its Manastorm part is listed in the architecture')
    for p in sorted((ref / MODULE / 'client').rglob('*')):
        if p.is_file():
            ids.add('source', p.relative_to(ref).as_posix(), '', 'module client overlay', 'adjusted: agent 2 (UI on our retail interface)')
    # Ascension's own Manastorm DBCs against CoA's (dbc_ascension_vs_coa.tsv): where CoA differs, Ascension wins
    # (section 1b); what only Ascension has gets a row of its own
    for r in read_tsv(data / 'dbc_ascension_vs_coa.tsv'):
        kind = {'Manastorm': 'stage', 'ManastormMessages': 'message'}.get(r['dbc'])
        if not kind or not r['id']:
            continue
        key = (kind, r['id'])
        if r['status'] == 'only in Ascension':
            ids.add(kind, r['id'], f'only in Ascension\'s {r["dbc"]}.dbc', 'Ascension DBC (Bronzebeard)',
                    'UNVERIFIED: Ascension has it, CoA does not (no spawns, teleport or text on CoA\'s side); S3 decides '
                    'with agent 2 whether its content can be recovered')
        elif r['status'].startswith('differs') and key in ids.rows:
            ids.rows[key]['disposition'] = (f'adjusted: Ascension\'s values win (section 1b): {r["words (CoA -> Ascension)"][:160]}')

    # round 12 (main's bc0b791a): a ManastormMessages row with word 3 set is never shown, and 0x9BD is not ported
    w3 = {r['id']: r['f3'] for r in read_tsv(data / 'dbc_ManastormMessages.tsv') if r['f3'] not in ('', '0')}
    for mid, ev in w3.items():
        r_ = ids.rows[('message', mid)]
        note = f'word 3 set (game event {ev}): never shown (design section 9, decided 2026-11-08)'
        r_['disposition'] = ('adjusted: ' + note if r_['disposition'] == 'kept' else r_['disposition'] + '; ' + note)
    if mutate_word3:
        ids.rows[('message', next(iter(w3)))]['disposition'] = 'kept'
        print(f'mutation: Messages row {next(iter(w3))}, word 3 set, is marked kept')
    for (kind, mid), r_ in ids.rows.items():
        if kind != 'message':
            continue
        if (mid in w3) != ('never shown' in r_['disposition']):
            missing_anchor.append(f'message {mid}: word 3 is {w3.get(mid, "0")}, and its row says '
                                  f'"{r_["disposition"][:60]}" (a row with word 3 set is never shown, no other is)')
    for (kind, mid), r_ in ids.rows.items():
        if re.search(r"migrates the events' rows|shown only while its event runs|recorded unread", r_['disposition']):
            missing_anchor.append(f'{kind} {mid} still claims the word 3 / 0x9BD reading main replaced on 2026-11-08')

    missing_anchor += check_mechanic_facts(src_text, data, coa_dbc, mutate_mechanic)

    # every objective boss's ScriptName must resolve to a script file somewhere in the tree
    for r in read_tsv(data / 'boss_scripts.tsv'):
        if (r.get('script file (against our core)') or '').startswith('MISSING'):
            missing_anchor.append(f'objective boss {r["entry"]} {r["name"]}: {r["script file (against our core)"]}')
    if inject_missing_script:
        missing_anchor.append('objective boss 0 (INJECTED): MISSING: no script file registers ScriptName injected_test_script anywhere in the tree')
        print('mutation: injected an objective boss whose ScriptName has no script file')

    # a field, count, opcode or unused constant must never come back as a spell
    for (kind, ident), r in ids.rows.items():
        if kind != 'spell' or not ident.isdigit() or int(ident) not in not_spell_consts:
            continue
        srcs = [x.strip() for x in r['source'].split(';')]
        if srcs and all(x.startswith('C++') for x in srcs) and not any('(use:' in x for x in srcs):
            missing_anchor.append(f'spell {ident} comes only from non-spell constants: {", ".join(not_spell_consts[int(ident)])}')
    # S3 review 6, finding 6: design section 19's rows fill the Better column; a row naming no checklist row fails
    rows19 = section19(data.parent / 'MANASTORM_SERVER_PORT.md')
    if not rows19:
        missing_anchor.append('MANASTORM_SERVER_PORT.md has no section 19 table')
    bmap = {k: v for k, v in BETTER_MAP.items() if not (mutate_better and k == 'flex_health')}
    if mutate_better:
        print('mutation: section 19\'s flex_health row has no checklist row')
    better = collections.defaultdict(list)
    seen = set()
    for row in rows19:
        if len(row) != 4:
            missing_anchor.append(f'section 19 row "{row[0][:60]}" has no key column (Key | Better | Where | Measured by)')
            continue
        key, b_, where, meas = row
        seen.add(key)
        if key not in bmap:
            missing_anchor.append(f'section 19 row {key} ("{b_[:60]}") names no checklist row')
            continue
        for kind, ident in bmap[key]:
            keys = ([k for k in ids.rows if k[0] == kind] if ident == '*' else
                    [k for k, r_ in ids.rows.items() if k[0] == kind and r_['disposition'].startswith(ident[1:])] if ident.startswith('~')
                    else [(kind, ident)])
            if not keys or any(k not in ids.rows for k in keys):
                missing_anchor.append(f'section 19 row {key}: checklist row {kind} {ident} does not exist')
            for k in keys:
                better[k].append(f'{b_} ({where}; measured by {meas})')
                # round 12: a row measured by "none (recorded)" / "none (not ported)" is accepted only over checklist
                # rows that port nothing; a ported row behind it would have no test
                if k in ids.rows and re.match(r'none \((recorded|not ported)\)$', meas.strip()):
                    if mutate_none_test and k == ('mechanic', 'dual_realm'):
                        ids.rows[k]['disposition'] = 'kept'
                        print('mutation: dual_realm is marked kept behind a "none (recorded)" test')
                    if not ids.rows[k]['disposition'].startswith('not ported'):
                        missing_anchor.append(f'section 19 row {key} is measured by "{meas.strip()}", and checklist row '
                                              f'{k[0]} {k[1]} ports it ({ids.rows[k]["disposition"][:40]})')
    for key in sorted(set(BETTER_MAP) - seen):
        missing_anchor.append(f'the walk maps section 19 row {key}, which the table no longer has')
    for key, rx_ in WITHDRAWN.items():
        if mutate_withdrawn:
            ids.rows[('mechanic', 'floor_experience')]['disposition'] += '; at the level cap the XP is paid as its quest\'s max-level money'
            print('mutation: floor_experience claims money at the level cap again')
        for k, r in ids.rows.items():
            if rx_.search(r.get('disposition') or '') or rx_.search(r.get('name') or ''):
                missing_anchor.append(f'section 19 row {key} is withdrawn, and checklist row {k[0]} {k[1]} still claims it')
    for k, txt in better.items():
        if k in ids.rows:
            ids.rows[k]['better'] = ' / '.join(txt)
    ids.better = better
    return ids, missing_anchor


# --------------------------------------------------------------------------------------------
# The checklist
# --------------------------------------------------------------------------------------------
ROW_RE = re.compile(r'^\|\s*`?([^|`]+?)`?\s*\|\s*([a-z_]+)\s*\|(.*)\|\s*$')


def parse_checklist(text):
    rows = {}
    for ln in text.split('\n'):
        m = ROW_RE.match(ln)
        if not m or m.group(1) in ('ID',) or set(m.group(1)) <= set('-: '):
            continue
        cells = [c.strip() for c in m.group(3).split('|')]
        rows[(m.group(2), m.group(1).strip())] = cells
    return rows


def esc(s):
    return (s or '').replace('|', '\\|').replace('\n', ' ')[:900]


def write_checklist(ids, path, ref_commit):
    old = parse_checklist(path.read_text(encoding='utf-8')) if path.exists() else {}
    by_kind = collections.defaultdict(list)
    for (kind, ident), r in ids.rows.items():
        by_kind[kind].append((ident, r))
    lines = []
    head = path.read_text(encoding='utf-8').split('<!-- rows -->')[0] if path.exists() and '<!-- rows -->' in path.read_text(encoding='utf-8') else None
    if head:
        lines.append(head.rstrip('\n'))
    else:
        lines.append('# Manastorm parity checklist\n')
        lines.append('Written by `pipeline/tools/manastorm_walk.py --write` from the S1 extract; every row is one ID.')
    lines.append('\n<!-- rows -->\n')
    counts = {}
    for kind in KIND_ORDER:
        items = by_kind.get(kind, [])

        def key(x):
            return (0, int(x[0]), '') if re.fullmatch(r'\d+', x[0]) else (1, 0, x[0])
        items.sort(key=key)
        counts[kind] = len(items)
        lines.append(f'\n## {kind} ({len(items)})\n')
        lines.append('| ID | kind | name | CoA source | status | disposition (proposed, section 1b) | Better |')
        lines.append('|---|---|---|---|---|---|---|')
        for ident, r in items:
            prev = old.get((kind, ident))
            status = prev[2] if prev and len(prev) > 2 and prev[2] else 'NOT YET IMPLEMENTED'
            disp = prev[3] if prev and len(prev) > 3 and prev[3] and not prev[3].startswith(('kept', 'adjusted', 'replaced', 'UNVERIFIED')) else r['disposition']
            better = r.get('better') or ''
            lines.append(f'| `{esc(ident)}` | {kind} | {esc(r["name"])} | {esc(r["source"])} | {status} | {esc(disp)} | {esc(better)} |')
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    return counts


def check(ids, text):
    have = parse_checklist(text)
    missing = [k for k in ids.rows if k not in have]
    extra = [k for k in have if k not in ids.rows]
    return missing, extra


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--data', type=Path, default=DATA)
    ap.add_argument('--ref', type=Path, default=DEFAULT_REF)
    ap.add_argument('--coa-dbc', type=Path, default=DEFAULT_COA_DBC)
    ap.add_argument('--our-dbc', type=Path, default=DEFAULT_OUR_DBC)
    ap.add_argument('--our-core', type=Path, default=DEFAULT_OUR_CORE)
    ap.add_argument('--checklist', type=Path, default=CHECKLIST)
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--list', type=Path)
    ap.add_argument('--mutate', type=int, help='remove the Nth ID row of the checklist in memory, then check')
    ap.add_argument('--inject-nonspell', action='store_true', help='mutation: take a known non-spell constant as a spell (must fail)')
    ap.add_argument('--inject-missing-script', action='store_true', help='mutation: a boss whose ScriptName has no file (must fail)')
    ap.add_argument('--mutate-mechanic', action='store_true', help='mutation: a mechanic row shows a number its source does not hold')
    ap.add_argument('--mutate-required', action='store_true',
                    help='mutation: four required spells (1300182, 93311, 760302, 2102564) leave the append set (must fail)')
    ap.add_argument('--mutate-renumber', action='store_true',
                    help='mutation: spell 9336100 is given the new id 2100004, a spell of ours (must fail)')
    ap.add_argument('--mutate-withdrawn', action='store_true',
                    help='mutation: floor_experience claims money at the level cap again (must fail)')
    ap.add_argument('--mutate-word3', action='store_true',
                    help='mutation: a Messages row with word 3 set is marked kept (must fail)')
    ap.add_argument('--mutate-none-test', action='store_true',
                    help='mutation: dual_realm, measured by "none (recorded)", is marked kept (must fail)')
    ap.add_argument('--mutate-better', action='store_true',
                    help='mutation: section 19\'s flex health row maps to no checklist row (must fail)')
    ap.add_argument('--mutate-index-ref', action='store_true',
                    help='mutation: one SpellIcon reference names an id 2,000 below the plan\'s (must fail)')
    ap.add_argument('--mutate-adjusted', action='store_true',
                    help='mutation: spell 2090153, whose DurationIndex moves, is marked kept as authored (must fail)')
    ap.add_argument('--inject-missing-store-spell', action='store_true',
                    help='mutation: a run-store row casts a spell no Spell.dbc holds (must fail)')
    a = ap.parse_args()
    if a.write and (a.mutate is not None or a.inject_nonspell or a.inject_missing_script or a.mutate_mechanic or a.inject_missing_store_spell or a.mutate_renumber or a.mutate_required or a.mutate_adjusted or a.mutate_index_ref or a.mutate_better or a.mutate_withdrawn or a.mutate_none_test or a.mutate_word3):
        print('refused: --write with a mutation would write the mutated checklist; a mutation run writes nothing')
        return 2
    ids, missing_anchor = collect(a.data, a.ref, a.coa_dbc, a.our_dbc, a.our_core, a.inject_nonspell, a.inject_missing_script,
                                  a.mutate_mechanic, a.inject_missing_store_spell, a.mutate_renumber, a.mutate_required,
                                  a.mutate_adjusted, a.mutate_index_ref, a.mutate_better, a.mutate_withdrawn, a.mutate_none_test, a.mutate_word3)
    per = collections.Counter(k for k, _ in ids.rows)
    print(f'walk: {len(ids.rows)} Manastorm IDs from {a.data} and {a.ref} '
          f'({", ".join(f"{k} {per[k]}" for k in KIND_ORDER if per[k])})')
    if a.list:
        with open(a.list, 'w', encoding='utf-8', newline='\n') as f:
            f.write('kind\tid\tname\tsource\tdisposition\n')
            for (k, i), r in ids.rows.items():
                f.write('\t'.join([k, i, r['name'], r['source'], r['disposition']]).replace('\r', ' ') + '\n')
    if missing_anchor:
        for m in missing_anchor:
            print(f'FAIL {m}')
    if a.write and missing_anchor:
        print('wrote nothing: the walk fails its source checks')
    elif a.write:
        counts = write_checklist(ids, a.checklist, git(a.ref, 'rev-parse', 'HEAD').strip())
        print(f'wrote {a.checklist} ({sum(counts.values())} rows)')
        with open(a.data / 'hub_return.tsv', 'w', encoding='utf-8', newline='\n') as f:
            f.write('team_id\tgameobject_guid\tz_offset\tsources\tother rows (not ported)\tdecision\tthe pad\'s gameobject row\t'
                    'gameobject row (guid, id, map, zoneId, areaId, spawnMask, phaseMask, x, y, z, o, rotation0-3, spawntimesecs, '
                    'animprogress, state, ScriptName, VerifiedBuild, Comment)\n')
            for r in ids.hub_rows:
                f.write('\t'.join(tsv_text(str(x)) for x in r) + '\n')
        print(f'wrote {a.data / "hub_return.tsv"} ({len(ids.hub_rows)} teams)')
        # the spells the migrations append: S5's spell_dbc rows and main's Spell.dbc appendix
        with open(a.data / 'spell_append.tsv', 'w', encoding='utf-8', newline='\n') as f:
            f.write(append_text(ids))
        with open(a.data / 'mobility_rows.tsv', 'w', encoding='utf-8', newline='\n') as f:
            f.write('spell\tside\tfield\tvalue (text whole: backslash, tab, line feed and carriage return escaped as '
                    '\\\\, \\t, \\n, \\r)\n')
            for (sid, side), row in sorted(ids.mobility_rows.items()):
                for k, v in enumerate(row):
                    if v not in (0, ''):
                        f.write(f'{sid}\t{side}\t{k}\t' + tsv_text(v) + '\n')
        with open(a.data / 'spell_required.tsv', 'w', encoding='utf-8', newline='\n') as f:
            f.write('spell\tnamed by\tin the append set\n')
            for sid, (src, st) in sorted(ids.required.items()):
                f.write(f'{sid}\t{src}\t{st}\n')
        write_summary(a.data, walk_summary(ids))
        print(f'wrote {a.data / "spell_append.tsv"} ({len(ids.appended)} spells; '
              f'{sum(1 for v in ids.appended.values() if v[2] != "yes")} not on the client list of agent 2)')
    else:
        # without --write: the committed spell_append.tsv must be what the walk writes now, against the plan read at this run
        # (a table left from an earlier plan, as round 7's 9,105,xxx SpellIcon block, fails here)
        committed = (a.data / 'spell_append.tsv').read_text(encoding='utf-8') if (a.data / 'spell_append.tsv').exists() else ''
        sp_ = a.data / 'summary_server.tsv'
        have_ = {r['key']: r['value'] for r in read_tsv(sp_) if r['key'].startswith('walk.')} if sp_.exists() else {}
        want_ = {k: str(v) for k, v in walk_summary(ids)}
        if have_ != want_:
            missing_anchor.append('summary_server.tsv: its walk.* keys differ from the walk\'s counts: run --write')
        if committed != append_text(ids):
            old = {ln.split('\t', 1)[0]: ln for ln in committed.splitlines()[1:]}
            rows_ = []
            for sid, ln in old.items():
                c = ln.split('\t')
                if len(c) >= 7:
                    rows_ += [(sid, 'client row', c[5]), (sid, 'realm row', c[6])]
            stale = plan_ref_fails(rows_, *ids.plan)
            for f_ in stale[:10]:
                print('FAIL committed spell_append.tsv:', f_)
            missing_anchor.append(f'spell_append.tsv differs from what the walk writes now ({len(stale)} references against '
                                  f'the plan): run --write')
    text = a.checklist.read_text(encoding='utf-8') if a.checklist.exists() else ''
    if a.mutate is not None:
        lines = text.split('\n')
        idx = [i for i, ln in enumerate(lines) if ROW_RE.match(ln) and not ln.startswith('| ID ') and not ln.startswith('|---')]
        victim = lines[idx[a.mutate % len(idx)]]
        print(f'mutation: removed checklist row {a.mutate % len(idx)}: {victim[:120]}')
        lines.pop(idx[a.mutate % len(idx)])
        text = '\n'.join(lines)
    missing, extra = check(ids, text)
    for k in missing[:50]:
        print(f'MISSING {k[0]} {k[1]}')
    if len(missing) > 50:
        print(f'... {len(missing) - 50} more missing')
    for k in extra[:20]:
        print(f'not in the reference any more (kept, for review): {k[0]} {k[1]}')
    ok = not missing and not missing_anchor
    print(f'walk: {"PASS" if ok else "FAIL"}: {len(ids.rows) - len(missing)} of {len(ids.rows)} IDs in the checklist, '
          f'{len(missing)} missing, {len(extra)} extra, {len(missing_anchor)} failed source checks (mechanic anchors, non-spell constants)')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
