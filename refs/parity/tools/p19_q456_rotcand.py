import sys
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
from p19_q456_common import *
qt = {r['ID']: r for r in rd('quest_template')}
rot = {r['QuestId']: r['ZoneId'] for r in rd('hero_call_board_rotation')}
st = collections.defaultdict(set)
for r in rd('gameobject_queststarter'):
    st[r['quest']].add(r['id'])
QC = qcache()
wma, _ = dbc('WorldMapArea.dbc')
ZR = [(i[1], i[2], fl[4], fl[5], fl[6], fl[7]) for i, fl in wma if i[2] and i[1] in (0, 1)]
AT, ats = dbc('AreaTable.dbc')
AN = {i[0]: dbcstr(ats, i[11]) for i, f in AT}


def zone_of(m, x, y):
    best = None
    for mm, a, left, right, top, bottom in ZR:
        if mm == m and min(top, bottom) <= x <= max(top, bottom) and min(left, right) <= y <= max(left, right):
            size = abs(top - bottom) * abs(left - right)
            if best is None or size < best[0]:
                best = (size, a)
    return best[1] if best else 0


cand = [q for q, r in qt.items() if '402000' in st[q] and n(r['QuestSortID']) == '-380' and q not in rot]
need = set()
for q in cand:
    for i in range(1, 5):
        need.add(n(qt[q][f'RequiredNpcOrGo{i}']))
sp = collections.defaultdict(collections.Counter)
for r in rd('creature'):
    if r['id'] in need:
        m = int(r['map'])
        sp[r['id']][(m, zone_of(m, float(r['position_x']), float(r['position_y'])) if m in (0, 1) else 0)] += 1
ct = {r['entry']: r for r in rd('creature_template')}
gt = {r['entry']: r for r in rd('gameobject_template')}
byloot_c = collections.defaultdict(set)
for e, r in ct.items():
    if r.get('lootid', '0') not in ('0', ''):
        byloot_c[r['lootid']].add(e)
byloot_g = collections.defaultdict(set)
for e, r in gt.items():
    if r['type'] in ('3', '25') and r['Data1'] not in ('0', ''):
        byloot_g[r['Data1']].add(e)
src_c = collections.defaultdict(set)
for r in rd('creature_loot_template'):
    for e in byloot_c.get(r['Entry'], ()):
        src_c[r['Item']].add(e)
src_g = collections.defaultdict(set)
for r in rd('gameobject_loot_template'):
    for e in byloot_g.get(r['Entry'], ()):
        src_g[r['Item']].add(e)
items = set(n(qt[q][f'RequiredItemId{i}']) for q in cand for i in range(1, 7)) - {'0'}
needc = set(e for i in items for e in src_c.get(i, ()))
needg = set(e for i in items for e in src_g.get(i, ()))
spc = collections.defaultdict(collections.Counter)
for r in rd('creature'):
    if r['id'] in needc and r['map'] in ('0', '1'):
        spc[r['id']][(int(r['map']), zone_of(int(r['map']), float(r['position_x']), float(r['position_y'])))] += 1
spg = collections.defaultdict(collections.Counter)
for r in rd('gameobject'):
    if r['id'] in needg and r['map'] in ('0', '1'):
        spg[r['id']][(int(r['map']), zone_of(int(r['map']), float(r['position_x']), float(r['position_y'])))] += 1
qrows, _ = dbc('QuestSuperTrack.dbc')
QST = {str(i[1]): i for i, f in qrows}
strows, _ = dbc('SuperTrack.dbc')
STK = {i[0]: (i[1], fl[2], fl[3]) for i, fl in strows}
for q in sorted(cand, key=int):
    if q in QST:
        z = collections.Counter()
        for v in QST[q][2:82]:
            if v and v in STK:
                m, x, y = STK[v]
                z[(m, zone_of(m, x, y) if m in (0, 1) else 0)] += 1
        print('QSTNODE', q, qt[q]['MinLevel'], qt[q]['LogTitle'][:45], [(f'{m}/{a} {AN.get(a, "")}', c) for (m, a), c in z.most_common(3)])
for q in sorted(cand, key=int):
    r = qt[q]
    z = collections.Counter()
    for i in range(1, 7):
        it = n(r[f'RequiredItemId{i}'])
        for e in src_c.get(it, ()):
            z.update(spc.get(e, {}))
        for e in src_g.get(it, ()):
            z.update(spg.get(e, {}))
    if z:
        top = z.most_common(2)
        print('ITEMSRC', q, r['LogTitle'][:45], [(f'{m}/{a} {AN.get(a, "")}', c) for (m, a), c in top], sum(z.values()))
for q in sorted(cand, key=int):
    r = qt[q]
    z = collections.Counter()
    for i in range(1, 5):
        e = n(r[f'RequiredNpcOrGo{i}'])
        z.update(sp.get(e, {}))
    top = z.most_common(2)
    print(q, r['MinLevel'], r['LogTitle'][:45], 'cache' if q in QC else 'nocache', [(f'{m}/{a} {AN.get(a, "")}', c) for (m, a), c in top], sum(z.values()))
