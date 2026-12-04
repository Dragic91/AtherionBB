"""Manastorm's client archives, built from the committed plan (docs/manastorm/MANASTORM_MPQ_DEPLOYMENT.md), never deployed by this tool.

  python -I pipeline/tools/manastorm_pack.py tables DIR      DIR/manastorm-tables.MPQ
  python -I pipeline/tools/manastorm_pack.py interface DIR   DIR/manastorm-interface.MPQ (the built-in add-on's code only, so far)
  python -I pipeline/tools/manastorm_pack.py check DIR       reads both back: every planned file at its path with its planned bytes
  python -I pipeline/tools/manastorm_pack.py check DIR --mutate   the same with one planned file's bytes changed (must fail)

manastorm-tables.MPQ (stored, not compressed: read at every start):
  - DBFilesClient\\Manastorm.dbc, ManastormMessages.dbc, ManastormModifiers.dbc, ManastormPlayerGroupModifiers.dbc: Ascension's files
    as CoA's client holds them, byte for byte (the layout decision of design section 9: 9 and 15 words);
  - DBFilesClient\\ManastormEncounter.dbc: Manastorm's encounters under their own ids (manastorm_encounters.build, encounters_table.tsv);
  - the appendices of the client tables whose appended rows name no row that moves (assets_dbc_collisions.tsv, "client table (main
    merges)", status absent): CurrencyCategory 5, at the first appendix name our client's archives leave free;
  - S5.4's shared DBC rows our client reads (manastorm_dbc.client_files: CreatureDisplayInfo, CreatureModelData, GameObjectDisplayInfo,
    ItemExtendedCost, Map, MapDifficulty, SpellCategory, SpellDuration, SpellRadius, SpellRange, and CurrencyTypes 602 / 603 on their
    planned known-currency bits), each table's rows in one appendix at its first free name. The other appended client tables
    (sounds, spell visuals, creature models, items, achievements, world map areas, ...) carry references to rows the plan moves:
    their rows are written with the references rewritten in S5, and are not in this archive yet.
manastorm-interface.MPQ: the built-in add-on Ascension_Manastorm (patch-B's files unchanged) and FrameXML\\Util\\ManastormUtil.lua as one
of its files, its toc naming it first (design section 9: Ascension's FrameXML pieces ship as files of the built-in add-on). The
interface art of the plan (assets_files.tsv, goes_to manastorm-interface) and the bridges to our retail frames are not in it yet.
"""
import csv
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402
import manastorm_encounters as me  # noqa: E402
import manastorm_ui_bridge as bridge  # noqa: E402
import storm  # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(REPO, "docs", "manastorm", "data")
BSL = "\\"
OWN_TABLES = ("Manastorm", "ManastormMessages", "ManastormModifiers", "ManastormPlayerGroupModifiers")
ADDON = "Interface\\AddOns\\Ascension_Manastorm\\"
UTIL = "Interface\\FrameXML\\Util\\ManastormUtil.lua"
# CurrencyTypes 602 / 603 are S5.4's rows now: manastorm_dbc.client_files() writes them with the other shared tables' appendices
LAYOUT = {"CurrencyCategory": (19, (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17))}
FLAGS_COLUMN = {"CurrencyCategory": 18}


def rows(name):
    with open(os.path.join(DATA, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def wdbc(fields, records, strings_of):
    """A table's bytes: each record a list of u32 values, the string columns given as text (strings_of: column -> text)."""
    block, at, out = bytearray(b"\0"), {"": 0}, bytearray()
    for vals, texts in zip(records, strings_of):
        vals = list(vals)
        for col, t in texts.items():
            if t not in at:
                at[t] = len(block)
                block += t.encode("utf-8") + b"\0"
            vals[col] = at[t]
        out += struct.pack("<%dI" % fields, *vals)
    return b"WDBC" + struct.pack("<4I", len(records), fields, fields * 4, len(block)) + bytes(out) + bytes(block)


def appendix_name(table):
    taken = {n.lower() for n, _, _ in mc.ours_appendices(table)}
    for suffix in [""] + [".%d" % n for n in range(2, 17)]:
        name = "DBFilesClient\\Atherion\\%s%s.dbc" % (table, suffix)
        if name.lower() not in taken:
            return name
    raise SystemExit("%s: no free appendix name (.2 .. .16 all held)" % table)


def plan_tables():
    files = []
    coa = mc.chain("coa")
    for t in OWN_TABLES:
        data = coa.read("DBFilesClient\\%s.dbc" % t)
        if not data:
            raise SystemExit("CoA's client has no %s.dbc" % t)
        files.append(("DBFilesClient\\%s.dbc" % t, data, "Ascension's file as CoA's client holds it"))
    enc = [int(r["id"]) for r in rows("encounters_table.tsv")]
    files.append((me.PATH, me.build(mc.dbc("coa", "DungeonEncounter"), sorted(set(enc))), "manastorm_encounters.build: %d encounters" % len(set(enc))))

    bits = {int(r["currency"]): int(r["our_bit"]) for r in rows("assets_currency_bits.tsv")}
    plan = [r for r in rows("assets_dbc_collisions.tsv") if r["table"] in LAYOUT and r["status"] == "absent"]
    for table in sorted({r["table"] for r in plan}):
        fields, strcols = LAYOUT[table]
        src = mc.dbc("coa", table)
        if src.fields != fields:
            raise SystemExit("%s: CoA's table has %d fields, our layout %d" % (table, src.fields, fields))
        recs, texts, why = [], [], []
        for r in sorted((r for r in plan if r["table"] == table), key=lambda r: int(r["proposed_id"])):
            i = src.row(int(r["id"]))
            vals = [src.u32(i, c) for c in range(fields)]
            vals[0] = int(r["proposed_id"])
            if table == "CurrencyTypes":
                vals[3] = bits[int(r["id"])]
            recs.append(vals)
            texts.append({c: src.str(i, c) for c in strcols})
            why.append("%s %s" % (r["id"], "bit %d" % vals[3] if table == "CurrencyTypes" else ""))
        files.append((appendix_name(table), wdbc(fields, recs, texts), "appendix: CoA's rows %s" % ", ".join(w.strip() for w in why)))
    # S5.4: the shared DBC rows our client reads (s5_dbc_rows.tsv), each table's rows in one appendix (manastorm_dbc.py)
    import manastorm_dbc  # noqa: E402
    files += manastorm_dbc.client_files()
    return files


def plan_interface():
    coa = mc.chain("coa")
    names = sorted(v[1] for k, v in coa.where().items() if k.startswith(ADDON.lower()) and v[0] >= 0)
    if not names:
        raise SystemExit("CoA's client has no %s" % ADDON)
    files = []
    toc = None
    for n in names:
        data = coa.read(n)
        rel = n[len(ADDON):]
        if rel.lower() == "ascension_manastorm.toc":
            toc = (ADDON + rel, data)
            continue
        files.append((ADDON + rel, data, "patch-B's file unchanged"))
    util = coa.read(UTIL)
    if not util or not toc:
        raise SystemExit("CoA's client lacks %s or the add-on's toc" % (UTIL if not util else "Ascension_Manastorm.toc"))
    files.append((ADDON + "ManastormUtil.lua", util, "Ascension's %s, a file of the built-in add-on" % UTIL))
    lua, xml, strings, faults, _, _, _ = bridge.build()
    if faults:
        raise SystemExit("manastorm_ui_bridge: %s" % "; ".join(faults))
    for name, text in (("AscensionPieces.lua", lua), ("AscensionPieces.xml", xml), ("ManastormStrings.lua", strings)):
        files.append((ADDON + name, text.encode("utf-8"), "manastorm_ui_bridge.py: Ascension's pieces the add-on reaches, from its source"))
    # the retail frames that carry Ascension's pieces (design section 9's table): the port's own bridge, the add-on's last file
    with open(os.path.join(HERE, "manastorm_hosts.lua"), "rb") as f:
        files.append((ADDON + "ManastormHosts.lua", f.read(), "manastorm_hosts.lua: the retail hosts of Ascension's pieces (the port's)"))
    # the interface art the plan sends to this archive at its own path (assets_files.tsv goes_to manastorm-interface)
    for r in rows("assets_files.tsv"):
        if r["goes_to"].startswith("Data/Atherion/manastorm-interface.MPQ, at the same path"):
            data = coa.read(r["path"])
            if data is None:
                raise SystemExit("CoA's client lacks %s" % r["path"])
            files.append((r["path"], data, "planned interface art (assets_files.tsv), Ascension's bytes"))
    text = toc[1].decode("utf-8-sig")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    first = next(i for i, l in enumerate(lines) if l.strip() and not l.lstrip().startswith("#"))
    for name in reversed(("ManastormStrings.lua", "AscensionPieces.lua", "AscensionPieces.xml", "ManastormUtil.lua")):
        lines.insert(first, name)
    while lines and not lines[-1].strip():
        lines.pop()
    lines += ["ManastormHosts.lua", ""]
    files.append((toc[0], nl.join(lines).encode("utf-8"), "Ascension's toc, the pieces the port supplies named before its own files, the hosts last"))
    return files


def write(path, files):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    storm.write_archive(path, [(n, d) for n, d, _ in files], compress=lambda n: not n.lower().endswith(".dbc"))
    with open(path + ".tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("path\tbytes\tsha256\twhat\n")
        for n, d, why in files:
            f.write("%s\t%d\t%s\t%s\n" % (n, len(d), hashlib.sha256(d).hexdigest(), why))
    print("%s: %d files, %d bytes" % (path, len(files), sum(len(d) for _, d, _ in files)))


def check(folder, mutate):
    faults = 0
    for name, plan in (("manastorm-tables.MPQ", plan_tables), ("manastorm-interface.MPQ", plan_interface)):
        path = os.path.join(folder, name)
        want = plan()
        if mutate and name.startswith("manastorm-tables"):
            n, d, w = want[0]
            want[0] = (n, d[:-1] + bytes([d[-1] ^ 1]), w)
            print("MUTATION: %s's planned bytes changed" % n)
        a = storm.Archive(path, listfile=True)
        try:
            for n, d, _ in want:
                got = a.read(n)
                if got != d:
                    print("FAULT %s: %s %s" % (name, n, "missing" if got is None else "differs from the plan"))
                    faults += 1
            listed = {x.lower() for x in a.names() if not x.startswith("(")} if hasattr(a, "names") else None
            if listed is not None:
                extra = listed - {n.lower() for n, _, _ in want}
                for x in sorted(extra):
                    print("FAULT %s: %s is not in the plan" % (name, x))
                    faults += 1
        finally:
            a.close()
        print("%s: %d planned files read back" % (name, len(want)))
    print("faults %d" % faults)
    return 1 if faults else 0


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    cmd, folder = sys.argv[1], sys.argv[2]
    if cmd == "tables":
        write(os.path.join(folder, "manastorm-tables.MPQ"), plan_tables())
    elif cmd == "interface":
        write(os.path.join(folder, "manastorm-interface.MPQ"), plan_interface())
    elif cmd == "check":
        return check(folder, "--mutate" in sys.argv)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
