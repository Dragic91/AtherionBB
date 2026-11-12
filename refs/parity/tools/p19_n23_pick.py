#!/usr/bin/env python3
"""Pick health samples (normal / elite / rare / boss) among the creatures whose HealthModifier N3 changes, and print the
expected health before and after. Usage: pick.py <db dir> <classlevelstats.tsv> <boss_flex.txt> <plan.tsv>"""
import collections
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from p19_n23_health import create_health, multiplier, scaled  # noqa: E402

csv.field_size_limit(1 << 30)
DB, CLS, FLEX, PLAN = sys.argv[1:5]


def rdb(name, key=None):
    with open(os.path.join(DB, name + ".tsv"), encoding="utf-8", errors="replace") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        rows = [dict(zip(hdr, p)) for p in (ln.rstrip("\n").split("\t") for ln in fh) if len(p) == len(hdr)]
    return {r[key]: r for r in rows} if key else rows


ct = rdb("creature_template", "entry")
cls = {(int(r["level"]), int(r["class"])): r for r in csv.DictReader(open(CLS), delimiter="\t")}
flex = {ln.strip() for ln in open(FLEX) if ln.strip().isdigit()}
event = {r["guid"] for r in rdb("game_event_creature")}
spawns = collections.defaultdict(list)
for r in rdb("creature"):
    if r["guid"] not in event and r["phaseMask"] == "1":
        spawns[r["id"]].append(r)
DUNGEON_MAPS = {33, 34, 36, 43, 47, 48, 70, 90, 109, 129, 189, 209, 229, 230, 289, 329, 349, 389, 429}
plan = [p for p in csv.DictReader(open(PLAN, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE)]
hm = {p["entry"]: p for p in plan if p["field"] == "HealthModifier" and p["status"] == "fix"}
rankfix = {p["entry"]: p for p in plan if p["field"] == "rank" and p["status"] == "fix"}


def expect(e, mod, mapid):
    d = ct[e]
    lv = int(d["minlevel"])
    base = int(cls[(lv, int(d["unit_class"] or 1))]["basehp" + str(min(2, int(d["exp"])))])
    m = multiplier(mapid, lv, DUNGEON_MAPS)
    return scaled(create_health(base, float(mod)), m), base, m


for e, mapid in (("14323", 429), ("11517", 389)):
    print("calibration", e, ct[e]["name"], expect(e, ct[e]["HealthModifier"], mapid))

out = collections.defaultdict(list)
for e, p in hm.items():
    d = ct[e]
    if d["minlevel"] != d["maxlevel"] or e in flex or d["ScriptName"] or int(d["flags_extra"] or 0) & 0x80 or d["type"] in ("8", "10", "11"):
        continue
    for s in spawns.get(e, []):
        mapid = int(s["map"])
        if multiplier(mapid, int(d["minlevel"]), DUNGEON_MAPS) is None:
            continue
        new, base, m = expect(e, p["new"], mapid)
        old, _, _ = expect(e, p["old"], mapid)
        if abs(new - old) < 3:
            continue
        rk = d["rank"] if e not in rankfix else rankfix[e]["new"]
        kind = {"0": "normal", "1": "elite", "2": "rare elite", "3": "boss", "4": "rare"}[rk]
        ctx = "world" if mapid in (0, 1) else "map"
        out[(kind, ctx)].append((e, d["name"], d["minlevel"], mapid, s["guid"], s["position_x"], s["position_y"], s["position_z"],
                                 p["old"], p["new"], old, new, d["AIName"], len(spawns[e])))
        break
for k in sorted(out):
    print("==", k, len(out[k]))
    for row in sorted(out[k], key=lambda r: -len(r[1]))[:8]:
        print("  ", row)
