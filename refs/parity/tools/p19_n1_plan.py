#!/usr/bin/env python3
"""P19.N1 planner: Questie points without a spawn within 50 yd -> spawn candidates with a Z hint.

Reads refs/parity/P19-creatures.tsv (kind no_spawn_50yd; coordinates already converted by parity.py from Questie map
percent with the client's WorldMapArea / Questie uiMap bounds), decides per NPC, clusters repeat sightings, and takes a
Z hint from the nearest existing spawn (creature or gameobject) within 40 yd. Writes plan.json.
"""
import csv
import json
import math
import re
import struct
import subprocess
import sys

TSV = '/mnt/e/Bronzebeard/repo/refs/parity/P19-creatures.tsv'
OUT = sys.argv[1]
MYSQL = ['bash', '-c', 'source /mnt/e/Bronzebeard/repo/server/scripts/common.sh; bb_mysql bb_world --raw -e "$1"', 'sql']  # SELECT only


def sql(q):
    r = subprocess.run(MYSQL + [q], capture_output=True, text=True, check=True)
    return [l.split('\t') for l in r.stdout.splitlines() if l]


SPAWN = {75118, 161792, 161783, 254000, 161809}  # add spawns
MOVE = set()  # 1519, 6780, 162877: kept, see P19-N16-done.tsv
rows = []
with open(TSV, encoding='utf-8', newline='') as fh:
    for r in csv.DictReader(fh, delimiter='\t', quoting=csv.QUOTE_NONE):
        if r['kind'] != 'no_spawn_50yd':
            continue
        m = re.match(r'map (\d+) \((-?[\d.]+),(-?[\d.]+)\)', r['cache_value'])
        z = re.search(r'zone (\d+)', r['field']).group(1)
        rows.append(dict(entry=int(r['id']), name=r['name'], map=int(m.group(1)), x=float(m.group(2)), y=float(m.group(3)),
                         qzone=int(z), source_row=r['source_row'], nearest=r['db_value']))
assert len(rows) == 102, len(rows)

# Client QuestSuperTrack.dbc (quest -> SuperTrack node ids, fields 2..82) and SuperTrack.dbc (id, map, x, y, z).
DBC = '/home/bronzebeard/bb-runtime/run/data/dbc/'


def dbc(name):
    b = open(DBC + name, 'rb').read()
    _, n, f, rs, _ = struct.unpack_from('<4s4I', b, 0)
    return [(struct.unpack_from(f'<{f}I', b, 20 + i * rs), struct.unpack_from(f'<{f}f', b, 20 + i * rs)) for i in range(n)]


QST = {}
for ints, _ in dbc('QuestSuperTrack.dbc'):
    QST.setdefault(ints[1], []).extend(v for v in ints[2:83] if v)
ST = {ints[0]: (ints[1], fl[2], fl[3], fl[4]) for ints, fl in dbc('SuperTrack.dbc')}
# quests each NPC starts/ends per Questie (AscensionNpcDB.lua fields 10/11): the book's 1903520, Efry Cogspark's 254005
NPC_QUESTS = {75118: (1903520,), 254000: (254000, 254001, 254002, 254005)}

plan = []
for e in sorted({r['entry'] for r in rows}):
    pts = [r for r in rows if r['entry'] == e]
    if e not in SPAWN | MOVE:
        continue
    clusters = []
    for p in pts:  # repeat sightings of one creature: merge points within 5 yd
        for c in clusters:
            if c['map'] == p['map'] and math.hypot(c['x'] - p['x'], c['y'] - p['y']) <= 5:
                c['members'].append(p)
                break
        else:
            clusters.append(dict(p, members=[p]))
    for c in clusters:
        n = len(c['members'])
        c['x'] = round(sum(m['x'] for m in c['members']) / n, 1)
        c['y'] = round(sum(m['y'] for m in c['members']) / n, 1)
        c['points'] = n
        del c['members']
        near = sql(f"select 'c',id,round(position_z,2),round(sqrt(pow(position_x-({c['x']}),2)+pow(position_y-({c['y']}),2)),1) d from creature "
                   f"where map={c['map']} and position_x between {c['x']}-40 and {c['x']}+40 and position_y between {c['y']}-40 and {c['y']}+40 "
                   f"union all select 'g',id,round(position_z,2),round(sqrt(pow(position_x-({c['x']}),2)+pow(position_y-({c['y']}),2)),1) from gameobject "
                   f"where map={c['map']} and position_x between {c['x']}-40 and {c['x']}+40 and position_y between {c['y']}-40 and {c['y']}+40 order by 4 limit 5")
        c['hints'] = [dict(kind=k, entry=int(i), z=float(z), d=float(d)) for k, i, z, d in near]
        c['action'] = 'move' if e in MOVE else 'spawn'
        # the client's own quest marker for this NPC's quest (QuestSuperTrack -> SuperTrack), when one stands within 10 yd
        best = None
        for q in NPC_QUESTS.get(e, ()):
            for node in QST.get(q, ()):
                m, x, y, z = ST[node]
                d = math.hypot(x - c['x'], y - c['y'])
                if m == c['map'] and d <= 10 and (best is None or d < best['d']):
                    best = dict(quest=q, node=node, x=round(x, 2), y=round(y, 2), z=round(z, 2), d=round(d, 1))
        c['supertrack'] = best
        plan.append(c)
json.dump(plan, open(OUT, 'w'), indent=1)
for c in plan:
    h = c['hints'][0] if c['hints'] else None
    print(c['entry'], c['map'], c['x'], c['y'], 'pts', c['points'], 'hint', (h['z'], h['d'], h['kind'], h['entry']) if h else None, 'ST', c['supertrack'])
print(len(plan), 'spawns/moves;', sum(1 for c in plan if not c['hints']), 'without hint')
