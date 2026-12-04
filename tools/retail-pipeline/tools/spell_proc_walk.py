"""A retail kit's procedurals against 3.3.5's own kit of the same id: AddProcedure (Retail/Visuals/SpellVisuals.cpp) hands retail's four values to 3.3.5's handlers as they stand. docs/ledger/LR44.md.

  python -I pipeline/tools/spell_proc_walk.py

Type 9 ran on that claim and its value 0 had changed meaning. So each type: over the kits both tables have, how many rows hold the same four values, how many differ and in which column; how many rows a realm spell reaches, kits 3.3.5 has not got among them. A type whose values differ, or which only retail's kits hold, is a meaning to read against 0x101a07c50 and 0x101b9d580.
Exits 2 when it reads nothing.
"""
import collections
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

C_PROC, C_P0, C_P1, C_P2, C_P3 = 17, 21, 25, 29, 33


def main():
    import retail_db2
    import spell_flat_walk
    from retail_items import game_table
    t = retail_db2.Tables()
    spell_flat_walk.reach()
    sp = collections.defaultdict(set)
    for spell, visuals in spell_flat_walk.SPELL_VISUALS.items():
        for visual in visuals:
            sp[visual].add(spell)
    events = collections.defaultdict(list)
    for r in t["SpellVisualEvent"]:
        events[r["SpellVisualID"]].append(r["SpellVisualKitID"])
    reach = collections.defaultdict(set)
    for visual, spells in sp.items():
        for kit in events[visual]:
            reach[kit] |= spells
    stock = {}
    table = game_table("SpellVisualKit")

    def as_float(row, col):
        return struct.unpack("<f", struct.pack("<I", table.u32(row, col)))[0]

    for i in range(table.count):
        rows = []
        for s in range(4):
            proc = table.u32(i, C_PROC + s)
            if proc in (0xFFFFFFFF,):
                continue
            rows.append((proc, [as_float(i, C_P0 + s), as_float(i, C_P1 + s), as_float(i, C_P2 + s), as_float(i, C_P3 + s)]))
        stock[table.u32(i, 0)] = rows
    procs = t["SpellProceduralEffect"]
    tally = collections.defaultdict(collections.Counter)
    example = collections.defaultdict(list)
    spells_of = collections.defaultdict(set)
    for r in t["SpellVisualKitEffect"]:
        if r["EffectType"] != 1 or r["ParentSpellVisualKitID"] not in reach:
            continue
        p = procs.get(r["Effect"])
        if not p:
            continue
        kit = r["ParentSpellVisualKitID"]
        kind = p["Type"]
        tally[kind]["rows"] += 1
        spells_of[kind] |= reach[kit]
        old = [row for row in stock.get(kit, []) if row[0] == kind]
        if kit not in stock:
            tally[kind]["retail's kit"] += 1
            continue
        if not old:
            tally[kind]["3.3.5's kit, no row of this type"] += 1
            continue
        tally[kind]["both"] += 1
        best = min(old, key=lambda row: sum(abs(a - b) > 0.001 for a, b in zip(row[1], p["Value"])))
        differ = [c for c in range(4) if abs(best[1][c] - p["Value"][c]) > 0.001]
        if differ:
            tally[kind]["differ"] += 1
            for c in differ:
                tally[kind]["column %d" % c] += 1
            if len(example[kind]) < 3:
                example[kind].append((kit, [round(x, 3) for x in best[1]], [round(x, 3) for x in p["Value"]]))
    if not tally:
        print("read nothing: a failure")
        return 2
    for kind in sorted(tally):
        print("type %2d spells %5d %s" % (kind, len(spells_of[kind]), dict(tally[kind])))
        if example[kind]:
            print("        stock, retail:", example[kind])
    return 0


if __name__ == "__main__":
    sys.exit(main())
