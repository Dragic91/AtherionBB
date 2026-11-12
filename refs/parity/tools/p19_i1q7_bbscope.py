#!/usr/bin/env python3
"""Keep the touched upstream scenarios a Bronzebeard realm can run: the nine stock classes and levels up to 60.
usage: p19_i1q7_bbscope.py <scenario dir> <names...>"""
import json
import sys

BB_CLASSES = {1, 2, 3, 4, 5, 7, 8, 9, 11}  # the nine stock classes; no Death Knight 6, no Hero 10 (A08, D-009)
d, names = sys.argv[1], sys.argv[2:]
keep, drop = [], []
for nm in names:
    s = json.load(open(f"{d}/{nm}.json", encoding="utf-8"))
    pl = s.get("players", [])
    if all(int(p.get("class", 1)) in BB_CLASSES and int(p.get("level", 1)) <= 60 for p in pl):
        keep.append(nm)
    else:
        drop.append(nm)
print(" ".join(keep))
print(len(keep), "kept;", len(drop), "need a CoA class or a level above 60", file=sys.stderr)
