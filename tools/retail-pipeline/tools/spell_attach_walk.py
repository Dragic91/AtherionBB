"""Every attach row and chain the realm's spells reach, against what a body holds: attachment ids past a body's list, positioners' attachments, values the engine has no road for. docs/ledger/LR44.md.

  python -I pipeline/tools/spell_attach_walk.py [--out file.json]

For each attach row of a kit a realm spell reaches: its AttachmentID (-1 for a placed row), its PositionerID and the attachments that positioner's entries name; its offset, yaw, pitch, roll; the effect's limits.
A body: each of the ten playable races' stock files, both sexes, and retail's body files of the same. A row's attachment missing on a body goes by retail's table (0x1035722f8, 75 ids) to another, else its height
fraction of the model (0x1035721cc). Counted so each row names what happens on a body.
"""
import argparse
import collections
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

FALLBACK = [-1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 17, -1, 5, 6, 34, 34, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 18, -1, -1, -1, -1, -1, -1, -1, 22, 22, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 0, -1, 5, 6, -1, -1, 11, -1, 12, 5, 6, 3, 4, 1, 2, 16, 16, 61, 63, 60, 62, 5, 6, 0, 1, 2]
RACES = ["Human", "Orc", "Dwarf", "NightElf", "Scourge", "Tauren", "Gnome", "Troll", "BloodElf", "Draenei"]


def body_attachments():
    import m2info
    out = {}
    for race in RACES:
        for sex in ("Male", "Female"):
            data = m2info.read("Character\\%s\\%s\\%s%s.m2" % (race, sex, race, sex))
            if not data:
                continue
            md = data
            if data[:4] == b"MD21":
                size = struct.unpack_from("<I", data, 4)[0]
                md = data[8:8 + size]
            count, offset = struct.unpack_from("<II", md, 0xF0)
            ids = set()
            for i in range(count):
                if offset + i * 40 + 4 <= len(md):
                    ids.add(struct.unpack_from("<I", md, offset + i * 40)[0])
            out[race + sex] = ids
    return out


def resolve(ids, attachment):
    """(the attachment a body answers, how): by retail's chain; the height fraction past it"""
    seen = set()
    at = attachment
    while 0 <= at < 75 and at not in seen:
        if at in ids:
            return at, ("own" if at == attachment else "chain")
        seen.add(at)
        at = FALLBACK[at]
    return None, "height"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    args = ap.parse_args()
    import retail_db2
    t = retail_db2.Tables()
    import spell_flat_walk
    spell_flat_walk.reach()
    visuals = set()
    for sv in spell_flat_walk.SPELL_VISUALS.values():
        visuals.update(sv)
    events = collections.defaultdict(list)
    for r in t["SpellVisualEvent"]:
        events[r["SpellVisualID"]].append(r)
    kits = set()
    for v in visuals:
        for e in events.get(v, []):
            kits.add(e["SpellVisualKitID"])
    attaches = collections.defaultdict(list)
    for r in t["SpellVisualKitModelAttach"]:
        attaches[r["ParentSpellVisualKitID"]].append(r)
    entries = t["PositionerStateEntry"]
    states = t["PositionerState"]
    positioners = t["Positioner"]

    def positioner_attachments(pid):
        out = set()
        p = positioners.get(pid)
        seen = set()
        state = p["FirstStateID"] if p else 0
        while state and state not in seen:
            seen.add(state)
            s = states.get(state)
            if not s:
                break
            for key in ("PosEntryID", "RotEntryID", "ScaleEntryID"):
                e = entries.get(s[key]) if s[key] else None
                if e:
                    if e["SrcValType"] == 1 and e["SrcVal"] >= 0:
                        out.add(e["SrcVal"])
                    if e["DstValType"] == 1 and e["DstVal"] >= 0:
                        out.add(e["DstVal"])
            state = s["NextStateID"]
        return out

    bodies = body_attachments()
    print("visuals", len(visuals), "kits", len(kits), "bodies", len(bodies))
    union = set().union(*bodies.values()) if bodies else set()
    common_ids = set.intersection(*bodies.values()) if bodies else set()
    print("every stock body holds", sorted(common_ids))
    print("some only", sorted(union - common_ids))
    hung, by_positioner = collections.Counter(), collections.Counter()
    rows = 0
    faults = collections.Counter()
    resolved = collections.Counter()
    for kit in kits:
        for r in attaches.get(kit, []):
            rows += 1
            a = r["AttachmentID"]
            if r["PositionerID"]:
                names = positioner_attachments(r["PositionerID"])
                for n in names:
                    by_positioner[n] += 1
            else:
                names = {a} if a >= 0 else set()
                hung[a] += 1
            for n in names:
                for body, ids in bodies.items():
                    how = resolve(ids, n)[1]
                    resolved[(n, how)] += 1
            if not r["PositionerID"] and a < -1:
                faults["attachment under -1"] += 1
            if not r["PositionerID"] and a >= 75:
                faults["attachment past 74"] += 1
            if r["Scale"] <= 0:
                faults["scale of 0 or under"] += 1
    print("attach rows", rows)
    print("hung by attachment id (top):", hung.most_common(40))
    print("named by a positioner (top):", by_positioner.most_common(40))
    past = {k: v for k, v in hung.items() if k >= 0 and k not in union}
    print("hung, id on no stock body:", sorted(past.items()))
    past = {k: v for k, v in by_positioner.items() if k not in union}
    print("positioner, id on no stock body:", sorted(past.items()))
    table = collections.defaultdict(dict)
    for (n, how), count in resolved.items():
        table[n][how] = count
    print("id: own / chain / height of (rows x 20 bodies)")
    for n in sorted(table):
        row = table[n]
        if row.get("chain") or row.get("height"):
            print("  %3d own %6d chain %6d (to %s) height %6d" % (n, row.get("own", 0), row.get("chain", 0), FALLBACK[n] if 0 <= n < 75 else "-", row.get("height", 0)))
    print("faults", dict(faults))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"hung": hung, "positioner": by_positioner, "rows": rows}, f)
    if not rows or not bodies:
        print("read nothing: a failure")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
