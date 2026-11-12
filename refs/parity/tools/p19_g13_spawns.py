#!/usr/bin/env python3
"""P19.G1 spawns at the Questie-X Bronzebeard object points that have no spawn of the object within 50 yd.

Usage: p19_g13_spawns.py <probe result listing...>   (env as p19_g13_gen.py)
Floor under each point = probe z - point_ground_gap (exploratory probe from p19_g13_scenarios.py probe, read from three
heights above the nearest spawn of the object; the lowest floor reading of the highest probe that found ground is used,
which is the terrain for these open-air points). Writes SQL 05 and adds `spawns` to plan.json.
"""
import collections
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p19_g13_common as C  # noqa: E402

OUT = os.environ.get('P19G13_OUT', C.WORK + '/gen')
P = json.load(open(OUT + '/plan.json'))
GUID0, GUID1 = 12250001, 12259999  # refs/parity/GUID-RANGES.md, P19.G1/G2 block, this batch's part
floors = collections.defaultdict(list)
for f in sys.argv[1:]:
    for line in open(f, encoding='utf-8'):
        m = re.search(r'probe (\d+) (\d+) (\d+) (-?[\d.]+) (-?[\d.]+) hint (-?[\d.]+) off (-?\d+)\D.*?actual (-?[\d.e+-]+)', line)
        if m:
            k, e, mp, x, y, h, o, gap = m.groups()
            floors[int(k)].append((int(o), float(h) + int(o) - float(gap), float(gap)))
near = collections.defaultdict(list)
for r in C.rd('gameobject'):
    if r['id'] in ('244620', '2300580'):
        near[r['id']].append(r)
pts = [p for p in P['questie_plan'] if p['nearest'] > 50]
spawns = []
for k, p in enumerate(pts):
    rd = sorted(floors.get(k, []), reverse=True)
    good = [z for o, z, g in rd if g >= 0]
    if not good:
        print('no ground for', k, p)
        continue
    zs = [round(z, 2) for z in good]
    if max(zs) - min(zs) > 1.0:
        print('ambiguous floor', k, zs)
        continue
    z = round(zs[0], 2)
    ref = min(near[p['near_entry']], key=lambda r: (float(r['position_x']) - p['x']) ** 2 + (float(r['position_y']) - p['y']) ** 2)
    spawns.append(dict(guid=GUID0 + len(spawns), entry='244620', map=p['map'], x=p['x'], y=p['y'], z=z, px=p['px'], py=p['py'],
                       src=p['src'], nearest=p['nearest'], ref_guid=ref['guid'], spawntimesecs=ref['spawntimesecs'],
                       animprogress=ref['animprogress'], state=ref['state'], floors=zs))
assert all(GUID0 <= s['guid'] <= GUID1 for s in spawns)
P['spawns'] = spawns
json.dump(P, open(OUT + '/plan.json', 'w'), indent=0)
path = f"{OUT}/sql/rev_20261117_13_bb_p19_g13_05_g1_questie_spawns.sql"
with open(path, 'w', encoding='utf-8', newline='\n') as fh:
    fh.write('-- P19.G1: Dun Morogh Tree 244620 spawns at the Questie-X Bronzebeard points with no spawn of it (or of its quest\n'
             '-- twin 2300580) within 50 yd. Fixes refs/parity/P19-gameobjects.tsv kind no_spawn_50yd, id 244620 (zone 1).\n'
             '-- Position: the Questie map percent converted with the same bounds as parity.py (Questie uiMap / client\n'
             '-- WorldMapArea.dbc); Z: the terrain under the point (exploratory point_ground_gap probe); orientation 0 (no\n'
             '-- source); respawn time, anim progress and state of the nearest existing 244620 spawn (named per row).\n'
             f'-- GUIDs {GUID0}-{GUID1} (refs/parity/GUID-RANGES.md). Idempotent: DELETE the range + INSERT.\n'
             f'DELETE FROM `gameobject` WHERE `guid` BETWEEN {GUID0} AND {GUID1};\n')
    for s in spawns:
        fh.write('INSERT INTO `gameobject` (`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnMask`, `phaseMask`, `position_x`, `position_y`, '
                 '`position_z`, `orientation`, `rotation0`, `rotation1`, `rotation2`, `rotation3`, `spawntimesecs`, `animprogress`, '
                 '`state`, `ScriptName`, `VerifiedBuild`, `Comment`) VALUES '
                 f"({s['guid']}, {s['entry']}, {s['map']}, 0, 0, 1, 1, {s['x']}, {s['y']}, {s['z']}, 0, 0, 0, 0, 1, {s['spawntimesecs']}, "
                 f"{s['animprogress']}, {s['state']}, '', 12340, 'P19.G1 Questie point {s['px']},{s['py']} "
                 f"({C.SRC_QO}); nearest spawn was {s['nearest']} yd; spawn values of guid {s['ref_guid']}');\n")
print(len(spawns), 'spawns of', len(pts), 'points ->', path)
