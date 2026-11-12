#!/usr/bin/env python3
"""Usage: p19_n1_floors.py <floors.json out> <probe result listings...>
Floors under each probed point from the probe result lines: floor = probe z - gap (positive gaps only are a
GetHeight hit below the probe; a negative gap means no surface within 50 yd below z+2 and the .map terrain was used)."""
import collections
import json
import re
import sys

floors = collections.defaultdict(list)
for f in sys.argv[2:]:
    for line in open(f, encoding='utf-8'):
        m = re.match(r'\d+ passed \| probe \d+ (\d+) (\d+) (-?[\d.]+) (-?[\d.]+) hint (-?[\d.]+) off (-?\d+) \| actual (-?[\d.e+-]+)', line)
        if not m:
            continue
        e, mp, x, y, h, o, gap = m.groups()
        z = float(h) + int(o)
        floors[(int(e), int(mp), float(x), float(y), float(h))].append((int(o), round(z - float(gap), 2), round(float(gap), 2)))
out = {}
for k, v in floors.items():
    print(k, v)
    out[f'{k[0]} {k[1]} {k[2]} {k[3]}'] = v
json.dump(out, open(sys.argv[1], 'w'), indent=1)
