#!/usr/bin/env python3
"""P19.G1/G3 scenarios.

  p19_g13_scenarios.py data   <scenario dir>   data check: CMSG_GAMEOBJECT_QUERY for every template this batch adds or
                                               changes; the response must equal the live Bronzebeard gameobject cache
  p19_g13_scenarios.py probe  <scenario file>  exploratory ground probe under the planned Questie spawn points
Reads $P19G13_OUT/plan.json (p19_g13_gen.py) and the same DB export the generator read.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p19_g13_common as C  # noqa: E402

OUT = os.environ.get('P19G13_OUT', C.WORK + '/gen')
P = json.load(open(OUT + '/plan.json'))
GC = C.gocache()
gt = {r['entry']: r for r in C.rd('gameobject_template')}
TEXT = {'name': 'name', 'IconName': 'icon_name', 'castBarCaption': 'cast_bar_caption'}


def final_row(e):
    """The row our DB holds after this batch's SQL."""
    if e in P['new']:
        return {**GC[e], **P['new_ovr'].get(e, {})}
    r = dict(gt[e])
    u = P['upd'].get(e, {})
    r.update(u)
    if 'type' in u:
        r.update({f'Data{i}': GC[e][f'Data{i}'] for i in range(24)})
    return r


def u32(v):
    v = int(C.n(v))
    return v + 2 ** 32 if v < 0 else v


def expect_for(e):
    c, f = GC[e], final_row(e)
    kept = P['kept'].get(e, {})
    exp = {}
    if 'type' not in kept:
        exp['type'] = int(c['type'])
    if 'displayId' not in kept:
        exp['display_id'] = int(c['displayId'])
    for col, key in TEXT.items():
        if col not in kept:
            exp[key] = c[col]
    if 'size' not in kept:
        exp['size'] = float(C.n(c['size']))
    data = {}
    for i in range(24):
        if f'Data{i}' in kept or 'type' in kept:
            continue
        data[str(i)] = u32(c[f'Data{i}'])
    if data:
        exp['data'] = data
    qi = P['qi'].get(e)
    if qi:
        exp['quest_items'] = [int(it) for _, it in qi]
    # sanity: what we expect is what the DB will send
    for col, key in TEXT.items():
        if key in exp and (f[col] or '') != exp[key]:
            raise SystemExit(f'{e} {col}: final {f[col]!r} != cache {exp[key]!r}')
    for i, v in exp.get('data', {}).items():
        if u32(f[f'Data{i}']) != v:
            raise SystemExit(f'{e} Data{i}: final {f["Data" + i]} != cache {v}')
    if 'type' in exp and int(f['type']) != exp['type']:
        raise SystemExit(f'{e} type')
    if 'display_id' in exp and int(f['displayId']) != exp['display_id']:
        raise SystemExit(f'{e} displayId: final {f["displayId"]} != cache {exp["display_id"]}')
    if 'size' in exp and abs(float(f['size']) - exp['size']) > 1e-4 * max(1, exp['size']):
        raise SystemExit(f'{e} size')
    return exp


def data_check(d):
    entries = sorted(set(P['new']) | set(P['upd']), key=int)
    chunks = [entries[i:i + 400] for i in range(0, len(entries), 400)]
    names = []
    for n, chunk in enumerate(chunks, 1):
        steps = [{'action': 'wait', 'ms': 1000}]
        for e in chunk:
            steps.append({'action': 'client_packet', 'label': f'CMSG_GAMEOBJECT_QUERY {e}', 'actor': 'p', 'opcode': 94,
                          'fields': [{'u32': int(e)}, {'u64': 0}], 'consumed': False})
        for e in chunk:
            what = 'new template' if e in P['new'] else 'fixed fields'
            steps.append({'action': 'assert', 'label': f"{e} {GC[e]['name']} ({what}) matches the Bronzebeard gameobject cache row {GC[e]['_row']}",
                          'actor': 'p', 'metric': 'gameobject_query_mismatches', 'entry': int(e), 'expect': expect_for(e),
                          'equals': 0, 'within_ms': 5000})
        name = f'bb-P19-G13-gameobject-query-matches-cache-{n}.json'
        sc = {'schema': 1,
              'name': f'Bronzebeard P19.G1/G3 data check {n}/{len(chunks)}: gameobject query responses equal the live Bronzebeard cache',
              'contract': [
                  'Drift guard for refs/parity/P19-gameobjects.tsv kinds missing (G1) and differs (G3). For every gameobject template',
                  'rev_20261117_13_bb_p19_g13_01 adds or _03/_04 change, the client sends CMSG_GAMEOBJECT_QUERY and the',
                  'SMSG_GAMEOBJECT_QUERY_RESPONSE must equal the warcraft-reborn gameobject cache row: type, display, name, icon,',
                  'cast-bar caption, size and Data0-23 (quest items where the cache lists any). Fields this batch deliberately',
                  'keeps (status kept in refs/parity/P19-G13-done.tsv: scripted type changes, locks/loot/quests we lack) are left',
                  'out. A new template that is missing makes the server answer "no such entry", and the case fails (-1).'],
              'timeout_ms': 600000, 'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}], 'steps': steps}
        head = json.dumps({k: v for k, v in sc.items() if k != 'steps'}, indent=1)[:-2]  # one step per line keeps the file small
        body = ',\n  '.join(json.dumps(s, ensure_ascii=False) for s in sc['steps'])
        open(os.path.join(d, name), 'w', encoding='utf-8').write(head + ',\n "steps": [\n  ' + body + '\n ]\n}\n')
        json.load(open(os.path.join(d, name), encoding='utf-8'))
        names.append(name)
    print(len(entries), 'entries in', len(chunks), 'scenarios:', ' '.join(n[:-5] for n in names))


def probe(path):
    pts = [p for p in P['questie_plan'] if p['nearest'] > 50]
    sp = {}
    for r in C.rd('gameobject'):
        if r['id'] in ('244620', '2300580'):
            sp.setdefault(r['id'], []).append((float(r['position_x']), float(r['position_y']), float(r['position_z'])))
    steps = [{'action': 'wait', 'ms': 1000}]
    for k, p in enumerate(pts):
        hz = min(sp[p['near_entry']], key=lambda s: (s[0] - p['x']) ** 2 + (s[1] - p['y']) ** 2)[2]
        for off in (80, 30, 10):
            steps.append({'action': 'assert', 'label': f"probe {k} {p['entry']} {p['map']} {p['x']} {p['y']} hint {hz} off {off}",
                          'actor': 'p', 'metric': 'point_ground_gap', 'map': p['map'], 'x': p['x'], 'y': p['y'],
                          'z': round(hz + off, 2), 'min': -100000, 'max': 100000})
    sc = {'schema': 1, 'name': 'P19 G13 ground probe (exploratory)', 'contract': ['Reads the ground under planned spawns.'],
          'timeout_ms': 120000, 'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 10}], 'steps': steps}
    json.dump(sc, open(path, 'w'), indent=1)
    print(len(pts), 'points')


def candidates():
    """Print the objects the in-game scenario can use (selection aid; the scenario names its picks)."""
    import collections
    loot = collections.defaultdict(list)
    for r in C.rd('gameobject_loot_template'):
        loot[r['Entry']].append(r)
    qt = {r['ID']: r for r in C.rd('quest_template')}
    for e in P['new']:
        c = GC[e]
        if c['type'] == '3' and c['Data1'] in P['loot']:
            print('new chest exiles loot', e, c['name'], c['Data1'], c['Data0'])
        if c['type'] == '3' and 'reuses' in P['loot_note'].get(e, ''):
            print('new chest reused loot', e, c['name'], c['Data1'], [(x['Item'], x['Chance'], x['QuestRequired']) for x in loot[c['Data1']]][:5])
    for e, u in P['upd'].items():
        t = gt[e]['type']
        if t == '0' and 'Data1' in u:
            print('door lock', e, gt[e]['name'], gt[e]['Data1'], '->', u['Data1'])
        if t == '1' and 'Data2' in u:
            print('button autoclose', e, gt[e]['name'], gt[e]['Data2'], '->', u['Data2'])
        if t == '3' and 'Data8' in u:
            q = u['Data8']
            print('chest quest', e, gt[e]['name'], q, qt.get(q, {}).get('LogTitle'), [(x['Item'], x['QuestRequired']) for x in loot[gt[e]['Data1']]][:4])
        if t == '10' and 'Data1' in u:
            q = u['Data1']
            r = qt.get(q, {})
            print('goober quest', e, gt[e]['name'], gt[e]['Data1'], '->', q, r.get('LogTitle'),
                  [r.get(f'RequiredNpcOrGo{k}') for k in range(1, 5)])
        if 'type' in u:
            print('type change', e, gt[e]['name'], t, '->', u['type'])


def A(label, metric, equals=None, within=None, **kw):
    s = {'action': 'assert', 'label': label, 'actor': kw.pop('actor', 'p'), 'metric': metric}
    s.update(kw)
    if equals is not None:
        s['equals'] = equals
    if within:
        s['within_ms'] = within
    return s


def game(path):
    """In-game proof of representative G1/G3 fixes (picks from `cand`; every pick is named in its label)."""
    steps = [{'action': 'wait', 'ms': 1000}]
    # --- G1 new chests: loot from a source opens and loots
    for e, item, src in (('680001', 650025, 'exiles loot 680001'), ('99009', 705589, 'exiles loot 99009'),
                         ('90647', 694545, 'exiles loot 90647'), ('395743', 1303714, 'reuses our loot id 395743')):
        n = GC[e]['name']
        steps += [{'action': 'summon_gameobject', 'actor': 'p', 'entry': int(e), 'distance': 3},
                  {'action': 'wait', 'label': f'let {n} become ready', 'ms': 1000},
                  {'action': 'loot_gameobject', 'actor': 'p', 'entry': int(e)},
                  A(f'new chest {e} {n} ({src}) holds item {item}', 'loot_entry', item, item=item),
                  {'action': 'loot_slot', 'actor': 'p', 'item': item},
                  A(f'item {item} from {n} reached the bags', 'item_count', 1, 2000, item=item),
                  {'action': 'close_loot', 'actor': 'p'}]
    # --- G1 new door: usable, opens
    steps += [{'action': 'summon_gameobject', 'actor': 'p', 'entry': 176903, 'distance': 4}, {'action': 'wait', 'label': 'let it become ready', 'ms': 1500},
              A('new door 176903 Conservatory Door spawns closed', 'nearby_gameobject_state', 1, 2000, entry=176903),
              {'action': 'use_gameobject', 'actor': 'p', 'entry': 176903},
              A('new door 176903 opens on use', 'nearby_gameobject_state', 0, 2000, entry=176903)]
    # --- G3 door whose lock the live row does not have (Data1 1159 -> 0): opens on use
    steps += [{'action': 'summon_gameobject', 'actor': 'p', 'entry': 174626, 'distance': 5}, {'action': 'wait', 'label': 'let it become ready', 'ms': 1500},
              A('changed door 174626 Scholomance Door (live: no lock) spawns closed', 'nearby_gameobject_state', 1, 2000, entry=174626),
              {'action': 'use_gameobject', 'actor': 'p', 'entry': 174626},
              A('changed door 174626 opens on use', 'nearby_gameobject_state', 0, 2000, entry=174626)]
    # --- G3 button: live auto-close 10 s (Data2 0 -> 10000) - the lever resets by itself now
    steps += [{'action': 'summon_gameobject', 'actor': 'p', 'entry': 18900, 'distance': 6}, {'action': 'wait', 'label': 'let it become ready', 'ms': 1500},
              A('changed lever 18900 starts ready', 'nearby_gameobject_state', 1, 2000, entry=18900),
              {'action': 'use_gameobject', 'actor': 'p', 'entry': 18900},
              A('lever 18900 is pulled on use', 'nearby_gameobject_state', 0, 2000, entry=18900),
              A('lever 18900 resets after its live 10 s auto-close', 'nearby_gameobject_state', 1, 15000, entry=18900)]
    # --- G3 spell focus: the live linked trap 2061 (Data2 0 -> 2061) appears with the campfire
    steps += [{'action': 'summon_gameobject', 'actor': 'p', 'entry': 1798, 'distance': 8},
              A('changed campfire 1798 spawns its live linked fire trap 2061', 'nearby_gameobject_count', 1, 3000, entry=2061)]
    # --- G3 quest object: Cache of Explosives 2704 only for quest 633 (Data1 -1 -> 633), and its use credits 633
    steps += [{'action': 'summon_gameobject', 'actor': 'p', 'entry': 2704, 'distance': 3}, {'action': 'wait', 'label': 'let it become ready', 'ms': 1500},
              A('2704 is not quest-active for a player without The Thandol Span 633', 'nearby_gameobject_quest_active', 0, 2000,
                entry=2704),
              {'action': 'prepare_quest', 'actor': 'p', 'quest': 633, 'complete': False},
              A('2704 is quest-active once 633 is in the log', 'nearby_gameobject_quest_active', 1, 2000, entry=2704),
              {'action': 'use_gameobject', 'actor': 'p', 'entry': 2704},
              A('using 2704 credits objective 1 of 633 (RequiredNpcOrGo1 = -2704)', 'quest_objective_count', 1, 3000, quest=633,
                index=0)]
    # --- G1 Questie spawns (Dun Morogh Tree 244620) stand on the ground
    for s in P.get('spawns', []):
        steps.append(A(f"Dun Morogh Tree spawn {s['guid']} (Questie point {s['px']},{s['py']}) stands on the ground",
                       'spawn_ground_gap', None, guid=s['guid'], spawn_type='gameobject', min=-0.5, max=0.5))
    # --- G3 type change: Transpolyporter DRBB 143230 is a spell focus with linked trap 143231 (last: the trap teleports)
    steps += [{'action': 'summon_gameobject', 'actor': 'p', 'entry': 143230, 'distance': 12},
              A('143230 (now spell focus, live) spawns its linked trap 143231', 'nearby_gameobject_count', 1, 3000, entry=143231)]
    sc = {'schema': 1, 'name': 'Bronzebeard P19.G1/G3: new and changed gameobjects work in game',
          'contract': [
              'P19.G1 adds 732 gameobject templates from the live Bronzebeard gameobject cache and P19.G3 sets 3,126 drifted',
              'templates to it. Representative objects, summoned owned by the player: new chests open and give the loot of',
              'their source (exiles export / reused loot id), a new door opens, a changed door without its lock (live)',
              'still opens on use, a changed lever resets after the live 10 s auto-close, a campfire spawns its live',
              'linked fire trap, the Cache of Explosives is quest-active only with The Thandol Span and its use credits it,',
              'the type-changed Transpolyporter spawns its linked trap, and the Questie Dun Morogh Tree spawns stand on the',
              'ground. Chest lock/key/skill checks are not exercised (loot_gameobject).'],
          'timeout_ms': 180000, 'location': {'map': 0, 'x': -9465, 'y': 64, 'z': 56, 'o': 0},
          'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 30}], 'steps': steps}
    json.dump(sc, open(path, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    print(len(steps), 'steps')


if __name__ == '__main__':
    {'data': data_check, 'probe': probe, 'game': game, 'cand': lambda _: candidates()}[sys.argv[1]](sys.argv[2])
