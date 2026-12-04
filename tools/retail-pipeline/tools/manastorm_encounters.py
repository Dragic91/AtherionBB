"""Manastorm's encounters in a table of their own (decided 2026-11-08, MANASTORM_SERVER_PORT.md section 9; S3 review 3, finding 3).

Manastorm's 522 encounters (the ids Manastorm.dbc word 3 names) are not appended to DungeonEncounter: appended, they would join our
stock dungeons' encounter lists (the LFG panel's boss counts, instance info) and share bits with our rows on three of them. They go,
under their own ids, in DBFilesClient\\ManastormEncounter.dbc (DungeonEncounter's 3.3.5 layout: id, map, difficulty, order, bit, name in
16 locales + mask, spell icon) in Data/Atherion/manastorm-tables.MPQ, which only the run's natives read: C_Manastorm.GetBoss returns
word 3 unchanged, and GetEncounterInfo (Ascension's native, Extensions.dll 0x10257410, called at Manastorm.lua:228) answers from this
table, so the 8 ids where our DungeonEncounter holds another encounter show Ascension's boss, not ours. Our DungeonEncounter is untouched.

  python -I pipeline/tools/manastorm_encounters.py              writes docs/manastorm/data/encounters_table.tsv; exit 1 on a fault
  python -I pipeline/tools/manastorm_encounters.py --check      the same checks against the committed table, nothing written
  python -I pipeline/tools/manastorm_encounters.py --mutate X   one check made wrong on purpose (must exit 1):
      appended   a DungeonEncounter row put back into assets_dbc_rows.tsv
      block      a DungeonEncounter block put back into assets_id_ranges.tsv
      word3      a rewrite of one Manastorm.dbc row's word 3 put into assets_renames.tsv
      dropped    one encounter word 3 names left out of the table
      native     GetEncounterInfo read from DungeonEncounter in ui_natives.tsv

The checks: no own DungeonEncounter row in assets_dbc_rows.tsv and no DungeonEncounter block in assets_id_ranges.tsv; Manastorm.dbc goes to
the pack byte for byte (assets_files.tsv: no conversion; no rename or relocation names it), so word 3 is Ascension's; every id word 3 names
(not 0) is a row of the table, built from Ascension's DungeonEncounter row; the table's name is free in our client's and CoA's archives;
ui_natives.tsv's GetEncounterInfo reads ManastormEncounter.
"""
import argparse
import csv
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402
import paths  # noqa: E402

DATA = os.path.join(os.path.dirname(paths.ROOT), "docs", "manastorm", "data")
TABLE = "ManastormEncounter"
PATH = "DBFilesClient\\%s.dbc" % TABLE
ARCHIVE = "Data/Atherion/manastorm-tables.MPQ"
MAP, DIFF, ORDER, BIT, NAME, MASK, ICON = 1, 2, 3, 4, 5, 21, 22
STRINGS = range(5, 21)
FIELDS = 23
WORD3 = 3
COLS = ["id", "map", "difficulty", "order", "bit", "name", "spell_icon", "manastorm_rows", "ours_at_this_id", "getencounterinfo_shows"]


def read_tsv(name):
    with open(os.path.join(DATA, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def build(coa, ids):
    """The table's bytes: Ascension's rows, ids ascending, strings in a block of their own (offset 0 the empty string)."""
    block = bytearray(b"\0")
    at = {"": 0}
    recs = bytearray()
    for rid in ids:
        i = coa.row(rid)
        vals = [coa.u32(i, c) for c in range(FIELDS)]
        for c in STRINGS:
            s = coa.str(i, c).encode("utf-8")
            key = s.decode("utf-8")
            if key not in at:
                at[key] = len(block)
                block += s + b"\0"
            vals[c] = at[key]
        recs += struct.pack("<%dI" % FIELDS, *vals)
    return b"WDBC" + struct.pack("<4I", len(ids), FIELDS, FIELDS * 4, len(block)) + bytes(recs) + bytes(block)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mutate", choices=["appended", "block", "word3", "dropped", "native"])
    a = ap.parse_args()
    faults = []
    coa, ours = mc.dbc("coa", "DungeonEncounter"), mc.dbc("ours", "DungeonEncounter")
    ms = mc.dbc("coa", "Manastorm")
    icons = mc.dbc("coa", "SpellIcon")
    if coa is None or ours is None or ms is None:
        print("FAULT a table is missing: CoA DungeonEncounter %s, ours %s, CoA Manastorm %s" % (coa is not None, ours is not None, ms is not None))
        return 1

    # 1. nothing appended to DungeonEncounter, no block for it
    rows = read_tsv("assets_dbc_rows.tsv")
    if a.mutate == "appended":
        rows.append({"table": "DungeonEncounter", "id": "161", "own": "1", "why": "MUTATION"})
        print("mutation: DungeonEncounter 161 put back into assets_dbc_rows.tsv as an own row")
    appended = [r for r in rows if r["table"] == "DungeonEncounter" and r["own"] == "1"]
    if appended:
        faults.append("%d own DungeonEncounter rows in assets_dbc_rows.tsv (first %s): Manastorm's encounters go in %s, never appended"
                      % (len(appended), appended[0]["id"], TABLE))
    ranges = read_tsv("assets_id_ranges.tsv")
    if a.mutate == "block":
        ranges.append({"table": "DungeonEncounter", "rows": "522", "moved": "8", "range_start": "6000", "range_end": "6007"})
        print("mutation: a DungeonEncounter block 6000-6007 put back into assets_id_ranges.tsv")
    if any(r["table"] == "DungeonEncounter" for r in ranges):
        faults.append("assets_id_ranges.tsv has a DungeonEncounter block: no encounter moves, the table keeps every id")
    collisions = [r for r in read_tsv("assets_dbc_collisions.tsv") if r["table"] == "DungeonEncounter"]
    if collisions:
        faults.append("assets_dbc_collisions.tsv still plans %d DungeonEncounter rows" % len(collisions))

    # 2. Manastorm.dbc reaches the pack byte for byte, so word 3 is Ascension's
    word3 = {}
    for i in range(ms.count):
        word3[ms.u32(i, 0)] = ms.u32(i, WORD3)
    ms_file = [r for r in read_tsv("assets_files.tsv") if r["path"].lower() == "dbfilesclient\\manastorm.dbc"]
    if len(ms_file) != 1 or ms_file[0]["conversion"] != "none" or ARCHIVE not in ms_file[0]["goes_to"]:
        faults.append("assets_files.tsv: Manastorm.dbc is not planned as Ascension's file unchanged in %s (%s)" % (
            ARCHIVE, [(r["conversion"], r["goes_to"]) for r in ms_file]))
    for name in ("assets_renames.tsv", "assets_relocation.tsv"):
        plan = read_tsv(name)
        if a.mutate == "word3" and name == "assets_renames.tsv":
            first = sorted(word3)[0]
            plan.append({"table": "Manastorm", "row": str(first), "column": str(WORD3), "row_value": str(word3[first]), "new_value": "6000"})
            print("mutation: a rewrite of Manastorm.dbc row %d word 3 (%d -> 6000) put into assets_renames.tsv" % (first, word3[first]))
        hit = [r for r in plan if "manastorm.dbc" in "\t".join(v or "" for v in r.values()).lower() or r.get("table") == "Manastorm"]
        if hit:
            faults.append("%s rewrites Manastorm.dbc (%d rows): word 3 is unchanged" % (name, len(hit)))

    # 3. the table: every id word 3 names, from Ascension's row
    named = sorted({e for e in word3.values() if not mc_none(e)})
    by_enc = {}
    for seg, enc in word3.items():
        by_enc.setdefault(enc, []).append(seg)
    ids = list(named)
    if a.mutate == "dropped":
        ids.remove(ids[0])
        print("mutation: encounter %d left out of the table" % named[0])
    lacking = [e for e in named if coa.row(e) is None]
    for e in lacking:
        faults.append("Manastorm.dbc names encounter %d, Ascension's DungeonEncounter has no such row" % e)
    ids = [e for e in ids if coa.row(e) is not None]
    for e in sorted(set(named) - set(ids) - set(lacking)):
        faults.append("encounter %d (Manastorm.dbc rows %s) is not a row of %s" % (e, ",".join(map(str, sorted(by_enc[e])[:6])), TABLE))
    walk_rows = {int(r["id"]) for r in rows if r["table"] == TABLE and r["own"] == "1"}
    if walk_rows and walk_rows != set(named):
        faults.append("assets_dbc_rows.tsv's %s rows (%d) differ from the ids Manastorm.dbc word 3 names (%d)" % (TABLE, len(walk_rows), len(named)))
    for chain in ("ours", "coa"):
        hit = mc.chain(chain).find(PATH)
        if hit:
            faults.append("%s is already in the %s client's archives (%s): the name is not free" % (PATH, chain, hit[0]))

    out = []
    other = 0
    for e in ids:
        i = coa.row(e)
        o = ours.row(e)
        ic = coa.u32(i, ICON)
        icon = icons.str(icons.row(ic), 1) if icons and ic and icons.row(ic) is not None else ""
        if o is None:
            at = "none"
        else:
            differs = [n for n, c in (("map", MAP), ("difficulty", DIFF), ("order", ORDER), ("bit", BIT), ("spell icon", ICON))
                       if ours.u32(o, c) != coa.u32(i, c)] + (["name"] if ours.str(o, NAME) != coa.str(i, NAME) else [])
            if not differs:
                at = "the same encounter (%s), kept" % ours.str(o, NAME)
            else:
                other += 1
                at = "another row: %s (map %d, difficulty %d, order %d, bit %d; differs in %s), kept" % (
                    ours.str(o, NAME), ours.u32(o, MAP), ours.u32(o, DIFF), ours.u32(o, ORDER), ours.u32(o, BIT), ", ".join(differs))
        out.append({"id": e, "map": coa.u32(i, MAP), "difficulty": coa.u32(i, DIFF), "order": coa.u32(i, ORDER), "bit": coa.u32(i, BIT),
                    "name": coa.str(i, NAME), "spell_icon": "%d %s" % (ic, icon) if ic else "0",
                    "manastorm_rows": "%d: %s" % (len(by_enc[e]), ",".join(map(str, sorted(by_enc[e])[:8])) + (" ..." if len(by_enc[e]) > 8 else "")),
                    "ours_at_this_id": at, "getencounterinfo_shows": coa.str(i, NAME)})

    # 4. the native reads this table
    natives = read_tsv("ui_natives.tsv")
    gei = [r for r in natives if r["kind"] == "function" and r["name"] == "GetEncounterInfo"]
    if a.mutate == "native" and gei:
        gei[0] = dict(gei[0], state_read_or_sent=gei[0]["state_read_or_sent"].replace(TABLE, "DungeonEncounter"))
        print("mutation: ui_natives.tsv's GetEncounterInfo reads DungeonEncounter")
    if len(gei) != 1 or TABLE not in gei[0]["state_read_or_sent"]:
        faults.append("ui_natives.tsv: GetEncounterInfo must be one row reading %s (%s)" % (TABLE, [r["state_read_or_sent"][:60] for r in gei]))

    data = build(coa, ids)
    if not a.check and not a.mutate:
        with open(os.path.join(DATA, "encounters_table.tsv"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\t".join(COLS) + "\n")
            for r in out:
                f.write("\t".join(str(r[c]) for c in COLS) + "\n")
    else:
        committed = {int(r["id"]): r for r in read_tsv("encounters_table.tsv")}
        now = {r["id"]: {c: str(r[c]) for c in COLS} for r in out}
        if set(committed) != set(now) or any(committed[k] != now[k] for k in now):
            diff = sorted(set(committed) ^ set(now)) or [k for k in now if committed.get(k) != now[k]]
            faults.append("encounters_table.tsv differs from the table built now (ids %s): regenerate it" % diff[:6])
    for f in faults[:40]:
        print("FAULT " + f)
    print("%s: %d rows (ids Manastorm.dbc word 3 names: %d; %d where our DungeonEncounter holds another row, answered as Ascension's), "
          "%s %d bytes sha256 %s, to %s; DungeonEncounter rows appended 0 expected, found %d; faults %d" % (
              TABLE, len(ids), len(named), other, PATH, len(data), hashlib.sha256(data).hexdigest()[:16], ARCHIVE, len(appended), len(faults)))
    return 1 if faults else 0


def mc_none(v):
    return v in (0, 0xFFFFFFFF)


if __name__ == "__main__":
    sys.exit(main())
