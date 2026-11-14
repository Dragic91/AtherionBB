#!/usr/bin/env python3
"""P19.I2: scenarios (other than this batch's) that name an item the batch changed, plus the scenarios of the
systems whose item tables decided obtainability (Bloodforged, Worldforged, Ethereal Bazaar, vanity/shop, Crow's
Cache, High Risk, challenges, caches). Prints the names a Bronzebeard realm can run (p19_i1q7_bbscope.py rule).
usage: p19_i2_touch.py <work dir> <scenario dir> [i2|i2b]"""
import csv
import json
import os
import re
import sys

WORK, SC = sys.argv[1], sys.argv[2]
items = {int(r["id"]) for r in csv.DictReader(open(f"{WORK}/{sys.argv[3] if len(sys.argv) > 3 else 'i2'}-done.tsv", encoding="utf-8"), delimiter="\t",
                                                quoting=csv.QUOTE_NONE) if r["status"] in ("fixed", "fixed (part open)")}
ITEM_KEYS = {"item", "items", "target_item", "item_guid", "base_item", "reward_item"}
SYSTEMS = re.compile(r"bloodforg|worldforged|bazaar|vanity|shop|crow|high-risk|highrisk|hr-|challenge|(?<!matches-)cache|callboard|"
                     r"prestig|fel-commutation|bb-P20|bb-G01|bb-B04|bb-C02|bb-E04", re.I)
BB_CLASSES = {1, 2, 3, 4, 5, 7, 8, 9, 11}


def walk(o, hits):
    if isinstance(o, dict):
        for k, v in o.items():
            for x in (v if isinstance(v, list) else [v]):
                if isinstance(x, int) and k in ITEM_KEYS and x in items:
                    hits.add(x)
            walk(v, hits)
    elif isinstance(o, list):
        for x in o:
            walk(x, hits)


named, system, drop = {}, [], []
for f in sorted(os.listdir(SC)):
    if not f.endswith(".json") or f.startswith("bb-P19-I2-"):
        continue
    try:
        d = json.load(open(os.path.join(SC, f), encoding="utf-8"))
    except Exception:
        continue
    hits = set()
    walk(d, hits)
    nm = f[:-5]
    if not hits and not SYSTEMS.search(nm):
        continue
    if not all(int(p.get("class", 1)) in BB_CLASSES and int(p.get("level", 1)) <= 60 for p in d.get("players", [])):
        drop.append(nm)
        continue
    if hits:
        named[nm] = sorted(hits)
    else:
        system.append(nm)
for k, v in named.items():
    print("#", k, v[:8], file=sys.stderr)
print(len(named), "name a changed item;", len(system), "system scenarios;", len(drop), "need a CoA class or level > 60",
      file=sys.stderr)
print(" ".join(list(named) + system))
