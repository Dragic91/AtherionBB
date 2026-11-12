import sys
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
from p19_q456_common import *
rows, _ = dbc('QuestSuperTrack.dbc')
QST = {str(i[1]): i for i, f in rows}
st, _ = dbc('SuperTrack.dbc')
ST = {i[0]: (i[1], fl[2], fl[3], fl[4]) for i, fl in st}
ct = {r['entry']: r for r in rd('creature_template')}
cr = [(r['id'], int(r['map']), float(r['position_x']), float(r['position_y']), float(r['position_z'])) for r in rd('creature')]
S = json.load(open('/home/bronzebeard/p19q456/before/scope.json'))
qs = sorted(set(q for k, v in S.items() if 'missing' in k or 'giver' in k for q in v), key=int)
for q in qs:
    if q not in QST:
        continue
    i = QST[q]
    nodes = [v for v in i[2:83] if v]
    end = i[82]
    s = f'{q} nodes {len(nodes)} end {end}'
    if end in ST:
        m, x, y, z = ST[end]
        near = sorted((math.hypot(x - a, y - b), e) for e, mm, a, b, c in cr if mm == m and abs(a - x) < 20 and abs(b - y) < 20)[:3]
        s += f' at {m} ({x:.1f},{y:.1f},{z:.1f}) near ' + ', '.join(f'{d:.1f}yd {e} {ct.get(e, {}).get("name")}' for d, e in near)
    print(s)
