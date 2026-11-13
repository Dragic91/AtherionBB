#!/usr/bin/env python3
"""P19.M1 research: what the sources hold for the maps with Bronzebeard content and no spawns (Kaldros 884/891,
Twin Peaks 726, Temple of Kotmogu 998, Karazhan Crypts 1807). Read-only; prints the evidence used by the batch.

usage (WSL): python3 -I p19_m1_research.py > docs/evidence/P19-M1-research.txt
Reads: the server DataDir DBCs and mmaps (the Ascension client set), the warcraft-reborn caches
(hertigservices/ascension-data by-mode), the db.exil.es export (hertigservices/exiles-db-export, CoA, secondary).
"""
import collections
import csv
import glob
import gzip
import io
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p19_i1q7_dbc as D  # noqa: E402

REFS = "/mnt/e/Bronzebeard/refs-data"
CACHE = f"{REFS}/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn"
EXILES = f"{REFS}/hertigservices__exiles-db-export/tables/tables"
MMAPS = "/home/bronzebeard/bb-runtime/run/data/mmaps"
MAPS = (726, 884, 891, 998, 1792, 1807)
ROT = 4266.67      # 8 grid tiles: map 891 = map 884 turned by 90 degrees (proved below)
csv.field_size_limit(10 ** 9)


def tsv(name):
    with gzip.open(f"{CACHE}/{name}", "rt", encoding="utf-8", newline="") as fh:
        yield from csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE)


def exiles(name):
    with gzip.open(f"{EXILES}/{name}", "rt", encoding="utf-8", newline="") as fh:
        yield from csv.DictReader(fh)


def section(t):
    print(f"\n== {t}")


# ------------------------------------------------------------------ client DBCs
def dbc_maps():
    section("Map.dbc / AreaTable / WorldSafeLocs / AreaTrigger / WorldMapArea / LFGDungeons (server DataDir = client set)")
    _, _, recs, st = D.read("Map.dbc")
    for r in recs:
        if D.u32(r, 0) in MAPS:
            print(f"Map {D.u32(r, 0)} {D.s(st, D.u32(r, 1))} '{D.s(st, D.u32(r, 5))}' type {D.u32(r, 2)} "
                  f"corpse map {D.i32(r, 59)} ({D.f32(r, 60):.1f}, {D.f32(r, 61):.1f}) maxPlayers {D.u32(r, 65)}")
    _, _, recs, st = D.read("AreaTable.dbc")
    for r in recs:
        if D.u32(r, 1) in MAPS or D.u32(r, 0) in (10239, 10240, 11440):
            print(f"Area {D.u32(r, 0)} map {D.u32(r, 1)} parent {D.u32(r, 2)} '{D.s(st, D.u32(r, 11))}'")
    _, _, recs, st = D.read("WorldSafeLocs.dbc")
    for r in recs:
        if D.u32(r, 1) in MAPS:
            print(f"WorldSafeLocs {D.u32(r, 0)} map {D.u32(r, 1)} ({D.f32(r, 2):.2f}, {D.f32(r, 3):.2f}, "
                  f"{D.f32(r, 4):.2f}) '{D.s(st, D.u32(r, 5))}'")
    _, _, recs, st = D.read("AreaTrigger.dbc")
    for r in recs:
        if D.u32(r, 1) in MAPS or D.u32(r, 0) == 6000:
            print(f"AreaTrigger {D.u32(r, 0)} map {D.u32(r, 1)} ({D.f32(r, 2):.2f}, {D.f32(r, 3):.2f}, {D.f32(r, 4):.2f})")
    _, _, recs, st = D.read("WorldMapArea.dbc")
    for r in recs:
        if D.u32(r, 1) in MAPS or D.u32(r, 2) in (357, 10239, 10240):
            print(f"WorldMapArea {D.u32(r, 0)} map {D.u32(r, 1)} area {D.u32(r, 2)} {D.s(st, D.u32(r, 3))} "
                  f"L/R/T/B {[round(D.f32(r, i), 2) for i in range(4, 8)]}")
    _, _, recs, st = D.read("LFGDungeons.dbc")
    for r in recs:
        if D.i32(r, 23) in MAPS:
            print(f"LFGDungeons {D.u32(r, 0)} '{D.s(st, D.u32(r, 1))}' map {D.i32(r, 23)} levels {D.i32(r, 18)}-{D.i32(r, 19)}")


def feralas_to_world(px, py):
    _, _, recs, _ = D.read("WorldMapArea.dbc")
    for r in recs:
        if D.u32(r, 1) == 1 and D.u32(r, 2) == 357:
            left, right, top, bottom = (D.f32(r, i) for i in range(4, 8))
            return top - py / 100 * (top - bottom), left - px / 100 * (left - right)
    raise SystemExit("no Feralas WorldMapArea")


# ------------------------------------------------------------------ navmesh
def mmtile(path):
    b = open(path, "rb").read()
    size = struct.unpack_from("<I", b, 12)[0]
    o = len(b) - size
    fmt = "<4s14i3f3f3ff"
    h = struct.unpack_from(fmt, b, o)
    vo = o + struct.calcsize(fmt)
    verts = [struct.unpack_from("<3f", b, vo + 12 * i) for i in range(h[7])]
    po = vo + 12 * h[7]
    polys = []
    for _ in range(h[6]):
        v = struct.unpack_from("<6H", b, po + 4)
        _, vc, at = struct.unpack_from("<HBB", b, po + 28)
        po += 32
        polys.append((v[:vc], at & 0x3f, at >> 6))
    # Recast (x, y, z) = WoW (y, z, x)
    return [(p[2], p[0], p[1]) for p in verts], polys


def points(mapid):
    out = []
    for f in sorted(glob.glob(f"{MMAPS}/{mapid:03d}*.mmtile")):
        out += mmtile(f)[0]
    return out


def match(a, b, transform):
    grid = collections.defaultdict(list)
    for p in a:
        grid[(int(p[0] // 2), int(p[1] // 2))].append(p)
    hits = 0
    sample = b[::10]
    for p in sample:
        x, y, z = transform(p)
        best = min((abs(q[0] - x) + abs(q[1] - y) + abs(q[2] - z)
                    for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                    for q in grid.get((int(x // 2) + dx, int(y // 2) + dy), [])), default=99)
        hits += best < 1.0
    return hits, len(sample)


def navmesh():
    section("Navmesh (server mmaps): map 884 = the Feralas tiles of map 1; map 891 = map 884 turned by 90 degrees")
    m1 = [p for p in points(1) if -5334 <= p[0] <= -4266 and 2133 <= p[1] <= 3200]
    m884, m891 = points(884), points(891)
    print("884 vertices found in map 1 at the same place:", match(m1, m884, lambda p: p))
    print("891 vertices found in 884 with x884 = -(y891 + 4266.67), y884 = x891 + 4266.67:",
          match(m884, m891, lambda p: (-(p[1] + ROT), p[0] + ROT, p[2])))
    print("control, 891 untransformed:", match(m884, m891, lambda p: p))


def floors(mapid, x, y, r=12.0):
    zs = []
    for f in sorted(glob.glob(f"{MMAPS}/{mapid:03d}*.mmtile")):
        verts, polys = mmtile(f)
        for vs, area, kind in polys:
            if kind:
                continue
            c = [verts[i] for i in vs]
            cx, cy, cz = (sum(v[k] for v in c) / len(c) for k in range(3))
            if math.hypot(cx - x, cy - y) <= r:
                zs.append((round(cz, 1), area))
    return sorted(set(zs))


# ------------------------------------------------------------------ Kaldros
def kaldros():
    section("Kaldros Depthbreaker: caches, the exiles export, Spell.dbc")
    for r in tsv("creaturecache.tsv.gz"):
        if r["entry"] in ("81201", "781513", "81203", "6109", "12397"):
            print(f"creaturecache {r['entry']} '{r['name']}' <{r['subname']}> type {r['type']} rank {r['rank']} "
                  f"model {r['modelid1']} HealthModifier {r['HealthModifier']}")
    for r in tsv("gameobjectcache.tsv.gz"):
        if r["entry"] == "280150":
            print(f"gameobjectcache 280150 '{r['name']}' type {r['type']} display {r['displayId']} "
                  f"Data0-6 {[r[f'Data{i}'] for i in range(7)]}")
    spawn = [r for r in exiles("creature_spawn.csv.gz") if r["entry"] in ("81201", "781513", "81203")]
    for r in spawn:
        print(f"exiles creature_spawn {r['guid']} entry {r['entry']} map {r['map_id']} area {r['area_id']} "
              f"zone% {r['zone_x_pct']}/{r['zone_y_pct']} xyz '{r['x']}' '{r['y']}' '{r['z']}'")
    for r in spawn:
        if r["entry"] == "81201" and r["map_id"] == "1":
            x, y = feralas_to_world(float(r["zone_x_pct"]), float(r["zone_y_pct"]))
            print(f"  -> Feralas WorldMapArea 121: ({x:.1f}, {y:.1f}); floors there (z, nav area) {floors(1, x, y)}")
            print(f"  -> turned into 891: ({y - ROT:.2f}, {-x - ROT:.2f})")
    gy = (-4751.12, 2466.51)
    print(f"graveyard 6084 point on map 1, floors {floors(1, *gy)}; turned into 891: ({gy[1] - ROT:.2f}, {-gy[0] - ROT:.2f})")
    print(f"CoA game_tele KaldrosPVE 891 (-1787.07, 427.74, -82.3) / FeralasPVE 884 (-4724.86, 2465.08, -81.9) "
          f"(rev_20261026_00, 'checked in game with .gps'): turned 884 point = ({2465.08 - ROT:.2f}, {4724.86 - ROT:.2f})")
    loot = [r for r in exiles("creature_loot.csv.gz") if r["entry"] == "81201"]
    want = {r["item_id"] for r in loot}
    items = {r["entry"]: r for r in tsv("itemcache.tsv.gz") if r["entry"] in want}
    print(f"exiles creature_loot 81201: {len(loot)} rows")
    for r in loot:
        c = items.get(r["item_id"])
        print(f"  {r['item_id']} chance {r['chance']}: " + (f"itemcache '{c['name']}' ilvl {c['ItemLevel']} "
              f"req {c['RequiredLevel']} '{c['description']}'" if c else "not in the warcraft-reborn item cache"))
    print("Spell.dbc 700120-700181 (Kaldros' block; tiers = base, +1, +2, +3):")
    _, _, recs, st = D.read("Spell.dbc")
    for r in recs:
        i = D.u32(r, 0)
        if 700120 <= i <= 700181:
            print(f"  {i} {D.s(st, D.u32(r, 136))} | {D.s(st, D.u32(r, 170))[:120]}")


# ------------------------------------------------------------------ battlegrounds
def battlegrounds():
    section("Twin Peaks 726 / Temple of Kotmogu 998: cache objects (fix11 battleground objects)")
    for r in tsv("gameobjectcache.tsv.gz"):
        e = int(r["entry"])
        if e in (206653, 206654, 206655, 208205, 208206, 208207) or 80149 <= e <= 80154:
            print(f"gameobjectcache {e} '{r['name']}' type {r['type']} display {r['displayId']} size {r['size']}")
    print("exiles creature_spawn rows on 726/998/1792:",
          sum(1 for r in exiles("creature_spawn.csv.gz") if r["map_id"] in ("726", "998", "1792")))


# ------------------------------------------------------------------ Karazhan Crypts
def crypts():
    section("Karazhan Crypts 1807")
    for r in tsv("itemcache.tsv.gz"):
        t = r["name"] + " " + r["description"]
        if "Karazhan Crypt" in t or "Crypt Keystone" in t:
            print(f"itemcache {r['entry']} '{r['name']}' ilvl {r['ItemLevel']} req {r['RequiredLevel']} '{r['description'][:60]}'")
    names = [r["entry"] for r in tsv("creaturecache.tsv.gz") if "Karazhan Crypt" in r["subname"] or "Crypts" in r["name"]]
    print("creaturecache entries naming the Crypts:", names or "none")
    quests = [r["entry"] for r in tsv("questcache.tsv.gz") if "Karazhan Crypt" in " ".join(r.values())]
    print("questcache entries naming the Crypts:", quests or "none")
    print("exiles creature_spawn rows on 1807:", sum(1 for r in exiles("creature_spawn.csv.gz") if r["map_id"] == "1807"))
    _, _, recs, st = D.read("Spell.dbc")
    for r in recs:
        if "Karazhan Crypts" in D.s(st, D.u32(r, 170)) or "Kara Crypts" in D.s(st, D.u32(r, 136)):
            print(f"Spell.dbc {D.u32(r, 0)} {D.s(st, D.u32(r, 136))} | {D.s(st, D.u32(r, 170))[:120]}")


if __name__ == "__main__":
    dbc_maps()
    navmesh()
    kaldros()
    battlegrounds()
    crypts()
