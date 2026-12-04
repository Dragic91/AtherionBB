"""What falls on the ground: every retail kit of a realm spell holding procedural 9, the row of retail's SpellVisualKitAreaModel it names, that row's file, whether the archives hold it. docs/ledger/LR44.md.

  python -I pipeline/tools/spell_area_walk.py [--files out.json]

Retail, 0x101a07c50 case 9: three plays of 0x101a06f50, values 0, 1, 2 as ids of that table (0x1019790E0, slots 0 to 2): the row names the model, EmissionRate, LifeTime, Spacing, ModelScale, Flags (0x101838240). Rows of slot 2 are another table.
Exits 2 when it read nothing.
"""
import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files")
    args = ap.parse_args()
    import m2info
    import retail_db2
    import spell_flat_walk
    t = retail_db2.Tables()
    spell_flat_walk.reach()
    spells_of = collections.defaultdict(set)
    for spell, visuals in spell_flat_walk.SPELL_VISUALS.items():
        for visual in visuals:
            spells_of[visual].add(spell)
    fx = collections.defaultdict(list)
    for r in t["SpellVisualKitEffect"]:
        if r["EffectType"] == 1:
            fx[r["ParentSpellVisualKitID"]].append(r["Effect"])
    events = collections.defaultdict(list)
    for r in t["SpellVisualEvent"]:
        events[r["SpellVisualID"]].append(r)
    procs = t["SpellProceduralEffect"]
    rows = t["SpellVisualKitAreaModel"]
    names = {}
    try:
        import dbc
        from retail_items import game_table
        table = game_table("Spell")
        names = {table.u32(i, 0): table.str(i, 136) for i in range(table.count)}
    except Exception as e:
        print("no spell names:", e)
    found, need = [], {}
    by_row = collections.Counter()
    for visual, spells in spells_of.items():
        for e in events[visual]:
            for pid in fx.get(e["SpellVisualKitID"], []):
                p = procs.get(pid)
                if not p or p["Type"] != 9:
                    continue
                for slot, value in enumerate(p["Value"][:3]):
                    value = int(value)
                    if not value:
                        continue
                    row = rows.get(value)
                    if not row:
                        found.append((visual, e["SpellVisualKitID"], slot, value, None, None, None, None, len(spells), sorted(spells)[:6]))
                        continue
                    fdid = row["ModelFileDataID"]
                    data = m2info.read("FileData\\%d.m2" % fdid) if fdid else None
                    if fdid:
                        need[fdid] = data is not None
                    by_row[value] += len(spells)
                    found.append((visual, e["SpellVisualKitID"], (e["StartEvent"], e["EndEvent"], e["TargetType"]), value, fdid, row["EmissionRate"], row["Flags"], data is not None, len(spells), sorted(spells)[:6]))
    if not found:
        print("read nothing: a failure")
        return 2
    print("rows", len(found), "spells", sum(r[8] for r in found), "files", len(need), "in the archives", sum(need.values()))
    for r in sorted(found, key=lambda x: -x[8]):
        print("visual %6d kit %6d event %s row %4d file %8s rate %5s flags %2s held %-5s spells %4d %s" % (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], [(s, names.get(s, "?")) for s in r[9]][:3]))
    if args.files:
        with open(args.files, "w", encoding="utf-8") as f:
            json.dump(sorted(k for k, v in need.items() if not v), f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
