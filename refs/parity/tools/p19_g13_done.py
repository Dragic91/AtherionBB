#!/usr/bin/env python3
"""P19.G1/G3 status per row of refs/parity/P19-gameobjects.tsv -> refs/parity/P19-G13-done.tsv.

Rows: G1 kind missing (type != 5) and the Questie rows (missing(questie), no_spawn_50yd); G3 kind differs. Statuses:
fixed, kept (a G3 field deliberately left ours, reason given), explained (no change needed), open (no source / rejected).
Reads $P19G13_OUT/decisions.tsv + plan.json (p19_g13_gen.py, p19_g13_spawns.py) and the DB export.
"""
import csv
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p19_g13_common as C  # noqa: E402

OUT = os.environ.get('P19G13_OUT', C.WORK + '/gen')
P = json.load(open(OUT + '/plan.json'))
rows = list(csv.DictReader(open(OUT + '/decisions.tsv', encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE, escapechar='\\'))
GC = C.gocache()
for r in rows:
    if r['batch'] == 'G1' and r['status'] == 'fixed' and P['new_ovr'].get(r['id']):
        r['fix'] += '; Data1 written 0 (no loot source)'
sp = {}
for r in C.rd('gameobject'):
    sp.setdefault(r['id'], []).append((int(r['map']), float(r['position_x']), float(r['position_y'])))
for s in P['spawns']:
    sp.setdefault(s['entry'], []).append((s['map'], s['x'], s['y']))
QO, QL = C.questie_objects()
ALIAS = {'900001': '2300500', '900002': '2300503', '900003': '2300504', '900004': '2300505', '999007': '2300522',
         '999013': '2300548', '999014': '2300547', '999015': '2300549'}
SIB = {'192380': ['254677', '254678'], '244620': ['244620', '2300580'], '2300553': [str(x) for x in range(2300551, 2300559)]}


def near(ents, m, x, y):
    return min(((math.hypot(x - a, y - b), e) for e in ents for (mm, a, b) in sp.get(e, []) if mm == m), default=(math.inf, None))


base = dict(batch='', id='', kind='', field='', cache_value='', db_value='', status='', fix='', evidence_or_reason='',
            source_file='', source_row='')
for r in C.parity_rows():
    if r['kind'] == 'missing' and r['field'] == 'gameobject_template(questie)':
        e = r['id']
        d = dict(base, batch='G1', **{k: r[k] for k in ('id', 'kind', 'field', 'cache_value', 'db_value', 'source_file', 'source_row')})
        if e in ALIAS:
            a = ALIAS[e]
            ds = [near([a], *w)[0] for (_z, _x, _y, w) in C.questie_points(QO[int(e)]) if w]
            d.update(status='explained', evidence_or_reason=f'Questie-local id: the object is the cached {a} ({GC[a]["name"]}), present and '
                     f'spawned; its Questie point(s) lie {max(ds):.0f} yd or less from a spawn of {a}')
        else:
            d.update(status='open', evidence_or_reason='Questie objective marker / Questie-local id with no row in the gameobject cache '
                     '(no type or display source); not a gameobject our DB can hold')
        rows.append(d)
    if r['kind'] == 'no_spawn_50yd':
        e = r['id']
        m = re.match(r'map (\d+) \((-?[\d.]+),(-?[\d.]+)\)', r['cache_value'])
        mp, x, y = int(m.group(1)), float(m.group(2)), float(m.group(3))
        dist, who = near(SIB[e], mp, x, y)
        new = [s for s in P['spawns'] if s['map'] == mp and math.hypot(s['x'] - x, s['y'] - y) < 1]
        d = dict(base, batch='G1', **{k: r[k] for k in ('id', 'kind', 'field', 'cache_value', 'db_value', 'source_file', 'source_row')})
        if new:
            d.update(status='fixed', fix=f"gameobject guid {new[0]['guid']} (rev_..._05)", evidence_or_reason=f"z {new[0]['z']} from the "
                     'terrain probe; bb-P19-G13-objects-work-in-game spawn_ground_gap')
        elif dist <= 50:
            why = {'192380': 'Questie id 192380 is a CoA doodad gravestone; the points are the Gravestone 254677 spawns',
                   '2300553': 'the Elven Relic of Old has 8 template ids (2300551-2300558); another of them stands here',
                   '244620': 'its quest twin Dun Morogh Tree 2300580 (or another 244620 spawn) stands here'}[e]
            d.update(status='explained', evidence_or_reason=f'{why} ({dist:.1f} yd, entry {who})')
        else:
            d.update(status='open', evidence_or_reason=f'nearest spawn {dist:.0f} yd and no spawn added')
        rows.append(d)
fields = list(base)
with open(C.PARITY + '/P19-G13-done.tsv', 'w', encoding='utf-8', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=fields, delimiter='\t', quoting=csv.QUOTE_NONE, escapechar='\\')
    w.writeheader()
    for r in rows:
        w.writerow({k: str(r.get(k, '')).replace('\t', ' ').replace('\n', ' ') for k in fields})
import collections  # noqa: E402
print(collections.Counter((r['batch'], r['kind'], r['status']) for r in rows).most_common())
