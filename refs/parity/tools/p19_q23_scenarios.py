"""Write the bb-P19-Q23-* gameplay scenarios (zone quests per band, restored quests and givers, data check vs the cache)."""
import sys
sys.path.insert(0, "/mnt/e/Bronzebeard/repo/refs/parity/tools")
from p19_q23_common import *

OUT = '/home/bronzebeard/bb-runtime/wt/p19-q23/apps/coa-gameplay-test/scenarios/'
QC = qcache()
cand = json.load(open('/home/bronzebeard/p19q23/cand.json'))
gen1 = json.load(open('/home/bronzebeard/p19q23/gen1_done.json'))
qt = {r['ID']: r for r in rd('quest_template')}
QST = {str(i[1]): i for i, _ in dbc('QuestSuperTrack.dbc')}
ST = {i[0]: (i[1], fl[2], fl[3], fl[4]) for i, fl in dbc('SuperTrack.dbc')}
gobj = {r['guid']: r for r in rd('gameobject')}
ACT = {1: 'ally', 2: 'horde'}
PLAYERS = [{'id': 'ally', 'race': 1, 'class': 1, 'level': 60}, {'id': 'horde', 'race': 2, 'class': 1, 'level': 60}]


SHIELD = 642  # Divine Shield: the fixture player is immune while it visits hostile zones and dungeons


def tp(actor, kind, grid, label, entry=None):
    return [{'action': 'assert', 'label': f'SETUP: {actor} is alive', 'actor': actor, 'metric': 'alive', 'equals': 1},
            {'action': 'assert', 'label': f'SETUP: {actor} map before the trip', 'actor': actor, 'metric': 'map_id', 'min': -1, 'max': 100000},
            {'action': 'set_aura', 'label': f'SETUP: {actor} immune to damage on the way (spell {SHIELD})', 'actor': actor, 'spell': SHIELD, 'stacks': 0},
            {'action': 'set_aura', 'label': f'SETUP: {actor} clears Forbearance 25771', 'actor': actor, 'spell': 25771, 'stacks': 0},
            {'action': 'set_aura', 'label': f'SETUP: {actor} immune to damage on the way (spell {SHIELD})', 'actor': actor, 'spell': SHIELD, 'stacks': 1}] + _tp(actor, kind, grid, label, entry)


def _tp(actor, kind, grid, label, entry=None):
    g, m, x, y, z = grid
    if kind == 'c':
        s = [{'action': 'teleport_to_spawn', 'label': label, 'actor': actor, 'guid': int(g)},
             {'action': 'assert', 'label': f'SETUP: {actor} reached map {m}', 'actor': actor, 'metric': 'map_id', 'equals': m, 'within_ms': 15000}]
        if entry:
            s.append({'action': 'assert', 'label': f'DISCRIMINATING: the world spawn of {entry} stands here', 'actor': actor,
                      'metric': 'nearby_creature_count', 'entry': int(entry), 'min': 1, 'within_ms': 15000})
        return s
    s = [{'action': 'teleport', 'label': label, 'actor': actor, 'map': m, 'x': x, 'y': y, 'z': z + 0.5, 'ignore_access': True},
         {'action': 'assert', 'label': f'SETUP: {actor} reached map {m}', 'actor': actor, 'metric': 'map_id', 'equals': m, 'within_ms': 15000}]
    if entry:
        s.append({'action': 'assert', 'label': f'DISCRIMINATING: the world object {entry} stands here', 'actor': actor,
                  'metric': 'nearby_gameobject_count', 'entry': int(entry), 'min': 1, 'within_ms': 15000})
    return s


def quest_steps(c):
    a = ACT[c['race']]
    q = int(c['q'])
    t = c['title']
    s = []
    for p in c['chain']:
        s += [{'action': 'prepare_quest', 'label': f'SETUP: prerequisite {p} completed', 'actor': a, 'quest': int(p)},
              {'action': 'reward_quest', 'label': f'SETUP: prerequisite {p} rewarded', 'actor': a, 'quest': int(p)}]
    if c.get('rep') and c['rep'][0] != '0':
        s.append({'action': 'set_reputation', 'label': f'SETUP: standing {c["rep"][1]} with faction {c["rep"][0]} (quest gate)',
                  'actor': a, 'id': int(c['rep'][0]), 'value': max(c['rep'][1], 0)})
    s += tp(a, c['gkind'], c['ggrid'], f'{a} goes to the giver of {q} {t} ({c["gkind"]}{c["giver"]})', c['giver'])
    acc = {'action': 'quest_accept', 'label': f'take {q} {t} from its giver {c["giver"]}', 'actor': a, 'quest': q}
    acc['entry' if c['gkind'] == 'c' else 'gameobject'] = int(c['giver'])
    s.append(acc)
    s.append({'action': 'assert', 'label': f'{q} is in the quest log', 'actor': a, 'metric': 'quest_status', 'quest': q, 'min': 1, 'max': 3, 'within_ms': 5000})
    for it, cnt in c['items']:
        s.append({'action': 'add_item', 'label': f'SETUP: the {cnt} x item {it} the objective asks for', 'actor': a, 'item': int(it), 'count': cnt})
    if c['kills']:
        s.append({'action': 'quest_complete', 'label': f'SETUP: kill/use objectives of {q} credited', 'actor': a, 'quest': q})
    s.append({'action': 'assert', 'label': f'{q} objectives complete', 'actor': a, 'metric': 'quest_status', 'quest': q, 'equals': 1, 'within_ms': 5000})
    s += tp(a, c['ekind'], c['egrid'], f'{a} goes to the ender of {q} ({c["ekind"]}{c["ender"]})', c['ender'])
    ti = {'action': 'quest_turn_in', 'label': f'turn {q} in to its ender {c["ender"]}', 'actor': a, 'quest': q}
    ti['entry' if c['ekind'] == 'c' else 'gameobject'] = int(c['ender'])
    s.append(ti)
    s.append({'action': 'assert', 'label': f'{q} {t} rewarded', 'actor': a, 'metric': 'quest_rewarded', 'quest': q, 'equals': 1, 'within_ms': 5000})
    s.append({'action': 'teleport', 'label': f'SETUP: {a} waits at home while the other player quests', 'actor': a, **HOME[a]})
    return s


HOME = {'ally': {'map': 0, 'x': -8949.95, 'y': -132.49, 'z': 83.53}, 'horde': {'map': 1, 'x': 1629.4, 'y': -4373.4, 'z': 31.3}}


BAGS = [x for p in PLAYERS for x in [{'action': 'add_item', 'label': f'SETUP: four 18-slot bags for the quest rewards ({p["id"]})', 'actor': p['id'], 'item': 14156, 'count': 4}]
        + [{'action': 'equip', 'label': f'SETUP: bag slot {s} ({p["id"]})', 'actor': p['id'], 'item': 14156, 'slot': s} for s in (19, 20, 21, 22)]]


def write(name, title, contract, steps, timeout):
    d = {'schema': 1, 'name': title, 'contract': contract, 'timeout_ms': timeout, 'players': PLAYERS,
         'steps': [{'action': 'wait', 'ms': 1000}] + [{'action': 'set_phase', 'label': f'Join world phase 1, where the quest NPCs are spawned ({p["id"]})', 'actor': p['id'], 'value': 1} for p in PLAYERS] + BAGS + steps}
    json.dump(d, open(OUT + name + '.json', 'w'), indent=2, ensure_ascii=False)
    print(name, len(d['steps']), 'steps')


for band, rng in (('Q2', '21-40'), ('Q3', '41-60')):
    cs = [c for c in cand if c['band'] == band]
    steps = []
    for c in cs:
        steps += quest_steps(c)
    zones = ', '.join(f"{c['zone']}:{c['q']}" for c in cs)
    write(f'bb-P19-Q23-zone-quests-{rng}-take-complete-turn-in', f'Bronzebeard P19.{band}: one zone quest per zone at levels {rng} can be taken, completed and turned in',
          [f'P19.{band} fixed the level {rng} zone quests that differ from the live Bronzebeard quest cache (refs/parity/P19-quests.tsv).',
           'For every zone of that batch one quest (zone id:quest) is taken from its spawned giver through the native accept packet,',
           'its item objectives are filled with the items they ask for (kill/use objectives are credited as setup), and it is turned',
           'in to its spawned ender through the native reward packets: ' + zones + '.',
           'Prerequisites are completed and rewarded as setup. Removing a giver, ender or spawn, or a level/reputation gate the',
           'player cannot pass, fails the case.'], steps, min(600000, 60000 + 15000 * len(cs)))

# ------------------------------------------------------------------ restored quests + new givers/enders/spawns
R = []
R += [{'action': 'assert', 'label': f'{lab} {g} stands on the ground', 'actor': 'ally', 'metric': 'spawn_placement', 'guid': g,
       'spawn_type': 'creature', 'tolerance': 1.5, 'equals': 0} for g, lab in ((12192001, 'Highlord Bolvar Fordragon'), (12192002, 'Varimathras'))]
R += [{'action': 'assert', 'label': f'{lab} {g} is within 1.5 yd of its ground', 'actor': 'ally', 'metric': 'spawn_ground_gap', 'guid': g,
       'spawn_type': 'creature', 'min': -1.5, 'max': 1.5} for g, lab in ((12192001, 'Highlord Bolvar Fordragon'), (12192002, 'Varimathras'))]
R += [{'action': 'assert', 'label': f'{lab} {g} has a client display', 'actor': 'ally', 'metric': 'spawn_display_state', 'guid': g,
       'spawn_type': 'creature', 'equals': 2} for g, lab in ((12192001, 'Highlord Bolvar Fordragon'), (12192002, 'Varimathras'))]
SP = {}
for r in rd('creature'):
    if r['id'] in ('9562', '344', '14183', '14347', '3982', '14921', '13278', '10929', '9023', '15022') and r['id'] not in SP:
        SP[r['id']] = (r['guid'], int(r['map']), 0, 0, 0)
SP['1748'] = ('12192001', 0, 0, 0, 0)
SP['2425'] = ('12192002', 0, 0, 0, 0)


def simple(q, race, giver, ender, items=(), kills=False, chain=(), rep=None, extra_before_turnin=(), reward=0):
    c = dict(q=q, title=QC[q]['Title'], race=race, giver=giver, ender=ender, gkind='c', ekind='c', ggrid=SP[giver], egrid=SP[ender],
             items=list(items), kills=kills, chain=list(chain), rep=rep)
    s = quest_steps(c)
    if extra_before_turnin:
        i = next(k for k, x in enumerate(s) if x['action'] == 'assert' and x.get('equals') == 1 and x.get('metric') == 'quest_status')
        s[i:i] = list(extra_before_turnin)
    if reward:
        for x in s:
            if x['action'] == 'quest_turn_in':
                x['reward'] = reward
    return s


# Alliance chain 4182 -> 4183 -> 4184 at the new givers/enders (Helendis, Solomon, Bolvar spawn)
R += simple('4182', 1, '9562', '9562', kills=True)
R.append({'action': 'assert', 'label': '4183 is offered next (cache NextQuestInChain of 4182)', 'actor': 'ally', 'metric': 'quest_takeable', 'quest': 4183, 'equals': 1})
R += simple('4183', 1, '9562', '344', items=[(n(qt['4183'][f'RequiredItemId{i}']), int(n(qt['4183'][f'RequiredItemCount{i}']))) for i in range(1, 7) if n(qt['4183'][f'RequiredItemId{i}']) != '0' and n(qt['4183'][f'RequiredItemId{i}']) != n(qt['4183']['StartItem'])])
R += simple('4184', 1, '344', '1748', items=[(n(qt['4184'][f'RequiredItemId{i}']), int(n(qt['4184'][f'RequiredItemCount{i}']))) for i in range(1, 7) if n(qt['4184'][f'RequiredItemId{i}']) != '0' and n(qt['4184'][f'RequiredItemId{i}']) != n(qt['4184']['StartItem'])])
R += simple('6804', 2, '13278', '13278', items=[('18294', 0)][:0] + [(n(qt['6804'][f'RequiredItemId{i}']), int(n(qt['6804'][f'RequiredItemCount{i}']))) for i in range(1, 7) if n(qt['6804'][f'RequiredItemId{i}']) not in ('0', n(qt['6804']['StartItem']))])
R += simple('6502', 1, '10929', '10929', chain=['6501'], kills=False, items=[(n(qt['6502'][f'RequiredItemId{i}']), int(n(qt['6502'][f'RequiredItemCount{i}']))) for i in range(1, 7) if n(qt['6502'][f'RequiredItemId{i}']) != '0'])
R += simple('1048', 2, '2425', '2425', kills=True)
R += simple('6521', 2, '2425', '2425', chain=['6522'], items=[('17009', 1)])
# restored quests
R += simple('1311', 1, '14183', '14183', items=[('15997', 2000)])
R += simple('1312', 1, '14183', '14183', items=[('15997', 10000)])
R += simple('77734', 1, '14347', '14347', items=[('7082', 5), ('7081', 10), ('7069', 10)])
wn = QST['255118'][2]
wm, wx, wy, wz = ST[wn] if wn in ST else (None, 0, 0, 0)
fill = [{'action': 'teleport', 'label': f'horde goes to the waterfall (QuestSuperTrack objective node {wn} of 255118)', 'actor': 'horde', 'map': wm, 'x': wx, 'y': wy, 'z': wz + 0.5},
        {'action': 'wait', 'ms': 2000},
        {'action': 'use_item', 'label': 'fill the Empty Bucket 355210 the quest provided (spell 355723 creates Fresh Water)', 'actor': 'horde', 'item': 355210, 'spell': 355723},
        {'action': 'assert', 'label': 'Fresh Water 355206 in the bags', 'actor': 'horde', 'metric': 'item_count', 'item': 355206, 'min': 1, 'within_ms': 8000}] if wm is not None else []
fill = [{'action': 'assert', 'label': 'the quest provided the Empty Bucket 355210 (cached SrcItemId)', 'actor': 'horde', 'metric': 'item_count', 'item': 355210, 'equals': 1, 'within_ms': 5000},
        {'action': 'add_item', 'label': 'SETUP: Fresh Water 355206 (the bucket spell 355723 did not cast in a socketless session: open item, see P19-Q23-done.tsv)', 'actor': 'horde', 'item': 355206, 'count': 1}]
R += simple('255118', 2, '3982', '3982', extra_before_turnin=fill)
R += simple('808246', 1, '14921', '14921', items=[('19858', 10)], rep=('270', 42000), reward=0)
write('bb-P19-Q23-restored-quests-and-givers', 'Bronzebeard P19.Q2/Q3: restored quests and the new givers, enders and spawns work in game',
      ['P19.Q2/Q3 restored five live quests (1311, 1312, 77734, 255118, 808246), added givers/enders from the client',
       "QuestSuperTrack turn-in nodes and the cache chain (4182-4184, 6502, 6804, 8162, 4264, 6501) and spawned Highlord Bolvar",
       'Fordragon 1748 and Varimathras 2425 at their turn-in nodes. Both spawns must stand on the ground; each restored or',
       're-given quest is taken from its giver, its objective items are carried (255118 must hand out the Empty Bucket; the',
       'Fresh Water is setup) and it is turned in for its reward through the native packets.'], R, 600000)

# ------------------------------------------------------------------ data check: quest query responses carry the live values
PRE = {'Method': 1, 'MinLevel': 3, 'ZoneOrSort': 4, 'Type': 5, 'SuggestedPlayers': 6, 'RepObjectiveFaction': 7, 'RepObjectiveValue': 8,
       'NextQuestInChain': 11, 'RewXPId': 12, 'RewSpell': 15, 'SrcItemId': 19, 'Flags': 20}
for i in range(1, 5):
    PRE[f'RewardItem{i}'] = 24 + 2 * i
    PRE[f'RewardAmount{i}'] = 25 + 2 * i
for i in range(1, 7):
    PRE[f'RewardChoiceItemId{i}'] = 32 + 2 * i
    PRE[f'RewardChoiceItemCount{i}'] = 33 + 2 * i
for i in range(1, 6):
    PRE[f'RewardFactionId{i}'] = 45 + i
    PRE[f'RewardFactionValueId{i}'] = 50 + i
PRE['PointOpt'] = 64
POST = {}
for i in range(1, 5):
    POST[f'RequiredNpcOrGo{i}'] = 4 * (i - 1)
    POST[f'RequiredNpcOrGoCount{i}'] = 4 * (i - 1) + 1
    POST[f'RequiredSourceItemId{i}'] = 4 * (i - 1) + 2
for i in range(1, 7):
    POST[f'RequiredItemId{i}'] = 16 + 2 * (i - 1)
    POST[f'RequiredItemCount{i}'] = 17 + 2 * (i - 1)
TEXTF = {'Title', 'Objectives', 'Details', 'EndText', 'CompletedText', 'ObjectiveText1', 'ObjectiveText2', 'ObjectiveText3', 'ObjectiveText4'}


def frag(t):
    parts = [p for p in re.split(r'\$[A-Za-z]|[\r\n]', t) if p.strip()]
    best = max(parts, key=len).strip() if parts else ''
    return best[:80]


per_q = collections.defaultdict(set)
for band, q, kind, field, val, *_ in gen1['done']:
    per_q[q].add(field.split('->')[0])
for q in ('1311', '1312', '77734', '255118', '808246'):
    per_q[q] |= set(PRE) | set(POST) | {'Title'}
D = [{'action': 'client_packet', 'label': 'CONTROL: query a quest id that does not exist', 'actor': 'ally', 'opcode': 92, 'fields': [{'u32': 99999999}], 'consumed': False},
     {'action': 'assert', 'label': 'CONTROL: no quest query response for an unknown quest', 'actor': 'ally', 'metric': 'server_packets', 'opcode': 93, 'row': 99999999, 'equals': 0, 'within_ms': 1500}]
nas = 0
for q in sorted(per_q, key=int):
    c = QC[q]
    D.append({'action': 'client_packet', 'label': f'query quest {q}', 'actor': 'ally', 'opcode': 92, 'fields': [{'u32': int(q)}], 'consumed': False})
    D.append({'action': 'assert', 'label': f'quest {q} answered', 'actor': 'ally', 'metric': 'server_packets', 'opcode': 93, 'row': int(q), 'min': 1, 'within_ms': 3000})
    for f in sorted(per_q[q]):
        if f in PRE:
            v = int(n(c[f])) & 0xFFFFFFFF
            if f == 'Flags':
                v &= 0xFFFF
            if f == 'NextQuestInChain' and str(v) not in qt and q not in ('1311',):
                continue
            D.append({'action': 'assert', 'label': f'quest {q} {f} = live {v} (questcache row {c["_row"]})', 'actor': 'ally', 'metric': 'server_packet_u32',
                      'opcode': 93, 'row': int(q), 'index': PRE[f], 'equals': v})
            nas += 1
        elif f in POST:
            v = int(n(c[f])) & 0xFFFFFFFF
            D.append({'action': 'assert', 'label': f'quest {q} {f} = live {v} (questcache row {c["_row"]})', 'actor': 'ally', 'metric': 'server_packet_u32',
                      'opcode': 93, 'row': int(q), 'offset': 260, 'skip_strings': 5, 'index': POST[f], 'equals': v})
            nas += 1
        elif f in TEXTF:
            fr = frag(c[f])
            if fr and fr != '(NULL)':
                D.append({'action': 'assert', 'label': f'quest {q} {f} carries the live wording (questcache row {c["_row"]})', 'actor': 'ally',
                          'metric': 'server_packet_contains', 'opcode': 93, 'row': int(q), 'text': fr, 'equals': 1})
                nas += 1
write('bb-P19-Q23-quest-fields-match-cache', 'Bronzebeard P19.Q2/Q3: level 21-60 zone quests send what live Bronzebeard sent',
      ['Data check against drift. For every level 21-60 zone quest that P19.Q2/Q3 changed (285) and the 5 it restored, a native',
       'CMSG_QUEST_QUERY must answer with the live Bronzebeard value of each changed field (questcache.tsv.gz, row per assert):',
       'numbers before the strings by word index, objectives after the five strings (offset 260, skip_strings 5), text by its',
       'longest $-free fragment. Flags compare the 16 bits the client is sent. CONTROL: an unknown id gets no response.'], D, 600000)
print('data asserts', nas)
