#!/usr/bin/env python3
"""P19-REST: write the bb-P19-REST-* gameplay scenarios.

Usage: Q456DB=<export dir>/ p19_rest_scenarios.py <scenario dir>
  bb-P19-REST-quest-and-object-data-match-cache   data check: CMSG_QUEST_QUERY / CMSG_GAMEOBJECT_QUERY answers carry the
                                                   live Bronzebeard cache values for every quest/object P19-REST added
  bb-P19-REST-restored-quests-in-game             Proof of Treachery chain (new givers/enders) and Dirge Quikcleave's
                                                   three cooking quests: their objective drops really drop (summoned
                                                   creatures of the entries the drops were added to are killed and looted),
                                                   then each quest is taken, completed and turned in through native packets
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p19_q456_restore import qcache, n  # noqa: E402
import p19_g13_common as C  # noqa: E402

OUT = sys.argv[1]
QC = qcache()
GC = C.gocache()
PRE = {'Method': 1, 'MinLevel': 3, 'ZoneOrSort': 4, 'Type': 5, 'SuggestedPlayers': 6, 'RepObjectiveFaction': 7, 'RepObjectiveValue': 8,
       'RewXPId': 12, 'RewSpell': 15, 'SrcItemId': 19, 'Flags': 20}
for i in range(1, 5):
    PRE[f'RewardItem{i}'] = 24 + 2 * i
    PRE[f'RewardAmount{i}'] = 25 + 2 * i
for i in range(1, 7):
    PRE[f'RewardChoiceItemId{i}'] = 32 + 2 * i
    PRE[f'RewardChoiceItemCount{i}'] = 33 + 2 * i
for i in range(1, 6):
    PRE[f'RewardFactionId{i}'] = 45 + i
    PRE[f'RewardFactionValueId{i}'] = 50 + i
POST = {}
for i in range(1, 5):
    POST[f'RequiredNpcOrGo{i}'] = 4 * (i - 1)
    POST[f'RequiredNpcOrGoCount{i}'] = 4 * (i - 1) + 1
    POST[f'RequiredSourceItemId{i}'] = 4 * (i - 1) + 2
for i in range(1, 7):
    POST[f'RequiredItemId{i}'] = 16 + 2 * (i - 1)
    POST[f'RequiredItemCount{i}'] = 17 + 2 * (i - 1)
TEXTF = ('Title', 'Objectives', 'Details', 'EndText', 'CompletedText')


def frag(t):
    parts = [p for p in re.split(r'\$[A-Za-z]|[\r\n]', t) if p.strip()]
    return (max(parts, key=len).strip() if parts else '')[:80]


PLAYERS = [{'id': 'ally', 'race': 1, 'class': 1, 'level': 60, 'melee_hit_rating': 10000, 'expertise_rating': 10000}]
BAGS = [{'action': 'add_item', 'label': 'SETUP: four 36-slot bags (room for every corpse item)', 'actor': 'ally', 'item': 23162, 'count': 4}] + \
       [{'action': 'equip', 'label': f'SETUP: bag slot {s}', 'actor': 'ally', 'item': 23162, 'slot': s} for s in (19, 20, 21, 22)]


def write(name, title, contract, steps, timeout):
    d = {'schema': 1, 'name': title, 'contract': contract, 'timeout_ms': timeout, 'players': PLAYERS,
         'steps': [{'action': 'wait', 'ms': 1000},
                   {'action': 'set_phase', 'label': 'Join world phase 1, where the quest NPCs are spawned', 'actor': 'ally', 'value': 1}] + BAGS + steps}
    with open(os.path.join(OUT, name + '.json'), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(d, fh, indent=2, ensure_ascii=False)
        fh.write('\n')
    print(name, len(d['steps']), 'steps')


# ---------------------------------------------------------------- data check
D = [{'action': 'client_packet', 'label': 'CONTROL: query a quest id that does not exist', 'actor': 'ally', 'opcode': 92, 'fields': [{'u32': 99999999}], 'consumed': False},
     {'action': 'assert', 'label': 'CONTROL: no quest query response for an unknown quest', 'actor': 'ally', 'metric': 'server_packets', 'opcode': 93, 'row': 99999999, 'equals': 0, 'within_ms': 1500}]
for q in ('100500', '100501', '100503', '255035', '254049'):
    c = QC[q]
    D.append({'action': 'client_packet', 'label': f'query quest {q}', 'actor': 'ally', 'opcode': 92, 'fields': [{'u32': int(q)}], 'consumed': False})
    D.append({'action': 'assert', 'label': f'quest {q} {c["Title"]} answered (DISCRIMINATING: missing before P19-REST)', 'actor': 'ally', 'metric': 'server_packets',
              'opcode': 93, 'row': int(q), 'min': 1, 'within_ms': 3000})
    for f, idx in PRE.items():
        v = int(n(c[f])) & 0xFFFFFFFF
        if f == 'Flags':
            v &= 0xFFFF
        D.append({'action': 'assert', 'label': f'quest {q} {f} = live {v} (questcache row {c["_row"]})', 'actor': 'ally', 'metric': 'server_packet_u32',
                  'opcode': 93, 'row': int(q), 'index': idx, 'equals': v})
    for f, idx in POST.items():
        v = int(n(c[f])) & 0xFFFFFFFF
        D.append({'action': 'assert', 'label': f'quest {q} {f} = live {v} (questcache row {c["_row"]})', 'actor': 'ally', 'metric': 'server_packet_u32',
                  'opcode': 93, 'row': int(q), 'offset': 260, 'skip_strings': 5, 'index': idx, 'equals': v})
    for f in TEXTF:
        fr = frag(c[f])
        if fr and fr != '(NULL)':
            D.append({'action': 'assert', 'label': f'quest {q} {f} carries the live wording (questcache row {c["_row"]})', 'actor': 'ally',
                      'metric': 'server_packet_contains', 'opcode': 93, 'row': int(q), 'text': fr, 'equals': 1})


def sgn(v):
    i = int(float(C.n(v)))
    return i - 2 ** 32 if i >= 2 ** 31 else i


for e in ('70', '515526', '518154'):
    c = GC[e]
    D.append({'action': 'client_packet', 'label': f'CMSG_GAMEOBJECT_QUERY {e}', 'actor': 'ally', 'opcode': 94, 'fields': [{'u32': int(e)}, {'u64': 0}], 'consumed': False})
    D.append({'action': 'assert', 'label': f'{e} {c["name"][:60]} matches the Bronzebeard gameobject cache row {c["_row"]} (full name, {len(c["name"])} characters)',
              'actor': 'ally', 'metric': 'gameobject_query_mismatches', 'entry': int(e),
              'expect': {'type': int(c['type']), 'display_id': int(c['displayId']), 'name': c['name'], 'icon_name': c['IconName'],
                         'cast_bar_caption': c['castBarCaption'], 'size': float(c['size']),
                         'data': {str(i): sgn(c[f'Data{i}']) for i in range(24)}},
              'equals': 0, 'within_ms': 5000})
write('bb-P19-REST-quest-and-object-data-match-cache', 'Bronzebeard P19-REST: the restored quests and objects send what live Bronzebeard sent',
      ['Data check against the Bronzebeard caches (questcache/gameobjectcache, row per assert). CMSG_QUEST_QUERY of the six quests',
       'P19-REST restored (Dirge Quikcleave 100500/100501/100503, Contractual Concern 255035, 254049 whose giver comes with',
       'P19-N5r; 18057/18113 are written only with their P19-N5r creatures and are not checked here) answers',
       'with every cached number (numbers by word index, objectives after the five strings: offset 260, skip_strings 5) and',
       'the longest $-free fragment of each text; CMSG_GAMEOBJECT_QUERY of transport 70 Sister Mercy and the two doodads whose',
       'names are longer than the old 100-character column answers with every cached field, the full name included.',
       'CONTROL: an unknown quest id gets no response. Before rev_20261124_10_bb_p19_rest_* none of these ids is answered.'], D, 300000)

# ---------------------------------------------------------------- in game
SHIELD = 642


def go(guid, entry, mapid, label):
    return [{'action': 'set_aura', 'label': f'SETUP: immune on the way (spell {SHIELD})', 'actor': 'ally', 'spell': SHIELD, 'stacks': 0},
            {'action': 'set_aura', 'label': 'SETUP: clear Forbearance 25771', 'actor': 'ally', 'spell': 25771, 'stacks': 0},
            {'action': 'set_aura', 'label': f'SETUP: immune on the way (spell {SHIELD})', 'actor': 'ally', 'spell': SHIELD, 'stacks': 1},
            {'action': 'teleport_to_spawn', 'label': label, 'actor': 'ally', 'guid': guid},
            {'action': 'assert', 'label': f'SETUP: reached map {mapid}', 'actor': 'ally', 'metric': 'map_id', 'equals': mapid, 'within_ms': 15000},
            {'action': 'assert', 'label': f'DISCRIMINATING: the world spawn of {entry} stands here', 'actor': 'ally', 'metric': 'nearby_creature_count',
             'entry': entry, 'min': 1, 'within_ms': 15000}]


JAINA, VARIAN, DIRGE = (7895, 4968, 1), (10495, 29611, 0), (23413, 8125, 1)
R = [{'action': 'prepare_quest', 'label': 'SETUP: prerequisite 11142 Survey Alcaz Island completed', 'actor': 'ally', 'quest': 11142},
     {'action': 'reward_quest', 'label': 'SETUP: prerequisite 11142 rewarded', 'actor': 'ally', 'quest': 11142}]
for q, giver, ender, t in ((11222, JAINA, VARIAN, 'Proof of Treachery'), (11223, VARIAN, JAINA, 'Return to Jaina')):
    R += go(giver[0], giver[1], giver[2], f'go to the giver of {q} {t} ({giver[1]})')
    R += [{'action': 'assert', 'label': f'DISCRIMINATING: {giver[1]} offers {q} (no giver before P19-REST)', 'actor': 'ally', 'metric': 'quest_takeable', 'quest': q, 'equals': 1},
          {'action': 'quest_accept', 'label': f'take {q} {t} from {giver[1]}', 'actor': 'ally', 'quest': q, 'entry': giver[1]},
          {'action': 'assert', 'label': f'{q} is in the quest log and complete (a talk-to quest)', 'actor': 'ally', 'metric': 'quest_status', 'quest': q, 'equals': 1, 'within_ms': 5000}]
    R += go(ender[0], ender[1], ender[2], f'go to the ender of {q} ({ender[1]})')
    R += [{'action': 'quest_turn_in', 'label': f'turn {q} in to {ender[1]}', 'actor': 'ally', 'quest': q, 'entry': ender[1]},
          {'action': 'assert', 'label': f'{q} {t} rewarded', 'actor': 'ally', 'metric': 'quest_rewarded', 'quest': q, 'equals': 1, 'within_ms': 5000}]
# objective drops: kill and loot summoned copies of each creature the drop was added to; at least one drop must arrive
R.append({'action': 'teleport', 'label': 'SETUP: drop checks on GM Island, away from guards and other creatures', 'actor': 'ally', 'map': 1, 'x': 16222.1, 'y': 16252.1, 'z': 12.5873})
R.append({'action': 'learn', 'label': 'SETUP: Death Touch Copy 24080 kills outright', 'actor': 'ally', 'spell': 24080})
DROPS = (('100584', 'Ghost Dust', 50, ['7068', '7069', '7070', '7071', '7072', '7075'] * 2),
         ('100585', 'Large Hydra Scale', 80, ['4374'] * 6),
         ('100586', 'Shard of Nevermelting Ice', 50, ['7428', '7429'] * 6))
k = 0
for item, name, ch, ents in DROPS:
    R.append({'action': 'assert', 'label': f'SETUP: no {name} {item} in the bags yet', 'actor': 'ally', 'metric': 'item_count', 'item': int(item), 'equals': 0})
    for e in ents:
        k += 1
        a = f'mob{k}'
        R += [{'action': 'set_aura', 'label': 'SETUP: clear Divine Shield (it lasts 12 s)', 'actor': 'ally', 'spell': SHIELD, 'stacks': 0},
              {'action': 'set_aura', 'label': 'SETUP: clear Forbearance 25771', 'actor': 'ally', 'spell': 25771, 'stacks': 0},
              {'action': 'set_aura', 'label': f'SETUP: fresh Divine Shield {SHIELD} for this fight', 'actor': 'ally', 'spell': SHIELD, 'stacks': 1},
              {'action': 'assert', 'label': 'SETUP: ally is alive', 'actor': 'ally', 'metric': 'alive', 'equals': 1},
              {'action': 'summon', 'label': f'SETUP: a {e} (one of the creatures {name} {item} drops from at {ch}%)', 'actor': 'ally', 'as': a, 'entry': int(e), 'distance': 4, 'unowned': True},
              {'action': 'cast', 'label': f'kill {a} with Death Touch Copy 24080 (the player tags it)', 'actor': 'ally', 'spell': 24080, 'target': a},
              {'action': 'assert', 'label': f'{a} ({e}) is killed', 'actor': a, 'metric': 'alive', 'equals': 0, 'within_ms': 5000},
              {'action': 'loot_creature', 'label': f'open the corpse of {a}', 'actor': 'ally', 'target': a}]
        R += [{'action': 'loot_slot', 'label': f'take loot slot {s}', 'actor': 'ally', 'slot': s} for s in range(8)]
        R.append({'action': 'close_loot', 'actor': 'ally'})
    p = (1 - ch / 100) ** len(ents)
    R.append({'action': 'assert', 'label': f'DISCRIMINATING: {name} {item} dropped from the {len(ents)} corpses (P19-REST exiles creature_loot; '
              f'no source before; chance of no drop {p:.1e})', 'actor': 'ally', 'metric': 'item_count', 'item': int(item), 'min': 1, 'within_ms': 3000})
R += go(DIRGE[0], DIRGE[1], DIRGE[2], 'go to Dirge Quikcleave in Gadgetzan')
for q in ('100500', '100501', '100503'):
    c = QC[q]
    R += [{'action': 'assert', 'label': f'DISCRIMINATING: Dirge offers {q} {c["Title"]} (missing before P19-REST)', 'actor': 'ally', 'metric': 'quest_takeable', 'quest': int(q), 'equals': 1},
          {'action': 'quest_accept', 'label': f'take {q} from Dirge Quikcleave 8125', 'actor': 'ally', 'quest': int(q), 'entry': 8125},
          {'action': 'assert', 'label': f'{q} is in the quest log', 'actor': 'ally', 'metric': 'quest_status', 'quest': int(q), 'min': 1, 'max': 3, 'within_ms': 5000}]
    for i in range(1, 7):
        it, cnt = c[f'RequiredItemId{i}'], int(n(c[f'RequiredItemCount{i}']))
        if it not in ('', '0'):
            R.append({'action': 'add_item', 'label': f'SETUP: the {cnt} x {it} the objective asks for', 'actor': 'ally', 'item': int(it), 'count': cnt})
    R += [{'action': 'assert', 'label': f'{q} objectives complete', 'actor': 'ally', 'metric': 'quest_status', 'quest': int(q), 'equals': 1, 'within_ms': 5000},
          {'action': 'quest_turn_in', 'label': f'turn {q} in to Dirge Quikcleave 8125', 'actor': 'ally', 'quest': int(q), 'entry': 8125},
          {'action': 'assert', 'label': f'{q} {c["Title"]} rewarded', 'actor': 'ally', 'metric': 'quest_rewarded', 'quest': int(q), 'equals': 1, 'within_ms': 5000}]
ZEBEL, SNAZZY = (9975000, 449390, 1), (9975001, 749258, 1)
R += go(ZEBEL[0], ZEBEL[1], ZEBEL[2], 'go to Zebel Shplit at Steamwheedle Port')
R += [{'action': 'assert', 'label': 'DISCRIMINATING: Zebel Shplit offers 255035 Contractual Concern (missing before P19-REST)', 'actor': 'ally', 'metric': 'quest_takeable', 'quest': 255035, 'equals': 1},
      {'action': 'quest_accept', 'label': 'take 255035 from Zebel Shplit 449390', 'actor': 'ally', 'quest': 255035, 'entry': 449390},
      {'action': 'assert', 'label': '255035 is in the quest log and complete (find-the-NPC quest)', 'actor': 'ally', 'metric': 'quest_status', 'quest': 255035, 'equals': 1, 'within_ms': 5000}]
R += go(SNAZZY[0], SNAZZY[1], SNAZZY[2], 'go to Snazzy Boomsprocket on the south coast')
R += [{'action': 'quest_turn_in', 'label': 'turn 255035 in to Snazzy Boomsprocket 749258', 'actor': 'ally', 'quest': 255035, 'entry': 749258},
      {'action': 'assert', 'label': '255035 Contractual Concern rewarded', 'actor': 'ally', 'metric': 'quest_rewarded', 'quest': 255035, 'equals': 1, 'within_ms': 5000},
      {'action': 'assert', 'label': 'the cached chain continues: 255036 Sea Giant Fantasy is offered next', 'actor': 'ally', 'metric': 'quest_takeable', 'quest': 255036, 'equals': 1}]
write('bb-P19-REST-restored-quests-in-game', 'Bronzebeard P19-REST: the restored givers, quests and drops work in game',
      ['Proof of Treachery 11222 / Return to Jaina 11223 (no giver before) are taken from Lady Jaina Proudmoore and King Varian',
       'Wrynn and turned in at the other one (INFERRED chain, rev_20261124_10_bb_p19_rest_01). Ghost Dust, Large Hydra Scale and',
       'Shard of Nevermelting Ice (no drop source before) drop from the creatures the db.exil.es loot names: summoned copies are',
       'killed and every loot slot is taken until at least one copy is in the bags (chance of a false failure < 1e-3). Then',
       'Dirge Quikcleave offers 100500/100501/100503, they complete with their objective items and are turned in to him.',
       'Contractual Concern 255035 is taken from Zebel Shplit and turned in to Snazzy Boomsprocket (INFERRED giver).'], R, 600000)
